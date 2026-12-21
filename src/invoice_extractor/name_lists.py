"""Extra name lists (customer description -> our item code) read from other databases.

Used for Beacon Mart, whose returns print no item codes. The connection must use a
READ-ONLY login; on top of that, only a single SELECT statement is accepted here.
"""
import re

from sqlalchemy import create_engine, text


class UnsafeQuery(ValueError):
    pass


def _check_select_only(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if ";" in s or not re.match(r"(?is)^\s*(select|with)\b", s):
        raise UnsafeQuery("The item list query must be a single SELECT statement.")
    return s


def load_name_list(db_url: str, sql: str) -> list[tuple[str, str]]:
    """Returns [(customer_description, item_code)], skipping rows with an empty value."""
    query = _check_select_only(sql)
    engine = create_engine(db_url, pool_pre_ping=True)
    try:
        with engine.connect() as c:
            rows = c.execute(text(query)).all()
    finally:
        engine.dispose()
    pairs = []
    for row in rows:
        if len(row) < 2:
            raise ValueError("The item list query must return two columns: description, item code")
        desc, code = (str(v).strip() if v is not None else "" for v in row[:2])
        if desc and code:
            pairs.append((desc, code))
    return pairs
