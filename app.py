"""Streamlit UI: upload goods return PDFs -> review -> download AutoCount Return Request Excel.

Run: streamlit run app.py
Framework only: DB wiring and the editable review grid are TODO.
"""
import streamlit as st

from invoice_extractor.export import ExportBlocked, build_workbook, build_zip, export_file_name
from invoice_extractor.models import Severity

st.set_page_config(page_title="Goods Return → AutoCount", layout="wide")
st.title("Goods Return → AutoCount Return Request")

# TODO: login (company SSO or reverse proxy) so every action is logged per user.
# TODO: build Services: ExcelMappingRepository(settings.mapping_xlsx, CUSTOMERS) + ProcessingLog.

if "processed" not in st.session_state:
    st.session_state.processed = []

uploads = st.file_uploader("Upload goods return PDFs", type="pdf", accept_multiple_files=True)

if uploads and st.button("Extract"):
    st.warning("Extraction pipeline is not wired to the database yet.")

for p in st.session_state.processed:
    errors = [i for i in p.issues if i.severity == Severity.ERROR]
    title = f"{p.file_name}: {p.extracted.customer_name} {p.extracted.branch_name or ''} {p.extracted.document_no}"
    with st.expander(f"{title} ({'needs fixing' if errors else 'OK'})", expanded=bool(errors)):
        for i in p.issues:
            (st.error if i.severity == Severity.ERROR else st.warning)(
                f"{'Line ' + str(i.line_no) + ': ' if i.line_no else ''}{i.message}")
        st.dataframe([{
            "Line": ml.source.line_no, "Customer code": ml.source.customer_product_code,
            "Description": ml.source.description, "Item code": ml.item_code,
            "Other candidates": ", ".join(ml.alternatives), "Qty": ml.quantity, "Match": ml.match.value,
        } for ml in p.lines])
        # TODO: editable item code / UOM; confirmed edits -> mapping table + review_edit log.
        if not p.has_errors:
            st.download_button("Download Excel", build_workbook(p), file_name=export_file_name(p),
                               key=p.pdf_sha256)

ready = [p for p in st.session_state.processed if not p.has_errors]
if len(ready) > 1:
    try:
        st.download_button(f"Download all {len(ready)} as zip", build_zip(ready), file_name="return_requests.zip")
    except ExportBlocked as e:
        st.error(str(e))
