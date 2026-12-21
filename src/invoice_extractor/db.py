"""Our own SQL Server database (APP_DB_URL, see sql/schema.sql).

Holds the processing log and the name matches staff have confirmed. The main
product mapping comes from the Excel workbook staff maintain (mapping_excel.py).
Never write to AutoCount's database.
"""
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import settings
from .models import ProcessedReturn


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


class ConfirmedMatches:
    """Matches confirmed by staff in the review screen; loaded on top of the Excel mapping."""

    def __init__(self, engine: Engine):
        self.engine = engine

    def load(self, customer_key: str) -> list[tuple[str, str]]:
        with self.engine.connect() as c:
            rows = c.execute(text(
                "SELECT customer_description, item_code FROM confirmed_match WHERE customer_key = :c"
            ), {"c": customer_key}).all()
        return [(r[0], r[1]) for r in rows]

    def save(self, customer_key: str, description: str, item_code: str, user: str) -> None:
        raise NotImplementedError  # TODO: MERGE into confirmed_match


def app_engine() -> Engine:
    if not settings.app_db_url:
        raise RuntimeError("APP_DB_URL is not set")
    return create_engine(settings.app_db_url)
