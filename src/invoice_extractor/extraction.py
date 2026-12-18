"""PDF -> ExtractedInvoice using the Claude API with structured outputs."""
import base64
from pathlib import Path

import anthropic

from .config import settings
from .models import ExtractedInvoice

SYSTEM_PROMPT = """You extract data from supplier invoices and credit notes for entry into an accounting system.

Copy values exactly as printed: item codes, descriptions, units of measure and amounts.
Do not calculate, correct or fill in values that are not on the document; use null instead.
Include every item line across all pages, and skip subtotal, carried-forward and summary rows.
Dates: return as YYYY-MM-DD. If the day/month order is ambiguous, assume day first (DD/MM/YYYY)."""

# TODO: once samples arrive, add 2-3 per-supplier notes here (layout quirks, where the
# invoice number is printed, etc.) or select them by detected supplier.


class ExtractionError(Exception):
    pass


_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return _client


def extract_invoice(pdf_bytes: bytes) -> ExtractedInvoice:
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")
    response = _get_client().messages.parse(
        model=settings.claude_model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        output_config={"effort": "medium"},  # tune on the test set
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {"type": "base64", "media_type": "application/pdf", "data": pdf_b64},
                    },
                    {"type": "text", "text": "Extract this document."},
                ],
            }
        ],
        output_format=ExtractedInvoice,
    )
    # TODO: add server-side refusal fallbacks (fallbacks="default") once the beta call
    # shape is confirmed with a real request; refusals are unlikely for invoices.
    if response.stop_reason == "refusal":
        raise ExtractionError("Claude declined to process this document.")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("Output was cut off (document too long); split the PDF.")
    if response.parsed_output is None:
        raise ExtractionError("Claude's reply did not match the invoice schema.")
    return response.parsed_output


def extract_invoice_file(path: str | Path) -> ExtractedInvoice:
    return extract_invoice(Path(path).read_bytes())
