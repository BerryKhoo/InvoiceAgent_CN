"""Streamlit UI: upload goods return PDFs -> extract -> check -> download AutoCount Return Request Excel.

Run: streamlit run app.py

Not done yet: editing flagged lines, saving confirmed matches, the processing log in
SQL Server, and login. Until the log exists, duplicates are only caught within one session.
"""
import hashlib
import os
from pathlib import Path

import anthropic
import streamlit as st

from invoice_extractor.config import settings
from invoice_extractor.export import build_workbook, build_zip, export_file_name
from invoice_extractor.extraction import ExtractionError
from invoice_extractor.models import Severity
from invoice_extractor.pipeline import Services, process_pdf
from invoice_extractor.services import build_mapping

st.set_page_config(page_title="Goods Return → RC", layout="wide")
st.title("Goods Return → RC Return Request")


# ---------- setup checks ----------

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


@st.cache_resource(show_spinner="Loading the mapping files…")
def get_mapping(mapping_mtime: float, beacon_mtime: float):
    # The modified times are part of the cache key: saving either Excel reloads it.
    return build_mapping()


def mtime(path: str | None) -> float:
    return Path(path).stat().st_mtime if path and Path(path).is_file() else 0.0


problems = setup_problems()
if problems:
    st.error("Setup needed before extracting:\n\n" + "\n".join(f"- {p}" for p in problems))
    st.stop()

try:
    mapping = get_mapping(mtime(settings.mapping_xlsx), mtime(settings.beacon_xlsx))
except Exception as e:  # show the reason instead of a stack trace
    st.error(f"Couldn't load the mapping files: {e}")
    st.stop()

if "processed" not in st.session_state:
    st.session_state.processed = []
if "failed" not in st.session_state:
    st.session_state.failed = {}


def seen_before(customer_key: str, document_no: str) -> bool:
    """Duplicate check within this session (the SQL processing log will replace this)."""
    return any(p.customer_key == customer_key and p.extracted.document_no == document_no
               for p in st.session_state.processed)


services = Services(mapping=mapping, is_duplicate=seen_before)


# ---------- upload and extract ----------

uploads = st.file_uploader("Upload goods return PDFs", type="pdf", accept_multiple_files=True)

col1, col2 = st.columns([1, 5])
extract = col1.button("Extract", type="primary", disabled=not uploads)
if col2.button("Clear results", disabled=not st.session_state.processed and not st.session_state.failed):
    st.session_state.processed = []
    st.session_state.failed = {}
    st.rerun()

if extract:
    done = {p.pdf_sha256 for p in st.session_state.processed}
    todo = [u for u in uploads if hashlib.sha256(u.getvalue()).hexdigest() not in done]
    if not todo:
        st.info("These files were already extracted.")
    bar = st.progress(0.0)
    for n, up in enumerate(todo, start=1):
        bar.progress((n - 1) / len(todo), text=f"Reading {up.name} ({n} of {len(todo)})…")
        try:
            st.session_state.processed.extend(process_pdf(up.name, up.getvalue(), services))
            st.session_state.failed.pop(up.name, None)
        except ExtractionError as e:
            st.session_state.failed[up.name] = str(e)
        except anthropic.AuthenticationError:
            st.session_state.failed[up.name] = "The API key was rejected. Check ANTHROPIC_API_KEY in .env."
        except anthropic.APIConnectionError:
            st.session_state.failed[up.name] = "Couldn't reach the Claude API. Check the internet connection or proxy."
        except anthropic.APIStatusError as e:
            st.session_state.failed[up.name] = f"Claude API error {e.status_code}: {e.message}"
        except Exception as e:  # anything else: report it for this file and carry on with the rest
            st.session_state.failed[up.name] = f"Unexpected error ({type(e).__name__}): {e}"
    bar.progress(1.0, text="Done")


# ---------- results ----------

for name, reason in st.session_state.failed.items():
    st.error(f"**{name}**: {reason}")

for p in st.session_state.processed:
    ex = p.extracted
    errors = [i for i in p.issues if i.severity == Severity.ERROR]
    status = "❌ needs fixing" if errors else "✅ ready"
    with st.expander(f"{status} · {p.source_label} · {ex.customer_name} · {ex.branch_name or ''} · {ex.document_no}",
                     expanded=bool(errors)):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Document no.", ex.document_no)
        c2.metric("Customer", p.customer_key or "unknown")
        c3.metric("Lines", len(ex.lines))
        c4.metric("Total qty", f"{sum(l.quantity for l in ex.lines).normalize():f}")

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

        if errors:
            st.caption("Fix the errors above before this return can be exported. "
                       "(Editing lines on this screen comes next.)")
        else:
            st.download_button("Download Excel", build_workbook(p), file_name=export_file_name(p),
                               key=f"dl-{p.pdf_sha256}-{p.doc_index}")

ready = [p for p in st.session_state.processed if not p.has_errors]
if len(ready) > 1:
    st.download_button(f"Download all {len(ready)} ready returns as a zip", build_zip(ready),
                       file_name="return_requests.zip", type="primary")
