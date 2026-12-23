"""Streamlit dashboard: a sales page and a data health page, read-only on the warehouse.

make dashboard            # or: uv run streamlit run src/ecommerce_elt/dashboard/app.py
"""

import streamlit as st

st.set_page_config(page_title="E-commerce ELT", layout="wide")
st.navigation([
    st.Page("pages/sales.py", title="Sales", default=True),
    st.Page("pages/health.py", title="Data health"),
]).run()  # fmt: skip
