# Goods Return → AutoCount Return Request

We are a supplier. Our retail customers send us **goods return** PDFs (each customer
has its own, very different layout). Staff upload them, Claude extracts the data, the
system maps the customer's items to our AutoCount item codes, checks everything, staff
review flagged lines, and the tool exports **one AutoCount "Return Request" Excel per
return**, which staff import into AutoCount.

Pipeline: **Upload PDF → extract (Claude) → identify customer → map items → check → review → export Excel**

## Output format (fixed, same for every customer)

See `src/invoice_extractor/export.py` for the exact cell layout. In short:

| Field | Value |
|---|---|
| DocNo | customer's goods return / GRN number from the PDF |
| Date | today |
| DebtorCode, BranchCode | **blank**: AutoCount fills them in |
| Description | `RETURN REQUEST` |
| CollectBefore | today + 14 days |
| Lines: ItemCode, UOM, Qty | our item code and UOM from the mapping table; qty as on the PDF |

- No UOM conversion: quantity is copied as is.
- Cost and totals on the PDF are not exported, but are used to check the extraction.

## Decisions

- Internal web app + Claude API. Python 3.11+, Streamlit, openpyxl, rapidfuzz, pydantic, SQL Server.
- Model: **Claude Sonnet 5.5 (`claude-sonnet-5-5`) only** for v1. Test Haiku 5.5 later if volume grows.
- PDFs go to Claude as `document` blocks; reply via **structured outputs**
  (`client.messages.parse(output_format=ExtractedReturn)`); our checks still run after.
- No assistant prefill, no `temperature`, no forced `tool_choice` on current models.
- Customers are matched by **code** (customer product code → our item) or, for one customer,
  by **name** (item description). Per-customer layout hints go in `customer.layout_notes`.

## Rules

- **Never write to AutoCount's database.** Data enters AutoCount only via the Excel import.
- Item matching order: our article code on the PDF → mapping by customer code →
  exact normalised name → fuzzy **suggestion**. A suggestion always needs a human to confirm;
  confirmations are saved to the mapping table (this is how name matching learns).
- Every return is logged: PDF hash, raw extraction, reviewer edits (who/when), export file.
- Duplicate check: customer + document number.
- Money and quantities use `Decimal`, never float.
- Secrets come from environment / `.env`, never committed.
- **This repository is public.** Never commit real customer PDFs, the real mapping lists,
  or the AutoCount template. `data/samples/` and `data/templates/*.xlsx` are git-ignored.
  Tests use fictional data only.

## Layout

```
src/invoice_extractor/
  models.py      pydantic schemas: ExtractedReturn, MappedLine, Issue, ProcessedReturn
  extraction.py  Claude API call: PDF -> ExtractedReturn
  mapping.py     customer item -> our item code / UOM (by code or by name)
  validation.py  qty × cost, totals, mapping, duplicate checks
  export.py      AutoCount Return Request Excel (one per return; zip for many)
  db.py          SQL Server: customers, mapping table, processing log
  config.py      settings from environment
  pipeline.py    runs the steps end to end for one PDF
app.py           Streamlit UI (upload, review, download)
sql/schema.sql   our own tables
tests/           pytest (fictional data)
```

## Commands

```
pip install -e ".[dev]"
streamlit run app.py
pytest
```

## Still open

- Sample PDFs from the other 3 customers, and the mapping list for each customer.
- Date cell format AutoCount accepts (currently `dd/mm/yyyy`): confirm with a test import.
- Which customer is matched by name, and its item list.
