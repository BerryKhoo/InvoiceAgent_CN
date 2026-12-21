"""Settings read from the environment (or a .env file)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    # How hard Claude thinks: low | medium | high. Lower = cheaper and faster.
    claude_effort: str = os.getenv("CLAUDE_EFFORT", "medium")
    # Processing log (who processed/exported what). SQLite file by default.
    log_db_url: str = os.getenv("LOG_DB_URL", "sqlite:///data/invoiceagent.db")
    # Technical error log (plain text, rotates at 5 MB).
    log_file: str = os.getenv("LOG_FILE", "data/logs/app.log")
    # Names for the "Your name" picker, comma separated. Empty = type your name.
    users: tuple[str, ...] = tuple(u.strip() for u in os.getenv("USERS", "").split(",") if u.strip())
    mapping_xlsx: str | None = os.getenv("MAPPING_XLSX")  # product mapping workbook
    # Beacon Mart item list from Excel (Beacon_Mart_Maintenance.xlsx, sheet ProductKIT).
    beacon_xlsx: str | None = os.getenv("BEACON_XLSX")
    # ...or from a database through a read-only login + a SELECT returning
    # (beacon_description, our_item_code). Both optional; leave unset to skip.
    beacon_db_url: str | None = os.getenv("BEACON_DB_URL")
    beacon_items_sql: str | None = os.getenv("BEACON_ITEMS_SQL")
    # Fuzzy matches at or above this score are suggested to the reviewer (never auto-accepted).
    fuzzy_suggest_threshold: int = int(os.getenv("FUZZY_SUGGEST_THRESHOLD", "85"))
    # Allowed rounding difference when checking amounts.
    amount_tolerance: str = os.getenv("AMOUNT_TOLERANCE", "0.01")


settings = Settings()
