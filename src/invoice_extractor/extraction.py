"""PDF -> ExtractedReturn using the Claude API with structured outputs."""
import base64
from pathlib import Path

import anthropic
import pydantic

from .config import settings
from .customers import CUSTOMERS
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


def _layout_section() -> str:
    notes = "\n".join(f"- {c.name} (name on document contains: {', '.join(c.aliases)}): {c.layout_notes}"
                      for c in CUSTOMERS if c.layout_notes)
    return f"\n\nKnown customer layouts. Use the notes for the customer that issued this document:\n{notes}"


# Same text on every request, so it can be cached.
SYSTEM = SYSTEM_PROMPT + _layout_section()


class ExtractionError(Exception):
    pass


_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return _client


def extract_return(pdf_bytes: bytes) -> ExtractedReturn:
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")
    try:
        response = _get_client().messages.parse(
            model=settings.claude_model,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": settings.claude_effort},  # tune on the test set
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
    except pydantic.ValidationError as e:
        # Claude's reply had a value our schema couldn't read; report it for this file only.
        problems = "; ".join(f"{'.'.join(str(x) for x in err['loc'])} = {err.get('input')!r}"
                             for err in e.errors()[:5])
        raise ExtractionError(f"Couldn't read some values in Claude's reply: {problems}") from e
    # TODO: add server-side refusal fallbacks (fallbacks="default") once the call shape is
    # confirmed with a real request; refusals are unlikely for these documents.
    if response.stop_reason == "refusal":
        raise ExtractionError("Claude declined to process this document.")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("Output was cut off (document too long); split the PDF.")
    if response.parsed_output is None:
        raise ExtractionError("Claude's reply did not match the expected format.")
    return response.parsed_output


def extract_return_file(path: str | Path) -> ExtractedReturn:
    return extract_return(Path(path).read_bytes())
