"""Streamlit UI: upload PDFs -> review flagged lines -> download AutoCount Excel.

Run: streamlit run app.py
Framework only: the review/edit screen and DB wiring are TODO.
"""
import streamlit as st

from invoice_extractor.export import ExportBlocked, build_workbook
from invoice_extractor.models import Severity

st.set_page_config(page_title="Invoice → AutoCount", layout="wide")
st.title("Invoice → AutoCount")

# TODO: login (company SSO or reverse proxy) so every action is logged per user.
# TODO: build Services from db.py (SqlMappingRepository, ProcessingLog, AutoCountReader).

if "processed" not in st.session_state:
    st.session_state.processed = []

uploads = st.file_uploader("Upload invoice PDFs", type="pdf", accept_multiple_files=True)

if uploads and st.button("Extract"):
    from invoice_extractor.pipeline import process_pdf  # noqa: F401  (wired once Services exist)
    st.warning("Extraction pipeline is not wired to the database yet.")

for p in st.session_state.processed:
    errors = [i for i in p.issues if i.severity == Severity.ERROR]
    with st.expander(f"{p.file_name}: {p.extracted.supplier_invoice_no} "
                     f"({'needs fixing' if errors else 'OK'})", expanded=bool(errors)):
        for i in p.issues:
            (st.error if i.severity == Severity.ERROR else st.warning)(
                f"{'Line ' + str(i.line_no) + ': ' if i.line_no else ''}{i.message}")
        st.dataframe([{
            "Line": ml.source.line_no, "Supplier code": ml.source.supplier_item_code,
            "Description": ml.source.description, "Item code": ml.item_code, "UOM": ml.uom,
            "Qty": ml.quantity, "Match": ml.match.value,
        } for ml in p.lines])
        # TODO: editable grid for item code / UOM; confirmed edits -> mapping table + review_edit log.

if st.session_state.processed:
    try:
        data = build_workbook(st.session_state.processed)
        st.download_button("Download AutoCount Excel", data, file_name="autocount_import.xlsx")
    except ExportBlocked as e:
        st.error(str(e))
