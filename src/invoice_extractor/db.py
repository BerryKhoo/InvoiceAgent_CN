"""Processing log: who processed which return, what Claude read, and what was exported.

Stored in SQLite by default (one file, LOG_DB_URL / data/invoiceagent.db); any database
SQLAlchemy supports works, e.g. SQL Server later. Tables are created on first use.
Never point this at AutoCount's database.
"""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import (Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text,
                        create_engine, func, insert, inspect, select)
from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine

from .models import ProcessedReturn

metadata = MetaData()

processed_return = Table(
    "processed_return", metadata,
    Column("id", Integer, primary_key=True),
    Column("processed_at", DateTime, nullable=False),
    Column("processed_by", String(100), nullable=False),
    Column("file_name", String(260), nullable=False),
    Column("pdf_sha256", String(64), nullable=False),
    Column("doc_index", Integer, nullable=False),
    Column("docs_in_file", Integer, nullable=False),
    Column("customer_key", String(30)),
    Column("customer_name", String(200)),
    Column("branch_name", String(200)),
    Column("branch_code", String(30)),
    Column("debtor_code", String(30)),
    Column("document_no", String(60), nullable=False, index=True),
    Column("line_count", Integer, nullable=False),
    Column("total_qty", String(30)),
    Column("status", String(20), nullable=False),        # ready | needs_fixing
    Column("issues", Text),                              # one per line, for reading
    Column("model", String(60)),
    Column("input_tokens", Integer),                     # for the whole PDF
    Column("output_tokens", Integer),
    Column("data_json", Text, nullable=False),           # full ProcessedReturn: rebuilds the Excel
)

export_event = Table(
    "export_event", metadata,
    Column("id", Integer, primary_key=True),
    Column("processed_return_id", Integer, ForeignKey("processed_return.id"), nullable=False, index=True),
    Column("exported_at", DateTime, nullable=False),
    Column("exported_by", String(100), nullable=False),
    Column("how", String(30), nullable=False),           # excel | zip | history
)


@dataclass
class HistoryRow:
    id: int
    processed_at: datetime
    processed_by: str
    file_name: str
    customer_key: str | None
    branch_name: str | None
    branch_code: str | None
    debtor_code: str | None
    document_no: str
    line_count: int
    total_qty: str | None
    status: str
    model: str | None
    exports: int
    last_exported_at: datetime | None
    last_exported_by: str | None


