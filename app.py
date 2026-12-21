"""Goods Return -> RC Return Request.

Run: streamlit run app.py

Pages: Extract (upload, check, download) and History (processing log).
Users are created by the admin: python scripts/manage_users.py add <username> "<Name>"
Not done yet: editing flagged lines, saving confirmed matches, passwords / admin page.
"""
import streamlit as st

from invoice_extractor.webapp import user_login

st.set_page_config(page_title="Goods Return → RC", layout="wide")

user_login()

st.navigation([
    st.Page("views/extract.py", title="Extract", icon="📄", default=True),
    st.Page("views/history.py", title="History", icon="🗂️"),
]).run()
