"""Plain-text log for technical problems (API errors, unreadable files). Not the business record:
that's the processing log database (db.py)."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "invoiceagent"


def get_logger(log_file: str) -> logging.Logger:
    log = logging.getLogger(LOGGER_NAME)
    if not log.handlers:  # Streamlit reruns the script; add the handler once
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
    return log
