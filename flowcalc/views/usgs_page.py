"""
flowcalc/views/usgs_page.py
==============================

USGS gauge discharge lookup page. UI orchestration only -- fetch logic
lives in flowcalc.usgs. The progress bar / status container that used
to be built directly inside the fetch driver (see flowcalc/usgs.py
module docstring) now lives here, driven by a progress_callback passed
into fetch_all_discharges_parallel().
"""

import pandas as pd
import streamlit as st

from flowcalc.assets import load_usgs_template
from flowcalc.usgs import fetch_all_discharges_parallel

st.title("Discharge Calculation from USGS Sites")
st.write(
    "The purpose of this section is to automate the process of scraping "
    "discharge data from the USGS website. Follow the "
    "instructions below to complete this process once the field season has "
    "concluded and chemistry and flow data have been collected."
)

st.header("Download Data from Survey123")
st.write("Sample text")

st.header("Load Input Excel File")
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
    )
except FileNotFoundError as e:
    st.error(str(e))

st.write("Load data from the original spreadsheet into this template...")

st.header("Upload Loaded Input File")
st.write("Upload the loaded input file below:")

USGSflow_xlsx = st.file_uploader("Loaded Excel file:", type="xlsx")

if USGSflow_xlsx is not None:
    data_df = pd.read_excel(USGSflow_xlsx)

    st.write("Uploaded Data Preview:")
    st.dataframe(data_df)

    with st.status("Processing USGS data...", expanded=True) as status:
        progress_bar = st.progress(0.0)

        def _update_progress(completed: int, total: int) -> None:
            progress_bar.progress(completed / total, text=f"Completed {completed}/{total} requests")

        try:
            discharges_df, errors = fetch_all_discharges_parallel(
                data_df, max_workers=10, progress_callback=_update_progress
            )
        except ValueError as e:
            status.update(label="Data Processing Failed", state="error", expanded=True)
            st.error(f"Couldn't process this file: {e}")
            st.stop()

        for idx, err in errors:
            st.error(f"Error in row {idx}: {err}")

        progress_bar.empty()
        status.update(label="Data Processing Complete!", state="complete", expanded=False)

    if discharges_df.empty:
        st.warning("No data found to process.")
    else:
        discharges_df = discharges_df.fillna("Data Missing")

        discharges_csv = discharges_df.to_csv(index=False)
        st.write("Processed Data Preview:")
        st.dataframe(discharges_df)

        st.write("Data processing complete! Download processed data here:")

        year = st.session_state.get("flow_year", "")
        file_year = year.strip() if isinstance(year, str) and year.strip() else "UnknownYear"
        if file_year == "UnknownYear":
            st.info(
                "No year was entered on the Field Discharge page, so the download "
                "is named 'UnknownYear_USGSDischarges_All.csv'."
            )

        st.download_button(
            label="Download CSV Data",
            data=discharges_csv,
            file_name=f"{file_year}_USGSDischarges_All.csv",
            mime="text/csv",
        )
