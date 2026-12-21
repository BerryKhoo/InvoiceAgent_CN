"""Data shapes passed between pipeline steps.

Domain: our customers (retail chains) send us GOODS RETURN notes as PDFs. We turn each
one into an AutoCount "Return Request" import file (one Excel per return).

ExtractedReturn is also the schema Claude must fill (structured outputs), so keep
field descriptions clear: they are part of the instructions the model sees.
"""
from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class ExtractedLine(BaseModel):
    line_no: int = Field(description="Line number in the order printed, starting at 1, continuing across pages")
    customer_product_code: str | None = Field(
        description="The customer's own product/item code for this line, exactly as printed (keep leading zeros), or null")
    supplier_article_code: str | None = Field(
        description="Our (the supplier's) article/item code if the document prints one, exactly as printed, else null")
    description: str = Field(description="Item description exactly as printed")
    uom: str | None = Field(description="Unit of measure exactly as printed, e.g. 1/UNIT, CTN, PCS")
    quantity: Decimal = Field(description="Returned quantity")
    unit_cost: Decimal | None = Field(default=None, description="Unit cost/price as printed, if any")
    line_total: Decimal | None = Field(default=None, description="Line total amount as printed, if any")


class ExtractedReturn(BaseModel):
    customer_name: str = Field(description="Name of the company that issued this goods return (the retailer), without the branch")
    branch_name: str | None = Field(description="The retailer's branch/outlet/store name, if printed")
    document_no: str = Field(description="The goods return / GRN / return note number, exactly as printed")
    return_date: date | None = Field(description="Date of the return (not the print date), if printed")
    supplier_code_on_doc: str | None = Field(
        description="The code the customer uses for us (the supplier) on this document, if printed")
    lines: list[ExtractedLine]
    total_quantity: Decimal | None = Field(default=None, description="Total returned quantity as printed, if any")
    total_amount: Decimal | None = Field(default=None, description="Grand total amount as printed, if any")


class MatchSource(str, Enum):
    CODE = "code"            # by customer product code or our article code
    NAME = "name"            # by exact (normalised) description
    SUGGESTED = "suggested"  # fuzzy suggestion only; needs human confirmation
    MANUAL = "manual"        # entered by reviewer
    NONE = "none"            # not mapped


class Part(BaseModel):
    """One of our AutoCount items. A customer item can be several parts (carton, bundle)."""
    model_config = {"frozen": True}
    item_code: str
    qty_factor: Decimal = Decimal("1")   # our qty = returned qty × qty_factor


def describe_parts(parts: "list[Part] | tuple[Part, ...]") -> str:
    return " + ".join(p.item_code if p.qty_factor == 1 else f"{p.item_code} ×{_n(p.qty_factor)}" for p in parts)


def _n(d: Decimal) -> str:
    return str(int(d)) if d == d.to_integral_value() else str(d)


class MappedLine(BaseModel):
    source: ExtractedLine
    parts: list[Part] = []           # our AutoCount item(s); empty = not mapped
    match: MatchSource = MatchSource.NONE
    match_score: float | None = None
    alternatives: list[str] = []     # other candidates (described), for the reviewer

    @property
    def item_code(self) -> str | None:
        """For display: '14 038', or '14 038 ×2 + 14 040' for a bundle."""
        return describe_parts(self.parts) if self.parts else None

    @property
    def is_kit(self) -> bool:
        return len(self.parts) > 1 or any(p.qty_factor != 1 for p in self.parts)

    @property
    def quantity(self) -> Decimal:
        return self.source.quantity  # returned quantity, as printed

    def export_rows(self) -> list[tuple[str, Decimal]]:
        """(our item code, our qty) rows for the import file."""
        return [(p.item_code, self.source.quantity * p.qty_factor) for p in self.parts]


class Severity(str, Enum):
    ERROR = "error"       # must be fixed before export
    WARNING = "warning"   # reviewer should look


class Issue(BaseModel):
    severity: Severity
    code: str                       # e.g. "LINE_TOTAL_MISMATCH"
    message: str
    line_no: int | None = None      # None = document-level


class ProcessedReturn(BaseModel):
    """Everything the review screen and export need for one PDF."""
    pdf_sha256: str
    file_name: str
    customer_key: str | None = None  # our internal key for the customer (see customer table)
    extracted: ExtractedReturn
    lines: list[MappedLine]
    issues: list[Issue] = []

    @property
    def has_errors(self) -> bool:
        return any(i.severity == Severity.ERROR for i in self.issues)
