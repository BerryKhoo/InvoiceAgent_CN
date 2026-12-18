"""PDF -> ExtractedReturn using the Claude API with structured outputs."""
import base64
from pathlib import Path

import anthropic

from .config import settings
from .models import ExtractedReturn

SYSTEM_PROMPT = """You extract data from GOODS RETURN documents (also called return notes, GRN, \
debit notes) that retail customers send to us, their supplier. Each customer uses its own layout.

Copy values exactly as printed: document numbers, item codes (keep leading zeros), descriptions, \
units of measure, quantities and amounts. Do not calculate, correct or fill in values that are not \
on the document; use null instead.

Include every item line across all pages. Skip subtotal, carried-forward and summary rows \
(e.g. TOTAL CTN / TOTAL PACK / TOTAL UNIT).

"customer_product_code" is the retailer's own product code. "supplier_article_code" is our code, \
only if the document prints one (often a column named SUPPLIER ARTICLE CODE or similar); it is \
frequently empty.

Dates are printed day first (DD/MM/YYYY); return them as YYYY-MM-DD. The return date is not the \
printed date."""


class ExtractionError(Exception):
    pass


_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return _client


def extract_return(pdf_bytes: bytes, customer_notes: str | None = None) -> ExtractedReturn:
    """customer_notes: optional layout hints for a known customer format."""
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")
    system = SYSTEM_PROMPT + (f"\n\nNotes for this customer's layout:\n{customer_notes}" if customer_notes else "")
    response = _get_client().messages.parse(
        model=settings.claude_model,
        max_tokens=16000,
        system=system,
        output_config={"effort": "medium"},  # tune on the test set
        messages=[{
            "role": "user",
            "content": [
                {"type": "document",
                 "source": {"type": "base64", "media_type": "application/pdf", "data": pdf_b64}},
                {"type": "text", "text": "Extract this goods return."},
            ],
        }],
        output_format=ExtractedReturn,
    )
    # TODO: add server-side refusal fallbacks (fallbacks="default") once the call shape is
    # confirmed with a real request; refusals are unlikely for these documents.
    if response.stop_reason == "refusal":
        raise ExtractionError("Claude declined to process this document.")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("Output was cut off (document too long); split the PDF.")
    if response.parsed_output is None:
        raise ExtractionError("Claude's reply did not match the expected format.")
    return response.parsed_output


def extract_return_file(path: str | Path, customer_notes: str | None = None) -> ExtractedReturn:
    return extract_return(Path(path).read_bytes(), customer_notes)