class ProcessingLog:
    def __init__(self, url: str):
        if url.startswith("sqlite:///"):
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
            self.engine: Engine = create_engine(url, connect_args={"check_same_thread": False})
        else:
            self.engine = create_engine(url, pool_pre_ping=True)
        metadata.create_all(self.engine)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        """Columns added after a database was first created (create_all only makes new tables)."""
        existing = {c["name"] for c in inspect(self.engine).get_columns("processed_return")}
        with self.engine.begin() as c:
            for col in processed_return.columns:
                if col.name not in existing and col.nullable:
                    c.execute(sql_text(f'ALTER TABLE processed_return ADD COLUMN {col.name} '
                                   f'{col.type.compile(self.engine.dialect)}'))

    # ---- writing ----

    def record_processed(self, p: ProcessedReturn, user: str) -> int:
        with self.engine.begin() as c:
            return c.execute(insert(processed_return).values(
                processed_at=datetime.now(), processed_by=user,
                file_name=p.file_name, pdf_sha256=p.pdf_sha256,
                doc_index=p.doc_index, docs_in_file=p.docs_in_file,
                customer_key=p.customer_key, customer_name=p.extracted.customer_name,
                branch_name=p.extracted.branch_name, branch_code=p.branch_code, debtor_code=p.debtor_code, document_no=p.extracted.document_no,
                line_count=len(p.extracted.lines),
                total_qty=f"{sum(l.quantity for l in p.extracted.lines).normalize():f}",
                status="needs_fixing" if p.has_errors else "ready",
                issues="\n".join(f"[{i.severity.value}] {'line ' + str(i.line_no) + ': ' if i.line_no else ''}"
                                 f"{i.message}" for i in p.issues),
                model=p.model, input_tokens=p.input_tokens, output_tokens=p.output_tokens,
                data_json=p.model_dump_json(),
            )).inserted_primary_key[0]

    def record_export(self, processed_return_ids: list[int], user: str, how: str) -> None:
        if not processed_return_ids:
            return
        now = datetime.now()
        with self.engine.begin() as c:
            c.execute(insert(export_event), [
                {"processed_return_id": i, "exported_at": now, "exported_by": user, "how": how}
                for i in processed_return_ids])

    # ---- reading ----

    def already_exported(self, customer_key: str, document_no: str,
                         name_of: Callable[[str], str] = lambda username: username) -> str | None:
        """Why this return counts as a duplicate, or None. Only an earlier *export* counts:
        extracting the same PDF again (e.g. after fixing the mapping) is fine.
        name_of turns the stored username into the name shown (the display name in the app)."""
        q = (select(export_event.c.exported_at, export_event.c.exported_by)
             .join(processed_return, processed_return.c.id == export_event.c.processed_return_id)
             .where(processed_return.c.customer_key == customer_key,
                    processed_return.c.document_no == document_no)
             .order_by(export_event.c.exported_at.desc()).limit(1))
        with self.engine.connect() as c:
            row = c.execute(q).first()
        if row:
            return f"was already exported on {row.exported_at:%d/%m/%Y %H:%M} by {name_of(row.exported_by)}"
        return None

    def search(self, date_from: date | None = None, date_to: date | None = None,
               customer_key: str | None = None, user: str | None = None,
               text: str | None = None, status: str | None = None, limit: int = 500) -> list[HistoryRow]:
        last = (select(export_event.c.processed_return_id,
                       func.count().label("exports"),
                       func.max(export_event.c.exported_at).label("last_at"))
                .group_by(export_event.c.processed_return_id).subquery())
        pr = processed_return.c
        q = (select(pr.id, pr.processed_at, pr.processed_by, pr.file_name, pr.customer_key,
                    pr.branch_name, pr.branch_code, pr.debtor_code, pr.document_no, pr.line_count, pr.total_qty, pr.status, pr.model,
                    func.coalesce(last.c.exports, 0).label("exports"), last.c.last_at)
             .outerjoin(last, last.c.processed_return_id == pr.id)
             .order_by(pr.processed_at.desc()).limit(limit))
        if date_from:
            q = q.where(pr.processed_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to:
            q = q.where(pr.processed_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
        if customer_key:
            q = q.where(pr.customer_key == customer_key)
        if user:
            q = q.where(pr.processed_by == user)
        if status:
            q = q.where(pr.status == status)
        if text:
            like = f"%{text}%"
            q = q.where(pr.document_no.ilike(like) | pr.file_name.ilike(like) | pr.branch_name.ilike(like)
                       | pr.branch_code.ilike(like))
        with self.engine.connect() as c:
            rows = c.execute(q).all()
            by = self._last_exporters([r.id for r in rows if r.exports], c)
        return [HistoryRow(id=r.id, processed_at=r.processed_at, processed_by=r.processed_by,
                           file_name=r.file_name, customer_key=r.customer_key, branch_name=r.branch_name,
                           branch_code=r.branch_code, debtor_code=r.debtor_code,
                           document_no=r.document_no, line_count=r.line_count, total_qty=r.total_qty,
                           status=r.status, model=r.model, exports=r.exports, last_exported_at=r.last_at,
                           last_exported_by=by.get(r.id)) for r in rows]

    def _last_exporters(self, ids: list[int], c) -> dict[int, str]:
        if not ids:
            return {}
        q = (select(export_event.c.processed_return_id, export_event.c.exported_by)
             .where(export_event.c.processed_return_id.in_(ids))
             .order_by(export_event.c.exported_at))
        return {r.processed_return_id: r.exported_by for r in c.execute(q)}  # last one wins

    def get(self, processed_return_id: int) -> tuple[ProcessedReturn, dict] | None:
        with self.engine.connect() as c:
            row = c.execute(select(processed_return).where(processed_return.c.id == processed_return_id)).first()
        if not row:
            return None
        return ProcessedReturn.model_validate_json(row.data_json), dict(row._mapping)

    def users(self) -> list[str]:
        with self.engine.connect() as c:
            return [r[0] for r in c.execute(select(processed_return.c.processed_by).distinct().order_by(
                processed_return.c.processed_by))]
