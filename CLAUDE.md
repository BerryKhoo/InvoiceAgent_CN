# AutoCount Invoice Extractor

Internal tool: staff upload supplier invoice / credit note PDFs, Claude extracts
structured data, the system maps supplier item codes to our AutoCount item codes,
validates everything, staff review flagged lines, and the tool exports an Excel
file that imports into AutoCount.

Pipeline: **Upload PDF → extract (Claude) → map → validate → review → export Excel → import into AutoCount**

## Decisions made (see docs/proposal-review.md for the reasoning)

- **Option B**: internal web app + Claude API (not chat-based Team plan).
- Python 3.11+, Streamlit UI, openpyxl, rapidfuzz, pydantic, SQL Server.
- Model: **Claude Sonnet 5.5 (`claude-sonnet-5-5`) only** for v1. Cost at 300
  invoices/month is under ~$10. Consider Haiku 5.5 only after measuring on the test set.
- PDFs are sent directly to Claude as `document` blocks; pdfplumber/PyMuPDF only as backup.
- Use Claude **structured outputs** (`client.messages.parse(output_format=PydanticModel)`)
  so the model's reply always matches our schema. Pydantic + our own checks still run after.
- No assistant prefill, no `temperature`, no forced `tool_choice` on current models.

## Rules

- **Never write directly to the AutoCount database.** Read-only lookups (items,
  creditors, UOMs, existing documents) are fine. Data enters AutoCount only via the Excel import.
- Fuzzy matching only *suggests* a mapping; a human confirms it. Confirmed mappings
  are saved back to the mapping table.
- Mapping key is `(supplier_code, supplier_item_code)` → item code + UOM + conversion factor.
- Every invoice is logged: PDF hash, raw extracted JSON, reviewer edits (who/when), export file.
- Duplicate check: supplier + supplier invoice number, against our log and AutoCount.
- Money uses `Decimal`, never float.
- Secrets (API key, DB password) come from environment / `.env`, never committed.
- Real invoices in `data/samples/` are git-ignored; never commit them.

## Layout

```
src/invoice_extractor/
  models.py      pydantic schemas: extracted invoice, mapped lines, validation issues
  extraction.py  Claude API call: PDF -> ExtractedInvoice
  mapping.py     supplier item code -> AutoCount item code / UOM
  validation.py  arithmetic, totals, duplicates, master-data checks
  export.py      AutoCount Excel import file (openpyxl)
  db.py          SQL Server: mapping table, processing log, AutoCount read-only lookups
  config.py      settings from environment
  pipeline.py    runs the steps end to end for one PDF
app.py           Streamlit UI (upload, review, download)
sql/schema.sql   our own tables (mapping, log)
tests/           pytest
```

## Commands

```
pip install -e ".[dev]"
streamlit run app.py
pytest
```

## Open questions (block parts of the build)

See `docs/proposal-review.md` § Open questions. Key ones: which AutoCount document
type(s), the exact import template columns, and what "company" means in the samples.
