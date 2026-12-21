# InvoiceAgent_CN

Upload customers' goods return PDFs, get AutoCount Return Request Excel files ready to import.

**Status:** working: upload, extraction, checks, Excel export, processing log and History page.
Users are created by the admin with `scripts/manage_users.py`. Not yet: editing flagged lines, admin page, passwords. See `CLAUDE.md` § Still open.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env   # then fill in the values
streamlit run app.py
```

Run the tests with `pytest`.

See `CLAUDE.md` for architecture and rules.
