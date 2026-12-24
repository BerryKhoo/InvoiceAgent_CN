# Goods Return → AutoCount Return Request

We are a supplier. Our retail customers send us **goods return** PDFs (each customer
has its own, very different layout). Staff upload them, Claude extracts the data, the
system maps the customer's items to our AutoCount item codes, checks everything, staff
review flagged lines, and the tool exports **one AutoCount "Return Request" Excel per
return**, which staff import into AutoCount.

Pipeline: **Upload PDF → extract (Claude) → identify customer → map items → check → review → export Excel**

One PDF can hold several returns (e.g. one per branch): Claude returns a list, and each
return is checked and exported on its own (`ExtractedFile.returns`).

## Output format (fixed, same for every customer)

See `src/invoice_extractor/export.py` for the exact cell layout. In short:

| Field | Value |
|---|---|
| DocNo | customer's goods return / GRN number from the PDF |
| Date | today |
| DebtorCode | **NewCode** of the matched branch row ("CUSTOMER Mapping" sheet); Beacon Mart always `RO 003`; blank if no branch found |
| BranchCode | **Branch Code** of that row (Beacon: **RCBranch** from its Branch sheet); **blank** if not found (warning only) |
| Description | `RETURN REQUEST` |
| CollectBefore | today + 14 days |
| Lines: ItemCode, UOM, Qty | our item code from the mapping; **UOM blank for now**; qty as on the PDF (× kit multiplier for cartons/bundles) |

- No UOM conversion: quantity is copied as is.
- Cost and totals on the PDF are not exported, but are used to check the extraction.

## Decisions

- Internal web app + Claude API. Python 3.11+, Streamlit, openpyxl, rapidfuzz, pydantic, SQL Server.
- Model and effort are settings (`CLAUDE_MODEL`, `CLAUDE_EFFORT`). Default Sonnet 5.5 at medium
  (~$0.01 per return measured). Haiku 5.5 (`claude-haiku-5-5`) is ~20x cheaper: test on the samples first.
- PDFs go to Claude as `document` blocks; reply via **structured outputs**
  (`client.messages.parse(output_format=ExtractedReturn)`); our checks still run after.
- No assistant prefill, no `temperature`, no forced `tool_choice` on current models.
- The 4 customers and how each is matched are in `customers.py`: Trendcell (Jaya Grocer),
  AEON, TFP Retail (Village Grocer) by code; Beacon Mart by name (it prints no codes).
  Per-customer layout hints (`layout_notes`) all go into the extraction instructions.
- **Product mapping = the Excel workbook staff already maintain** (`MAPPING_XLSX`, sheet
  "Product Mapping", header row 3, columns found by name). Our item code is **"Sku Code"**,
  falling back to **"Sku Code2"**; NIL / #N/A / DISCON count as empty. Customer code columns:
  "Trendcell Matching", "AEON 2", "ITEM CODE (TFP)". Codes are compared ignoring leading
  zeros (Excel drops them).
- Beacon Mart's list: Excel `BEACON_XLSX` (Beacon_Mart_Maintenance.xlsx), sheet **ProductKIT**:
  ItemDesc (Beacon's name as printed) → RCSKU (our code) × **Qty+FocMulti** (free items
  included). Rows sharing a SmartSKU are one carton/bundle, exported as one row per part.
  Optional alternative: a read-only DB login (`BEACON_DB_URL`, docs/beacon-readonly-login.md).
  Confirmed name matches: not stored yet (comes with review-screen editing).
