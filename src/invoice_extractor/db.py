"""Database access (APP_DB_URL: our own SQL Server database, see sql/schema.sql).

AutoCount's own database is not needed for now: DebtorCode and BranchCode are left
blank and AutoCount fills them in. If we later want to check item codes against
AutoCount, add a READ-ONLY lookup here. Never write to AutoCount's database.
"""
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import settings
from .mapping import Customer, MappingEntry, normalise_name
from .models import MappedLine, ProcessedReturn

_COLS = "customer_product_code, customer_description, item_code, uom"


class SqlMappingRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def _one(self, where: str, params: dict) -> MappingEntry | None:
        with self.engine.connect() as c:
            r = c.execute(text(f"SELECT TOP 1 {_COLS} FROM item_mapping WHERE active = 1 AND {where}"),
                          params).first()
        return MappingEntry(*r) if r else None

    def by_code(self, customer_key: str, code: str) -> MappingEntry | None:
        return self._one("customer_key = :c AND customer_product_code = :v", {"c": customer_key, "v": code})

    def by_name(self, customer_key: str, normalised_name: str) -> MappingEntry | None:
        return self._one("customer_key = :c AND name_key = :v", {"c": customer_key, "v": normalised_name})

    def entries_for_customer(self, customer_key: str) -> list[MappingEntry]:
        with self.engine.connect() as c:
            rows = c.execute(text(f"SELECT {_COLS} FROM item_mapping WHERE active = 1 AND customer_key = :c"),
                             {"c": customer_key}).all()
        return [MappingEntry(*r) for r in rows]

    def default_uom(self, item_code: str) -> str | None:
        e = self._one("item_code = :v", {"v": item_code})
        return e.uom if e else None

    def save_confirmed(self, customer_key: str, line: MappedLine, confirmed_by: str) -> None:
        raise NotImplementedError  # TODO: MERGE into item_mapping (with name_key) + confirmed_by/at


class CustomerRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def identify(self, name_on_pdf: str) -> Customer | None:
        """Match the customer name printed on the PDF against customer_alias."""
        key = normalise_name(name_on_pdf)
        with self.engine.connect() as c:
            r = c.execute(text(
                "SELECT c.customer_key, c.name, c.match_by, c.layout_notes FROM customer c "
                "JOIN customer_alias a ON a.customer_key = c.customer_key "
                "WHERE :n LIKE '%' + a.alias_key + '%'"
            ), {"n": key}).first()
        return Customer(*r) if r else None

    def all(self) -> list[Customer]:
        with self.engine.connect() as c:
            rows = c.execute(text("SELECT customer_key, name, match_by, layout_notes FROM customer")).all()
        return [Customer(*r) for r in rows]


class ProcessingLog:
    def __init__(self, engine: Engine):
        self.engine = engine

    def is_processed(self, customer_key: str, document_no: str) -> bool:
        with self.engine.connect() as c:
            return c.execute(text(
                "SELECT 1 FROM processed_return WHERE customer_key = :c AND document_no = :d"
            ), {"c": customer_key, "d": document_no}).first() is not None

    def record(self, processed: ProcessedReturn, user: str, export_file: str | None) -> None:
        raise NotImplementedError  # TODO: insert processed_return + review_edit rows


def app_engine() -> Engine:
    if not settings.app_db_url:
        raise RuntimeError("APP_DB_URL is not set")
    return create_engine(settings.app_db_url)
