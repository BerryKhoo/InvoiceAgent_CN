"""Data shapes passed between pipeline steps.

Domain: our customers (retail chains) send us GOODS RETURN notes as PDFs. We turn each
one into an AutoCount "Return Request" import file (one Excel per return).

ExtractedReturn is also the schema Claude must fill (structured outputs), so keep
field descriptions clear: they are part of the instructions the model sees.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


def _parse_number(v: object) -> object:
    """Accept numbers as printed: '4,305.00', 'RM 12.50', ' 3.000 '. '-' or '' mean no value."""
    if isinstance(v, str):
        s = re.sub(r"(?i)\b(RM|MYR)\b", "", v).replace(",", "").replace(" ", "").strip()
        if s in ("", "-"):
            return None
        if s.startswith("(") and s.endswith(")"):   # accounting negative: (12.50)
            s = "-" + s[1:-1]
        try:
            return Decimal(s)
        except InvalidOperation:
            return v  # let pydantic report it
    return v


# Numbers from the document. Claude may copy them with thousands separators.
Number = Annotated[Decimal, BeforeValidator(_parse_number)]
OptNumber = Annotated[Decimal | None, BeforeValidator(_parse_number)]
_PLAIN = " Plain number without thousands separators or currency, e.g. 4305.00"


class ExtractedLine(BaseModel):
    line_no: int = Field(description="Line number in the order printed, starting at 1, continuing across pages")
    customer_product_code: str | None = Field(
        description="The customer's own product/item code for this line, exactly as printed (keep leading zeros), or null")
    supplier_article_code: str | None = Field(
        description="Our (the supplier's) article/item code if the document prints one, exactly as printed, else null")
    description: str = Field(description="Item description exactly as printed")
    uom: str | None = Field(description="Unit of measure exactly as printed, e.g. 1/UNIT, CTN, PCS")
    quantity: Number = Field(description="Returned quantity." + _PLAIN)
    unit_cost: OptNumber = Field(default=None, description="Unit cost/price as printed, if any." + _PLAIN)
    line_total: OptNumber = Field(default=None, description="Line total amount as printed, if any." + _PLAIN)


class ExtractedReturn(BaseModel):
    customer_name: str = Field(description="Name of the company that issued this goods return (the retailer), without the branch")
    branch_name: str | None = Field(description="The retailer's branch/outlet/store name (including HQ), if printed; often in the header next to the company name")
    document_no: str = Field(description="The goods return / GRN / return note number, exactly as printed")
    return_date: date | None = Field(description="Date of the return (not the print date), if printed")
    supplier_code_on_doc: str | None = Field(
        description="The code the customer uses for us (the supplier) on this document, if printed")
    lines: list[ExtractedLine]
    total_quantity: OptNumber = Field(default=None, description="Total returned quantity as printed, if any." + _PLAIN)
    total_amount: OptNumber = Field(default=None, description="Grand total amount as printed, if any." + _PLAIN)


class ExtractedFile(BaseModel):
    """What Claude returns for one PDF: it may hold several separate goods returns."""
    returns: list[ExtractedReturn] = Field(
        description="Every separate goods return document in the PDF, in page order. Each has its own "
                    "document number; pages of one document (e.g. 'Page 1 of 2', 'Page 2 of 2') belong together.")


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
    """Everything the review screen and export need for one goods return."""
    pdf_sha256: str
    file_name: str
    doc_index: int = 1               # position of this return in its PDF
    docs_in_file: int = 1            # how many returns the PDF held
    model: str | None = None         # Claude model that read the PDF
    input_tokens: int = 0            # token usage for the whole PDF (shared by its returns)
    output_tokens: int = 0

    @property
    def source_label(self) -> str:
        return self.file_name if self.docs_in_file == 1 else f"{self.file_name} ({self.doc_index} of {self.docs_in_file})"

    customer_key: str | None = None  # our internal key for the customer (see customer table)
    branch_code: str | None = None   # our AutoCount branch code (CUSTOMER Mapping sheet); None = blank
    debtor_code: str | None = None   # our AutoCount debtor code (NewCode, same row); None = blank
    extracted: ExtractedReturn
    lines: list[MappedLine]
    issues: list[Issue] = []

    @property
    def has_errors(self) -> bool:
        return any(i.severity == Severity.ERROR for i in self.issues)
