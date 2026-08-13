"""
flowcalc_app.py
================

Entrypoint for the HRWC Flow Data Processing Tool. Configures the page
and defines the two-page navigation (Field / USGS); all app content
lives in flowcalc/views/. Common setup (page config, shared header)
goes here since it runs before every page.

Run with:
    streamlit run flowcalc_app.py
"""

import streamlit as st

st.set_page_config(page_title="Flow Data Processing Tool", layout="wide")

st.markdown(
    "<h1 style='text-align: center;'>Flow Data Processing Tool</h1>"
    "<p style='text-align: center;'>Created by: Lute Smith, Last Updated: 06/17/2026</p>",
    unsafe_allow_html=True,
)

field_page = st.Page(
    "flowcalc/views/field_page.py",
    title="Field Discharge",
    icon=":material/water_drop:",
)
usgs_page = st.Page(
    "flowcalc/views/usgs_page.py",
    title="USGS Discharge",
    icon=":material/satellite_alt:",
)

pg = st.navigation([field_page, usgs_page])
pg.run()
