"""PDF -> ExtractedReturn using the Claude API with structured outputs."""
import base64
from dataclasses import dataclass
from pathlib import Path

import anthropic
import pydantic

from .config import settings
from .customers import CUSTOMERS
from .models import ExtractedFile, ExtractedReturn

SYSTEM_PROMPT = """You extract data from GOODS RETURN documents (also called return notes, GRN, \
debit notes) that retail customers send to us, their supplier. Each customer uses its own layout.

Copy values exactly as printed: document numbers, item codes (keep leading zeros), descriptions, \
units of measure, quantities and amounts. Do not calculate, correct or fill in values that are not \
on the document; use null instead.

Include every item line of each document, across all of its pages. Skip subtotal, carried-forward and summary rows \
(e.g. TOTAL CTN / TOTAL PACK / TOTAL UNIT).

"customer_product_code" is the retailer's own product code. "supplier_article_code" is our code, \
only if the document prints one (often a column named SUPPLIER ARTICLE CODE or similar); it is \
frequently empty.

One PDF may contain SEVERAL separate goods returns (e.g. one per branch, each starting with its own \
header and document number). Return every one of them, in page order, each with its own lines and \
totals. A document continues across pages when it says so (e.g. Page 1 of 2) or has no new header. A page that \
repeats the header with the SAME document number is the same document, not a new one.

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


@dataclass
class ExtractionResult:
    returns: list[ExtractedReturn]
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def extract_returns(pdf_bytes: bytes) -> ExtractionResult:
    """All goods returns in one PDF (usually one, sometimes several), plus token usage."""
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
                    {"type": "text", "text": "Extract every goods return in this PDF."},
                ],
            }],
            output_format=ExtractedFile,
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
    if not response.parsed_output.returns:
        raise ExtractionError("No goods return found in this PDF.")
    return ExtractionResult(returns=response.parsed_output.returns, model=response.model,
                            input_tokens=response.usage.input_tokens,
                            output_tokens=response.usage.output_tokens)


def extract_returns_file(path: str | Path) -> ExtractionResult:
    return extract_returns(Path(path).read_bytes())
