# InvoiceAgent_CN

Upload customers' goods return PDFs, get AutoCount Return Request Excel files ready to import.

**Status:** framework only. Extraction, mapping, checks and the Excel export are written;
the database wiring and review screen are not. See `CLAUDE.md` § Still open.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env   # then fill in the values
streamlit run app.py
```

Run the tests with `pytest`.

See `CLAUDE.md` for architecture and rules.
