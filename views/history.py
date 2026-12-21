"""History page: search the processing log, look at a past return, download its Excel again."""
from datetime import date, timedelta
from io import BytesIO

import streamlit as st
from openpyxl import Workbook

from invoice_extractor.customers import CUSTOMERS
from invoice_extractor.export import build_workbook, export_file_name
from invoice_extractor.webapp import get_log, log, show_return
from invoice_extractor.webapp import get_users

st.title("History")

user = st.session_state.get("user")
if not user:   # the log holds customer and staff data: signed-in users only
    st.info("👈 Type your username in the sidebar to see the history.")
    st.stop()

plog = get_log()
names = {u.username: u.display_name for u in get_users().list()}
def shown(username):
    return names.get(username, username)

# ---------- filters ----------

c1, c2, c3, c4, c5 = st.columns([2, 1.3, 1.3, 1.2, 2])
dates = c1.date_input("Processed between", (date.today() - timedelta(days=30), date.today()), format="DD/MM/YYYY")
customer = c2.selectbox("Customer", [None] + [c.key for c in CUSTOMERS], format_func=lambda k: k or "All")
person = c3.selectbox("Processed by", [None] + plog.users(), format_func=lambda u: shown(u) if u else "Everyone")
status = c4.selectbox("Status", [None, "ready", "needs_fixing"],
                      format_func=lambda s: {None: "All", "ready": "✅ Ready", "needs_fixing": "❌ Needs fixing"}[s])
text = c5.text_input("Search document no., file, branch or branch code").strip() or None

date_from, date_to = (dates if isinstance(dates, tuple) and len(dates) == 2 else (dates[0], dates[0]) if dates
                      else (None, None))
rows = plog.search(date_from=date_from, date_to=date_to, customer_key=customer, user=person,
                   status=status, text=text)

table = [{
    "Processed": r.processed_at.strftime("%d/%m/%Y %H:%M"),
    "By": shown(r.processed_by),
    "Customer": r.customer_key or "",
    "Branch": r.branch_name or "",
    "Debtor code": r.debtor_code or "",
    "Branch code": r.branch_code or "",
    "Document no.": r.document_no,
    "Lines": r.line_count,
    "Total qty": r.total_qty or "",
    "Status": "✅ ready" if r.status == "ready" else "❌ needs fixing",
    "Exported": (f"{r.last_exported_at:%d/%m/%Y %H:%M} by {shown(r.last_exported_by)}" if r.exports else "not yet"),
    "File": r.file_name,
} for r in rows]

left, right = st.columns([4, 1])
left.caption(f"{len(rows)} return(s)" + (" (showing the latest 500)" if len(rows) == 500 else "")
             + ". Click a row to see its details.")


def history_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "History"
    if table:
        ws.append(list(table[0].keys()))
        for t in table:
            ws.append(list(t.values()))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


right.download_button("Download list as Excel", history_xlsx(), file_name=f"history_{date.today():%Y%m%d}.xlsx",
                      disabled=not rows)

picked = st.dataframe(table, hide_index=True, use_container_width=True,
                      on_select="rerun", selection_mode="single-row", key="history_table")

# ---------- one return ----------

sel = picked.selection.rows if picked else []
if sel:
    row = rows[sel[0]]
    found = plog.get(row.id)
    if not found:
        st.warning("This record could not be read.")
        st.stop()
    p, meta = found
    st.subheader(f"{p.extracted.document_no} · {p.extracted.customer_name} · {p.extracted.branch_name or ''}"
                 f"{' (' + p.branch_code + ')' if p.branch_code else ''}")
    st.caption(f"From {p.source_label}, processed {row.processed_at:%d/%m/%Y %H:%M} by {shown(row.processed_by)}"
               f" · model {meta['model'] or '?'} · {meta['input_tokens'] or 0} in / {meta['output_tokens'] or 0}"
               f" out tokens for the whole PDF")
    show_return(p)

    if p.has_errors:
        st.caption("This return had errors, so it can't be exported from here. Upload the PDF again on the "
                   "Extract page once the cause (e.g. a missing mapping) is fixed.")
    else:
        def record(ids=(row.id,)):
            try:
                plog.record_export(list(ids), user or "unknown", "history")
            except Exception:
                log.exception("Recording export failed for %s", ids)

        if row.exports:
            st.warning(f"Already exported {row.exports} time(s), last on {row.last_exported_at:%d/%m/%Y %H:%M} "
                       f"by {shown(row.last_exported_by)}. Download again only if the AutoCount import failed.")
        st.download_button("Download Excel again", build_workbook(p), file_name=export_file_name(p),
                           on_click=record, disabled=not user,
                           help=None if user else "Type your username in the sidebar first.")
