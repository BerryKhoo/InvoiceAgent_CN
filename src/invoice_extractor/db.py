"""Database access.

Two connections:
- APP_DB_URL: our own database (mapping table, processing log). Read/write.
- AUTOCOUNT_DB_URL: AutoCount's database. READ-ONLY login; never write here.

AutoCount table and column names below are TODO until checked against your
AutoCount version.
"""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import settings
from .models import MappedLine, ProcessedInvoice


@dataclass
class MappingRow:
    supplier_item_code: str
    supplier_description: str | None
    item_code: str
    uom: str
    uom_factor: Decimal


class SqlMappingRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def find(self, supplier_code: str, supplier_item_code: str) -> MappingRow | None:
        with self.engine.connect() as c:
            r = c.execute(text(
                "SELECT supplier_item_code, supplier_description, item_code, uom, uom_factor "
                "FROM item_mapping WHERE supplier_code = :s AND supplier_item_code = :i AND active = 1"
            ), {"s": supplier_code, "i": supplier_item_code}).first()
        return MappingRow(*r) if r else None

    def entries_for_supplier(self, supplier_code: str) -> list[MappingRow]:
        with self.engine.connect() as c:
            rows = c.execute(text(
                "SELECT supplier_item_code, supplier_description, item_code, uom, uom_factor "
                "FROM item_mapping WHERE supplier_code = :s AND active = 1"
            ), {"s": supplier_code}).all()
        return [MappingRow(*r) for r in rows]

    def save_confirmed(self, supplier_code: str, line: MappedLine, confirmed_by: str) -> None:
        raise NotImplementedError  # TODO: MERGE into item_mapping with confirmed_by / confirmed_at


class ProcessingLog:
    def __init__(self, engine: Engine):
        self.engine = engine

    def is_processed(self, supplier_code: str, invoice_no: str) -> bool:
        with self.engine.connect() as c:
            return c.execute(text(
                "SELECT 1 FROM processed_invoice WHERE supplier_code = :s AND supplier_invoice_no = :n"
            ), {"s": supplier_code, "n": invoice_no}).first() is not None

    def record(self, processed: ProcessedInvoice, user: str, export_file: str | None) -> None:
        raise NotImplementedError  # TODO: insert processed_invoice + reviewer edits


class AutoCountReader:
    """Read-only lookups against AutoCount. TODO: confirm table/column names."""

    def __init__(self, engine: Engine):
        self.engine = engine

    def item_exists(self, item_code: str, uom: str) -> bool:
        raise NotImplementedError

    def document_exists(self, creditor_code: str, supplier_invoice_no: str) -> bool:
        raise NotImplementedError

    def creditor_code_for(self, supplier_name: str) -> str | None:
        raise NotImplementedError


def app_engine() -> Engine:
    if not settings.app_db_url:
        raise RuntimeError("APP_DB_URL is not set")
    return create_engine(settings.app_db_url)


def autocount_engine() -> Engine:
    if not settings.autocount_db_url:
        raise RuntimeError("AUTOCOUNT_DB_URL is not set")
    return create_engine(settings.autocount_db_url)
