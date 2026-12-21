"""Shared pieces for the Streamlit pages: settings checks, cached resources, the user name."""
import os
from pathlib import Path

import streamlit as st

from .config import settings
from .db import ProcessingLog
from .logging_setup import get_logger
from .models import ProcessedReturn, Severity
from .services import build_mapping

log = get_logger(settings.log_file)


def setup_problems() -> list[str]:
    problems = []
    if not os.getenv("ANTHROPIC_API_KEY"):
        problems.append("`ANTHROPIC_API_KEY` is empty in `.env`.")
    for name, path in (("MAPPING_XLSX", settings.mapping_xlsx), ("BEACON_XLSX", settings.beacon_xlsx)):
        if not path:
            problems.append(f"`{name}` is not set in `.env`.")
        elif not Path(path).is_file():
            problems.append(f"`{name}` points to `{path}`, which doesn't exist.")
    return problems


def _mtime(path: str | None) -> float:
    return Path(path).stat().st_mtime if path and Path(path).is_file() else 0.0


@st.cache_resource(show_spinner="Loading the mapping files…")
def _mapping(mapping_mtime: float, beacon_mtime: float):
    # The modified times are part of the cache key: saving either Excel reloads it.
    return build_mapping()


def get_mapping():
    return _mapping(_mtime(settings.mapping_xlsx), _mtime(settings.beacon_xlsx))


@st.cache_resource
def get_log() -> ProcessingLog:
    return ProcessingLog(settings.log_db_url)


def user_picker() -> str | None:
    """'Your name' in the sidebar; kept for the whole browser session."""
    with st.sidebar:
        if settings.users:
            name = st.selectbox("Your name", list(settings.users), index=None,
                                placeholder="Choose your name", key="user_choice")
        else:
            name = (st.text_input("Your name", placeholder="Type your name", key="user_typed") or "").strip()
        if not name:
            st.warning("Please " + ("choose" if settings.users else "type") + " your name to start.")
    st.session_state.user = name or None
    return st.session_state.user


def show_return(p: ProcessedReturn) -> None:
    """Issues and line table for one return (Extract page and History page)."""
    for i in p.issues:
        (st.error if i.severity == Severity.ERROR else st.warning)(
            f"{'Line ' + str(i.line_no) + ': ' if i.line_no else ''}{i.message}")
    st.dataframe([{
        "Line": ml.source.line_no,
        "Customer code": ml.source.customer_product_code or "",
        "Description": ml.source.description,
        "Qty": f"{ml.quantity.normalize():f}",
        "Cost": f"{ml.source.unit_cost}" if ml.source.unit_cost is not None else "",
        "Total": f"{ml.source.line_total}" if ml.source.line_total is not None else "",
        "→ Item code": ml.item_code or "",
        "Matched by": ml.match.value,
        "Other candidates": ", ".join(ml.alternatives),
    } for ml in p.lines], hide_index=True, use_container_width=True)
