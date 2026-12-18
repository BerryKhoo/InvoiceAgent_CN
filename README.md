# AutoCount Invoice Extractor

Upload supplier invoice PDFs, get an Excel file ready to import into AutoCount.

**Status:** framework only. Extraction, mapping, checks and export are stubbed with
clear interfaces; details wait on the open questions in `docs/proposal-review.md`.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env   # then fill in the values
streamlit run app.py
```

Run the tests with `pytest`.

See `CLAUDE.md` for architecture and rules.
