"""Shared pieces for the Streamlit pages: settings checks, cached resources, the user login."""
import os
from pathlib import Path

import streamlit as st

from .config import settings
from .db import ProcessingLog
from .logging_setup import get_logger
from .models import ProcessedReturn, Severity
from .services import build_branches, build_mapping
from .users import UserStore, normalise_username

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


@st.cache_resource(show_spinner="Loading the branch list…")
def _branches(mapping_mtime: float, beacon_mtime: float):
    return build_branches()


def get_branches():
    return _branches(_mtime(settings.mapping_xlsx), _mtime(settings.beacon_xlsx))


@st.cache_resource
def get_log() -> ProcessingLog:
    return ProcessingLog(settings.log_db_url)


@st.cache_resource
def get_users() -> UserStore:
    return UserStore(get_log().engine)


def display_name(username: str | None) -> str:
    """The name to show for a username stored in the log (the username itself if unknown)."""
    if not username:
        return ""
    try:
        u = get_users().get(username)
    except Exception:
        log.exception("Looking up user %s failed", username)
        u = None
    return u.display_name if u else username


def user_login() -> str | None:
    """'Username' in the sidebar. Only users created by the admin (scripts/manage_users.py) get in.

    Sets st.session_state.user (the username, written to the log) and .user_display.
    """
    store = get_users()
    user = None
    with st.sidebar:
        if store.count() == 0:
            st.warning("No users have been set up yet. Admin: run "
                       "`python scripts/manage_users.py add <username> \"<Name>\"`.")
        else:
            typed = normalise_username(st.text_input("Username", placeholder="Type your username", key="user_typed"))
            if not typed:
                st.warning("Please type your username to start.")
            elif st.session_state.get("login_for") == typed:      # already checked this session
                user = st.session_state.login_user
            else:
                user = store.login(typed)
                if user:
                    st.session_state.login_for, st.session_state.login_user = typed, user
                    log.info("Login %s", user.username)
                else:
                    st.error(f"Username '{typed}' was not found or is disabled. Ask the admin to set it up.")
            if user:
                st.caption(f"Signed in as **{user.display_name}**")
    st.session_state.user = user.username if user else None
    st.session_state.user_display = user.display_name if user else None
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
