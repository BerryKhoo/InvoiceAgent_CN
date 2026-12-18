"""Data shapes passed between pipeline steps.

ExtractedInvoice is also the schema Claude must fill (structured outputs), so keep
field descriptions clear: they are part of the instructions the model sees.
"""
from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class DocType(str, Enum):
    INVOICE = "invoice"
    CREDIT_NOTE = "credit_note"


class ExtractedLine(BaseModel):
    line_no: int = Field(description="1-based line number in the order printed on the document")
    supplier_item_code: str | None = Field(description="Supplier's item code exactly as printed, or null if none")
    description: str = Field(description="Item description exactly as printed")
    quantity: Decimal
    uom: str | None = Field(description="Unit of measure as printed, e.g. CTN, PCS, BOX")
    unit_price: Decimal
    discount_amount: Decimal | None = Field(default=None, description="Line discount amount, if printed")
    tax_amount: Decimal | None = Field(default=None, description="Line tax amount, if printed")
    line_amount: Decimal = Field(description="Line total as printed")


class ExtractedInvoice(BaseModel):
    doc_type: DocType
    supplier_name: str
    supplier_invoice_no: str
    invoice_date: date
    currency: str = Field(description="ISO currency code, e.g. MYR")
    lines: list[ExtractedLine]
    subtotal: Decimal | None = None
    tax_total: Decimal | None = None
    grand_total: Decimal
    reference_invoice_no: str | None = Field(
        default=None, description="For credit notes: the original invoice number referenced, if printed"
    )


class MatchSource(str, Enum):
    EXACT = "exact"          # found in mapping table
    FUZZY = "fuzzy"          # suggestion only; needs human confirmation
    MANUAL = "manual"        # entered by reviewer
    NONE = "none"            # not mapped


class MappedLine(BaseModel):
    source: ExtractedLine
    item_code: str | None = None
    uom: str | None = None
    uom_factor: Decimal = Decimal("1")   # supplier qty × factor = our qty
    match: MatchSource = MatchSource.NONE
    match_score: float | None = None

    @property
    def quantity(self) -> Decimal:
        return self.source.quantity * self.uom_factor


class Severity(str, Enum):
    ERROR = "error"       # must be fixed before export
    WARNING = "warning"   # reviewer should look


class Issue(BaseModel):
    severity: Severity
    code: str                       # e.g. "LINE_AMOUNT_MISMATCH"
    message: str
    line_no: int | None = None      # None = document-level


class ProcessedInvoice(BaseModel):
    """Everything the review screen and export need for one PDF."""
    pdf_sha256: str
    file_name: str
    extracted: ExtractedInvoice
    supplier_code: str | None = None     # AutoCount creditor code
    lines: list[MappedLine]
    issues: list[Issue] = []

    @property
    def has_errors(self) -> bool:
        return any(i.severity == Severity.ERROR for i in self.issues)
