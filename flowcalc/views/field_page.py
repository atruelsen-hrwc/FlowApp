"""
flowcalc/views/field_page.py
==============================

Field-collected transect discharge calculation page. UI orchestration
only -- discharge logic lives in flowcalc.field.
"""

import pandas as pd
import streamlit as st

from flowcalc.field import field_discharge_vectorized

st.title("Discharge Calculation from Field Collected Flow Data")
st.write(
    "The purpose of this section is to automate the process of calculating "
    "stream discharge from HRWC field collected transect data. Follow the "
    "instructions below to complete this process once the field season has "
    "concluded and chemistry and flow data have been collected."
)

st.header("Download Data from Survey123")
st.write(
    "Login to Survey123 and navigate to the Chemistry and Flow "
    "Monitoring Survey. Select all data records from the previous field "
    "season and export them as a CSV file. Perform manual QA/QC ..."
)

year = st.text_input("Please enter the year in which these data were collected:")
st.session_state["flow_year"] = year

st.header("Upload Cleaned Data File")
st.write("Upload the cleaned CSV data file below.")

fieldflow_csv = st.file_uploader("Cleaned CSV file:", type="csv")

if fieldflow_csv is not None:
    data_df = pd.read_csv(fieldflow_csv)

    st.write("Uploaded Data Preview:")
    st.dataframe(data_df)

    try:
        discharges_df = field_discharge_vectorized(data_df)
    except ValueError as e:
        st.error(f"Couldn't process this file: {e}")
        st.stop()

    discharges_df = discharges_df.fillna("Data Missing")

    discharges_csv = discharges_df.to_csv(index=False)
    st.write("Processed Data Preview:")
    st.dataframe(discharges_df)

    st.write("Data processing complete! Download processed data here:")

    if not year.strip():
        st.warning("Enter a year above to name the download file (using 'UnknownYear' for now).")
    file_year = year.strip() if year.strip() else "UnknownYear"

    st.download_button(
        label="Download CSV Data",
        data=discharges_csv,
        file_name=f"{file_year}_FieldDischarges_All.csv",
        mime="text/csv",
    )
