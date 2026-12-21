"""Goods Return -> RC Return Request.

Run: streamlit run app.py

Pages: Extract (upload, check, download) and History (processing log).
Not done yet: editing flagged lines, saving confirmed matches, proper login.
"""
import streamlit as st

from invoice_extractor.webapp import user_picker

st.set_page_config(page_title="Goods Return → RC", layout="wide")

user_picker()

st.navigation([
    st.Page("views/extract.py", title="Extract", icon="📄", default=True),
    st.Page("views/history.py", title="History", icon="🗂️"),
]).run()
