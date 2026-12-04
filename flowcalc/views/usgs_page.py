"""
flowcalc/views/usgs_page.py
==============================

USGS gauge discharge lookup page. UI orchestration only -- fetch logic
lives in flowcalc.usgs. The progress bar / status container that used
to be built directly inside the fetch driver (see flowcalc/usgs.py
module docstring) now lives here, driven by a progress_callback passed
into fetch_all_discharges_parallel().
"""

import hashlib

import pandas as pd
import streamlit as st

from flowcalc.assets import load_usgs_template
from flowcalc.usgs import fetch_all_discharges_parallel

st.title("Scrape Discharge Data from USGS Website")
st.write(
    "The purpose of this section is to automate the process of scraping "
    "discharge data from the USGS website. Follow the "
    "instructions below to complete this process once the field season has "
    "concluded and chemistry and flow data have been collected."
)

# ---------------------------------------------------------------------------
# 1. Download Data from Survey123
# ---------------------------------------------------------------------------

st.header("1. Download Data from Survey123")

st.write("Sample text")

# ---------------------------------------------------------------------------
# 2. Load Input Excel File
# ---------------------------------------------------------------------------

st.header("2. Load Input Excel File")
st.write("Press the button below to download a template of the data file:")

@st.cache_data
def _cached_template_bytes() -> bytes:
    return load_usgs_template()

try:
    st.download_button(
        label="Download Template Excel File",
        data=_cached_template_bytes(),
        file_name="USGSFlowCalcTemplate.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary"
    )
except FileNotFoundError as e:
    st.error(str(e))

st.write("Load data from the original spreadsheet into this template...")

# ---------------------------------------------------------------------------
# 3. Upload Loaded Excel File
# ---------------------------------------------------------------------------

st.header("3. Upload Loaded Excel File")

this_year = st.number_input("Most recent year of data collection", min_value=2000, max_value=2100, value=2025)

USGSflow_xlsx = st.file_uploader("Upload the loaded Excel file below:", type="xlsx")

if not USGSflow_xlsx:
    st.info("Upload the loaded Excel file to continue.")
    st.stop()

try:
    data_df = pd.read_excel(USGSflow_xlsx)
except Exception as e:
    st.error(f"Couldn't read this file as an Excel file: {e}")
    st.stop()

st.write("Uploaded data preview:")
st.dataframe(data_df)

# ---------------------------------------------------------------------------
# 4. Run Analysis
# ---------------------------------------------------------------------------

st.header("4. Run Analysis")

run = st.button("Scrape discharge data from USGS.", type="primary")

# ---------------------------------------------------------------------------
# 5. Results
# ---------------------------------------------------------------------------

st.header("5. Results")

file_key = hashlib.md5(USGSflow_xlsx.getvalue()).hexdigest()

if run and st.session_state.get("usgs_discharges_key") != file_key:
    with st.status("Processing USGS data...", expanded=True) as status:
        progress_bar = st.progress(0.0)

        def _update_progress(completed: int, total: int) -> None:
            if total:
                progress_bar.progress(completed / total, text=f"Completed {completed}/{total} requests")

        try:
            discharges_df, errors = fetch_all_discharges_parallel(
                data_df, max_workers=10, progress_callback=_update_progress
            )
        except ValueError as e:
            status.update(label="Data Processing Failed", state="error", expanded=True)
            st.error(f"Couldn't process this file: {e}")
            st.stop()

        progress_bar.empty()
        if errors:
            status.update(
                label=f"Completed with {len(errors)} failed row(s) - see details below",
                state="error",
                expanded=False,
            )
        else:
            status.update(label="Data Processing Complete!", state="complete", expanded=False)

    st.session_state["usgs_discharges_key"] = file_key
    st.session_state["usgs_discharges_df"] = discharges_df
    st.session_state["usgs_errors"] = errors

# Render from session state (not from the button) so results survive reruns
# such as clicking the download button or changing another widget.
if st.session_state.get("usgs_discharges_key") == file_key:
    discharges_df = st.session_state["usgs_discharges_df"]
    errors = st.session_state["usgs_errors"]

    if errors:
        st.warning(
            f"{len(errors)} row(s) could not be processed. The downloaded file "
            "will contain 'Data Missing' for those rows."
        )
        for idx, err in errors:
            st.error(f"Error in row {idx}: {err}")

    if discharges_df.empty:
        st.warning("No data found to process.")
    else:
        discharges_df = discharges_df.fillna("Data Missing")

        discharges_csv = discharges_df.to_csv(index=False)
        st.write("Processed data preview:")
        st.dataframe(discharges_df)

        st.download_button(
            label="Download processed CSV Data",
            data=discharges_csv,
            file_name=f"{this_year}_USGSDischarges_All.csv",
            mime="text/csv",
            type="primary"
        )
else:
    st.info("Click the button above to scrape discharge data.")
