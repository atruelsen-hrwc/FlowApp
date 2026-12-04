"""
flowcalc.field
===============

Discharge calculation from HRWC field-collected transect data, using a
trapezoidal (mid-section) method. Ported unchanged (logic-wise) from
the `flowcalc_trapezoidal()` / `field_discharge_vectorized()` functions
in the original sl_FlowCalc_All.py.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def flowcalc_trapezoidal(data: pd.DataFrame) -> float | str:
    """
    Calculate the discharge of a single transect (one unique
    ParentGlobalID) using a trapezoidal (mid-section) Riemann sum.

    Parameters
    ----------
    data : pd.DataFrame
        Flow data for a single transect, with columns 'Distance',
        'Depth', 'Velocity', 'Edge_of_Water___Minimum',
        'Edge_of_Water___Maximum'.

    Returns
    -------
    float
        Discharge in cfs, or the string 'Error: Missing Data' if the
        computed value is NaN (e.g. a required field was blank).
    """
    required_cols = ["Distance", "Depth", "Velocity", "Edge_of_Water___Minimum", "Edge_of_Water___Maximum"]
    missing = [c for c in required_cols if c not in data.columns]
    if missing:
        raise ValueError(
            f"flowcalc_trapezoidal: missing required column(s) {missing}. "
            f"Columns present: {list(data.columns)}"
        )

    distance = np.array(data["Distance"], dtype=float)
    depth = np.array(data["Depth"], dtype=float)
    velocity = np.array(data["Velocity"], dtype=float)
    edgemin = np.array(data["Edge_of_Water___Minimum"], dtype=float)
    edgemax = np.array(data["Edge_of_Water___Maximum"], dtype=float)

    n = len(data)
    if n == 0:
        return 0.0

    # The mid-section method requires verticals to be ordered along the
    # transect, since each vertical's assigned width is derived from its
    # immediate neighbors. Nothing upstream guarantees the rows for a
    # given ParentGlobalID arrive in that order (e.g. Survey123 export
    # order can differ from field-collection/distance order), so sort
    # explicitly here rather than assuming it.
    sort_idx = np.argsort(distance)
    distance = distance[sort_idx]
    depth = depth[sort_idx]
    velocity = velocity[sort_idx]
    edgemin = edgemin[sort_idx]
    edgemax = edgemax[sort_idx]

    # --- Length assigned to each vertical (mid-section method) ---
    length = np.zeros(n, dtype=float)

    # Intermediate points (j=1..n-2): half the distance to each neighbor
    length[1 : n - 1] = np.abs((distance[2:] - distance[:-2]) / 2.0)

    if n == 1:
        # A single reading point: no neighboring vertical on either side,
        # so the whole channel width (edge to edge) is assigned to it.
        # The n>=2 formula below indexes distance[1], which doesn't
        # exist when n==1 -- this branch avoids that IndexError.
        length[0] = np.abs(edgemax[0] - edgemin[0])
    else:
        # First point: half to the water's edge, half to the next vertical
        length[0] = np.abs((distance[0] - edgemin[0]) / 2.0 + (distance[1] - distance[0]) / 2.0)

        # Last point: half to the previous vertical, half to the water's edge
        length[n - 1] = np.abs((edgemax[n - 1] - distance[n - 1]) / 2.0 + (distance[n - 1] - distance[n - 2]) / 2.0)

    # --- Depth averaging on each side of a vertical ---
    depth_l = np.zeros(n, dtype=float)
    depth_r = np.zeros(n, dtype=float)

    depth_l[1 : n - 1] = (depth[1 : n - 1] + depth[0 : n - 2]) / 2.0
    depth_r[1 : n - 1] = (depth[2:n] + depth[1 : n - 1]) / 2.0

    if n >= 1:
        depth_l[0] = depth[0]
        depth_r[0] = depth[0]
    if n >= 2:
        depth_l[n - 1] = depth[n - 1]
        depth_r[n - 1] = depth[n - 1]

    # --- Area, cell discharge, total discharge ---
    area_cell = ((depth_l + depth_r) / 2.0) * length
    q_cell = area_cell * velocity
    q = np.sum(q_cell)

    if math.isnan(q):
        return "Error: Missing Data"
    return q


def field_discharge_vectorized(csv_df: pd.DataFrame) -> pd.DataFrame:
    """
    Driver function. Applies flowcalc_trapezoidal() to every transect
    (grouped by ParentGlobalID) in the uploaded field data at once.

    Parameters
    ----------
    csv_df : pd.DataFrame
        Raw flow data covering many transects, as exported/cleaned from
        Survey123.

    Returns
    -------
    pd.DataFrame
        One row per transect: Site_ID, Collection_Date, Collection_Time,
        Discharge (cfs, rounded to 2 decimals), Staff_Gauge_Measurement.
    """
    required_cols = [
        "ParentGlobalID", "Distance", "Depth", "Velocity",
        "Edge_of_Water___Minimum", "Edge_of_Water___Maximum",
        "Site_ID", "Staff_Gauge_Measurements", "Collection_Date", "Collection_Time",
    ]
    missing = [c for c in required_cols if c not in csv_df.columns]
    if missing:
        raise ValueError(
            f"field_discharge_vectorized: uploaded file is missing required column(s) "
            f"{missing}. Columns present: {list(csv_df.columns)}"
        )

    grouped = csv_df.groupby("ParentGlobalID")

    q_series = grouped.apply(flowcalc_trapezoidal)

    first_row_data = grouped[["Site_ID", "Staff_Gauge_Measurements", "Collection_Date", "Collection_Time"]].first()

    discharges = pd.DataFrame({
        "Site_ID": first_row_data["Site_ID"],
        "Collection_Date": first_row_data["Collection_Date"],
        "Collection_Time": first_row_data["Collection_Time"],
        "Discharge": pd.to_numeric(q_series, errors="coerce").round(2),
        "Staff_Gauge_Measurement": pd.to_numeric(first_row_data["Staff_Gauge_Measurements"], errors="coerce"),
    })
    return discharges
