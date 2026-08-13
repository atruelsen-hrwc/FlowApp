"""
flowcalc
========

Discharge-calculation logic for the HRWC Flow Data Processing Tool.

Split out of the original single-file app `sl_FlowCalc_All.py`:

    flowcalc.field   -> field-collected transect discharge (trapezoidal method)
    flowcalc.usgs     -> USGS gauge discharge lookup (web scrape + interpolation)
    flowcalc.assets    -> bundled static file loading (e.g. the USGS input template)

Everything in this package is pure/reusable logic with no Streamlit
calls (st.*) -- all UI lives in flowcalc_app.py and flowcalc/views/.
This mirrors the ChemFlow project structure: package = logic,
app/views = orchestration only.
"""