- **Branch codes** (`branches.py`): sheet **"CUSTOMER Mapping"** of the same `MAPPING_XLSX`
  (header row 1; columns Group, BO Alternative Code, StoreCode, NewCode, Branch Code). Each customer
  lists its `branch_groups` and `branch_match_by`: AEON by the store number in "Received From"
  (only AEON/WELLNESS rows: numbers repeat across customers); Trendcell and TFP by the branch
  part of the printed name (after ')' or '@', spaces/punctuation and the customer's own name words
  ignored). Beacon Mart: `BEACON_XLSX` sheet **"Branch"**, OutletName → RCBranch (loaded as group
  BEACON), by name; DebtorCode fixed `RO 003` (`Customer.fixed_debtor_code`), even if no branch.
  Exact match fills BranchCode. Fallback: a sheet name whose words ALL appear in the printed branch
  (longest wins; e.g. "BEACON MART - YULEK" for "BEACON MART YULEK TAMAN CHERAS") fills it with a
  BRANCH_PARTIAL_MATCH warning. Otherwise blank + BRANCH_NOT_FOUND warning naming the closest
  store. Never fill a fuzzy guess (typos, other spellings). DebtorCode = that row's NewCode; if NewCode
  is empty, the branch code before its last '-' (DEBTOR_CODE_CHECK warning, also when they disagree).
  The AutoCount web import needs DebtorCode (confirmed by the user after a revert and re-test).

## Rules

- **Never write to AutoCount's database.** Data enters AutoCount only via the Excel import.
- Item matching order: our article code on the PDF → customer code → exact normalised
  name → fuzzy **suggestion**. A suggestion, or a code that points to more than one item,
  always needs a human to confirm; confirmations are saved (this is how name matching learns).
- **Processing log** (`db.py`, SQLite file `LOG_DB_URL`, default `data/invoiceagent.db`):
  every extracted return (who, when, file, customer, doc no., status, issues, model, tokens,
  full `ProcessedReturn` JSON so the Excel can be rebuilt) and every download (who, when, how).
  Users type their **username** in the sidebar; only users the admin created get in.
- **Users** (`users.py`, table `app_user` in the same database): username (lower case, never
  renamed: it is the key in the log), display name, role user|admin, active, last login.
  Managed with `scripts/manage_users.py` (add / list / disable / enable / rename / role);
  a future admin page should call the same `UserStore` methods. No passwords yet
  (`password_hash` column reserved).
- Duplicate check: customer + document number. Only an earlier **export** counts (re-extracting
  is fine), plus the same number earlier in this session or in the same PDF.
- Technical errors go to a plain text log (`LOG_FILE`, default `data/logs/app.log`, rotating).
- Money and quantities use `Decimal`, never float.
- Secrets come from environment / `.env`, never committed.
- **This repository is public.** Never commit real customer PDFs, the mapping workbook,
  or the AutoCount template. `data/samples/`, `data/*.xlsx` and `data/templates/*.xlsx` are git-ignored.
  Tests use fictional data only.

## Layout

```
src/invoice_extractor/
  models.py      pydantic schemas: ExtractedReturn, MappedLine, Issue, ProcessedReturn
  extraction.py  Claude API call: PDF -> all returns in it + token usage
  customers.py   the 4 customers: aliases, match method, mapping columns, layout notes
  mapping.py     customer item -> our item code (by code or by name)
  mapping_excel.py  loads the product mapping workbook
  name_lists.py  optional: name list from a read-only database
  branches.py    customer's store -> our branch + debtor code (CUSTOMER Mapping; Beacon Branch sheet)
  services.py    builds the mapping and branch list from settings
  validation.py  qty × cost, totals, mapping, duplicate checks
  export.py      AutoCount Return Request Excel (one per return; zip for many)
  db.py          processing log (SQLite by default): processed returns + exports
  users.py       app users (admin-created), UserStore used by the script and the login
  logging_setup.py  plain text error log
  webapp.py      shared Streamlit helpers: setup checks, cached mapping/log/users, username login
  config.py      settings from environment
  pipeline.py    runs the steps end to end for one PDF
app.py           Streamlit entry: sidebar username login + page navigation
scripts/manage_users.py  admin: create and manage users
views/extract.py upload, extract, check, download (logged)
views/history.py search the log, view a past return, download again, export the list
tests/           pytest (fictional data)
```

## Commands

```
pip install -e ".[dev]"
python scripts/manage_users.py add <username> "<Name>" [--admin]
streamlit run app.py
pytest
```

## Still open

- Date cell format AutoCount accepts (currently `dd/mm/yyyy`): confirm with a test import.
- Review screen editing, and saving confirmed matches.
- Admin page (add/disable users in the app) and passwords or company sign-in.
