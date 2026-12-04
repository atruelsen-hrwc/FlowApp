"""
flowcalc/views/field_page.py
==============================

Field-collected transect discharge calculation page. UI orchestration
only -- discharge logic lives in flowcalc.field.
"""

import hashlib

import pandas as pd
import streamlit as st

from flowcalc.field import field_discharge_vectorized

st.title("Calculate Discharge from Field Collected Data")
st.write(
    "The purpose of this section is to automate the process of calculating "
    "stream discharge from HRWC field collected transect data. Follow the "
    "instructions below to complete this process once the field season has "
    "concluded and chemistry and flow data have been collected."
)

# ---------------------------------------------------------------------------
# 1. Download Data
# ---------------------------------------------------------------------------

st.header("1. Download Data from Survey123")
st.write(
    "Login to Survey123 and navigate to the Chemistry and Flow "
    "Monitoring Survey. Select all data records from the previous field "
    "season and export them as a CSV file. Perform manual QA/QC ..."
)

this_year = st.number_input("Most recent year of data collection", min_value=2000, max_value=2100, value=2025)
st.session_state["flow_year"] = this_year

# ---------------------------------------------------------------------------
# 2. Upload Cleaned Data File
# ---------------------------------------------------------------------------

st.header("2. Upload Cleaned Data File")

fieldflow_csv = st.file_uploader("Upload the cleaned CSV data file below", type="csv")

if not fieldflow_csv:
    st.info("Upload the cleaned CSV file to continue.")
    st.stop()

try:
    data_df = pd.read_csv(fieldflow_csv)
except Exception as e:
    st.error(f"Couldn't read this file as a CSV: {e}")
    st.stop()

st.write("Uploaded data preview:")
st.dataframe(data_df)

# ---------------------------------------------------------------------------
# 3. Run analysis
# ---------------------------------------------------------------------------

st.header("3. Run Analysis")

run = st.button("Perform discharge calculations.", type="primary")

# ---------------------------------------------------------------------------
# 4. Results
# ---------------------------------------------------------------------------

st.header("4. Results")

file_key = hashlib.md5(fieldflow_csv.getvalue()).hexdigest()

if run and st.session_state.get("field_discharges_key") != file_key:
    try:
        discharges_df = field_discharge_vectorized(data_df)
    except ValueError as e:
        st.error(f"Couldn't process this file: {e}")
        st.stop()

    discharges_df = discharges_df.fillna("Data Missing")
    st.session_state["field_discharges_key"] = file_key
    st.session_state["field_discharges_df"] = discharges_df

# Render from session state (not from the button) so results survive reruns
# such as clicking the download button or changing another widget.
if st.session_state.get("field_discharges_key") == file_key:
    discharges_df = st.session_state["field_discharges_df"]

    if discharges_df.empty:
        st.warning("No transects were found to process in this file.")
    else:
        discharges_csv = discharges_df.to_csv(index=False)
        st.write("Processed data preview:")
        st.dataframe(discharges_df)

        st.success("Data processing complete!")

        st.download_button(
            label="Download processed CSV Data",
            data=discharges_csv,
            file_name=f"{this_year}_FieldDischarges_All.csv",
            mime="text/csv",
            type="primary"
        )
else:
    st.info("Click the button above to run the calculations.")
