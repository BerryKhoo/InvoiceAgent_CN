"""Extract page: upload goods return PDFs -> extract -> check -> download (every step logged)."""
import hashlib
import time

import anthropic
import streamlit as st

from invoice_extractor.export import build_workbook, build_zip, export_file_name
from invoice_extractor.extraction import ExtractionError
from invoice_extractor.models import Severity
from invoice_extractor.pipeline import Services, process_pdf
from invoice_extractor.webapp import (display_name, get_branches, get_log, get_mapping, log, setup_problems,
                                     show_return)

st.title("Goods Return → RC Return Request")

problems = setup_problems()
if problems:
    st.error("Setup needed before extracting:\n\n" + "\n".join(f"- {p}" for p in problems))
    st.stop()

try:
    mapping = get_mapping()
except Exception as e:  # show the reason instead of a stack trace
    log.exception("Loading mapping files failed")
    st.error(f"Couldn't load the mapping files: {e}")
    st.stop()

plog = get_log()
user = st.session_state.get("user")

st.session_state.setdefault("processed", [])   # ProcessedReturn, in upload order
st.session_state.setdefault("log_ids", {})     # "sha-index" -> processed_return.id
st.session_state.setdefault("failed", {})      # file name -> reason


def key(p) -> str:
    return f"{p.pdf_sha256}-{p.doc_index}"


def seen_before(customer_key: str, document_no: str) -> str | None:
    if any(p.customer_key == customer_key and p.extracted.document_no == document_no
           for p in st.session_state.processed):
        return "was already extracted in this session"
    return plog.already_exported(customer_key, document_no, name_of=display_name)


def record_export(ids: list[int], how: str) -> None:
    try:
        plog.record_export(ids, user, how)
    except Exception:
        log.exception("Recording export failed for %s", ids)


try:
    branches = get_branches()
except Exception as e:  # BranchCode stays blank, everything else still works
    log.exception("Loading the CUSTOMER Mapping sheet failed")
    st.warning(f"Couldn't load branch codes, so BranchCode will be left blank: {e}")
    branches = None

services = Services(mapping=mapping, is_duplicate=seen_before, branches=branches)


# ---------- upload and extract ----------

if not user:
    st.info("👈 Type your username in the sidebar first: every extraction and download is logged under it.")

uploads = st.file_uploader("Upload goods return PDFs", type="pdf", accept_multiple_files=True)

col1, col2 = st.columns([1, 5])
extract = col1.button("Extract", type="primary", disabled=not (uploads and user))
if col2.button("Clear results", disabled=not st.session_state.processed and not st.session_state.failed):
    st.session_state.processed, st.session_state.log_ids, st.session_state.failed = [], {}, {}
    st.rerun()

if extract:
    done = {p.pdf_sha256 for p in st.session_state.processed}
    todo = [u for u in uploads if hashlib.sha256(u.getvalue()).hexdigest() not in done]
    if not todo:
        st.info("These files were already extracted.")
    bar = st.progress(0.0)
    for n, up in enumerate(todo, start=1):
        bar.progress((n - 1) / len(todo), text=f"Reading {up.name} ({n} of {len(todo)})…")
        started = time.monotonic()
        try:
            results = process_pdf(up.name, up.getvalue(), services)
        except ExtractionError as e:
            reason = str(e)
        except anthropic.AuthenticationError:
            reason = "The API key was rejected. Check ANTHROPIC_API_KEY in .env."
        except anthropic.APIConnectionError:
            reason = "Couldn't reach the Claude API. Check the internet connection or proxy."
        except anthropic.APIStatusError as e:
            reason = f"Claude API error {e.status_code}: {e.message}"
        except Exception as e:  # anything else: report it for this file and carry on with the rest
            log.exception("Unexpected error processing %s (user %s)", up.name, user)
            reason = f"Unexpected error ({type(e).__name__}): {e}"
        else:
            reason = None
            st.session_state.processed.extend(results)
            st.session_state.failed.pop(up.name, None)
            for p in results:
                try:
                    st.session_state.log_ids[key(p)] = plog.record_processed(p, user)
                except Exception:
                    log.exception("Writing processing log failed for %s", up.name)
            first = results[0]
            log.info("Extracted %s: %d return(s) %s, model %s, %d in / %d out tokens, %.1fs, user %s",
                     up.name, len(results), [p.extracted.document_no for p in results], first.model,
                     first.input_tokens, first.output_tokens, time.monotonic() - started, user)
        if reason:
            st.session_state.failed[up.name] = reason
            log.warning("Failed %s (user %s): %s", up.name, user, reason)
    bar.progress(1.0, text="Done")


# ---------- results ----------

if not user:   # downloads must be logged under a username (duplicate check), so no results while signed out
    if st.session_state.processed or st.session_state.failed:
        st.info("Results are hidden while nobody is signed in. Type your username again to see and download them.")
    st.stop()

for name, reason in st.session_state.failed.items():
    st.error(f"**{name}**: {reason}")

for p in st.session_state.processed:
    ex = p.extracted
    errors = [i for i in p.issues if i.severity == Severity.ERROR]
    status = "❌ needs fixing" if errors else "✅ ready"
    with st.expander(f"{status} · {p.source_label} · {ex.customer_name} · {ex.branch_name or ''} · {ex.document_no}",
                     expanded=bool(errors)):
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Document no.", ex.document_no)
        c2.metric("Customer", p.customer_key or "unknown")
        c3.metric("Debtor code", p.debtor_code or "blank")
        c4.metric("Branch code", p.branch_code or "blank")
        c5.metric("Lines", len(ex.lines))
        c6.metric("Total qty", f"{sum(l.quantity for l in ex.lines).normalize():f}")
        show_return(p)
        if errors:
            st.caption("Fix the errors above before this return can be exported. "
                       "(Editing lines on this screen comes next.)")
        else:
            rid = st.session_state.log_ids.get(key(p))
            st.download_button("Download Excel", build_workbook(p), file_name=export_file_name(p),
                               key=f"dl-{key(p)}", on_click=record_export,
                               args=([rid] if rid else [], "excel"))

ready = [p for p in st.session_state.processed if not p.has_errors]
if len(ready) > 1:
    ids = [st.session_state.log_ids[key(p)] for p in ready if key(p) in st.session_state.log_ids]
    st.download_button(f"Download all {len(ready)} ready returns as a zip", build_zip(ready),
                       file_name="return_requests.zip", type="primary",
                       on_click=record_export, args=(ids, "zip"))
