"""Settings read from the environment (or a .env file)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    app_db_url: str | None = os.getenv("APP_DB_URL")
    autocount_db_url: str | None = os.getenv("AUTOCOUNT_DB_URL")
    # Fuzzy matches at or above this score are suggested to the reviewer (never auto-accepted).
    fuzzy_suggest_threshold: int = int(os.getenv("FUZZY_SUGGEST_THRESHOLD", "85"))
    # Allowed rounding difference when checking amounts.
    amount_tolerance: str = os.getenv("AMOUNT_TOLERANCE", "0.01")


settings = Settings()
