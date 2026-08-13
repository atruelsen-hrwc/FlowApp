"""
flowcalc.usgs
==============

Discharge lookup from USGS gauge data: builds request URLs, scrapes the
USGS tab-separated web service, and interpolates discharge at a target
sample datetime.

Behavior change from the original sl_FlowCalc_All.py
-------------------------------------------------------
`USGS_discharge_vectorized()` in the original file called `st.status`,
`st.progress`, `st.warning`, and `st.error` directly -- meaning the
fetch logic couldn't run, or be tested, outside a live Streamlit
session. `fetch_all_discharges_parallel()` below is the same
parallelized fetch, but Streamlit-free: progress is reported through an
optional `progress_callback(completed, total)` argument, and errors are
returned in the result rather than written to the UI. The Streamlit
progress bar / status container now lives in flowcalc/views/usgs_page.py,
which passes in a callback that updates `st.progress`.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

import pandas as pd
import requests


def scrape_usgs_to_dataframe(url: str) -> Optional[pd.DataFrame]:
    """
    Scrape tab-separated data from a USGS instantaneous-values URL into
    a DataFrame, auto-detecting how many header/comment lines to skip.

    Returns None on any request or parsing error (network issue, no
    data for that site/date, unexpected format, etc.).
    """
    try:
        response = requests.get(url)
        response.raise_for_status()
        lines = response.text.splitlines()

        header_index = -1
        for i, line in enumerate(lines):
            if not line.startswith("#") and "agency_cd" in line and "\t" in line:
                header_index = i
                break

        if header_index == -1:
            return None

        df = pd.read_csv(url, sep="\t", skiprows=header_index, header=0, comment="#")

        if len(df) > 1:
            df.drop(df.index[0], inplace=True)

        df.dropna(how="all", inplace=True)
        df.reset_index(drop=True, inplace=True)

        if "datetime" in df.columns:
            df["datetime"] = df["datetime"].astype(str).str.strip()
            df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
            df.dropna(subset=["datetime"], inplace=True)

        return df

    except requests.exceptions.RequestException:
        return None
    except Exception:
        return None


def _normalize_usgs_site_number(site_no) -> str:
    """
    Normalize a USGS site number to its standard 8-digit, zero-padded
    string form, regardless of how it arrived from the input Excel
    file (int, float, or string -- with or without a leading zero
    already present).

    The original app always built the URL as f"0{site_no}", which
    silently produced wrong or malformed requests in two real cases
    found during testing:
      - site_no read from Excel as a float (e.g. 4174490.0) ->
        "04174490.0", an invalid site number containing a decimal point.
      - site_no already stored as a zero-padded string (e.g.
        "04174490") -> "004174490", double-prepending the zero and
        querying the wrong (nonexistent) site.
    """
    s = str(site_no).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.lstrip("0")
    return s.zfill(8)


def build_url_batch(site_nos, dates) -> list[tuple[str, str, str]]:
    """
    Build USGS instantaneous-values request URLs for a batch of
    (site_no, date) pairs.

    Returns
    -------
    list[tuple[str, str, str]]
        (site_no, date, url) tuples, in the same order as the inputs.
    """
    domain = "https://waterservices.usgs.gov/nwis/iv/"
    urls = []
    for site_no, date in zip(site_nos, dates):
        normalized_site_no = _normalize_usgs_site_number(site_no)
        site_param = f"?sites={normalized_site_no}"
        date_param = f"&agencyCd=USGS&startDT={date}&endDT={date}"
        url = f"{domain}{site_param}{date_param}&parameterCd=00060&format=rdb"
        urls.append((site_no, date, url))
    return urls


def get_discharge_vectorized(df: Optional[pd.DataFrame], target_datetime: pd.Timestamp):
    """
    Get the discharge at (or interpolated around) a target datetime
    from a scraped USGS DataFrame.

    Returns an exact match if one exists; otherwise the average of the
    nearest reading before and after the target time. Returns the
    string 'Missing Data' if no usable data is available.
    """
    if df is None or df.empty:
        return "Missing Data"

    column_names = list(df.columns)
    if len(column_names) < 5:
        return "Missing Data"

    try:
        df["discharge_float"] = pd.to_numeric(df[column_names[4]], errors="coerce")

        exact_match = df[df["datetime"] == target_datetime]
        if not exact_match.empty:
            return float(exact_match.iloc[0]["discharge_float"])

        before = df[df["datetime"] < target_datetime]
        after = df[df["datetime"] > target_datetime]

        if not before.empty and not after.empty:
            q1 = before.iloc[-1]["discharge_float"]
            q2 = after.iloc[0]["discharge_float"]
            if pd.notna(q1) and pd.notna(q2):
                return float((q1 + q2) / 2)

        return "Missing Data"
    except Exception:
        return "Missing Data"


def fetch_single_discharge(site_no: str, date: str, time: str, site_id: str, url: str) -> tuple:
    """
    Fetch discharge for a single site/date/time (designed to run inside
    a thread pool). Returns (site_id, date, time, discharge) -- never
    raises; on any error, discharge is the string 'Missing Data'.
    """
    try:
        df = scrape_usgs_to_dataframe(url)
        datetime_str = f"{date} {time}"
        target_datetime = pd.to_datetime(datetime_str, format="%Y-%m-%d %H:%M:%S")
        discharge = get_discharge_vectorized(df, target_datetime)
        return (site_id, date, time, discharge)
    except Exception:
        return (site_id, date, time, "Missing Data")


def fetch_all_discharges_parallel(
    excel_df: pd.DataFrame,
    max_workers: int = 10,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> tuple[pd.DataFrame, list[tuple[int, str]]]:
    """
    Fetch USGS discharge for every row in excel_df, in parallel.

    Streamlit-free driver, replacing USGS_discharge_vectorized() from
    the original app -- see module docstring. Pass `progress_callback`
    to report progress (e.g. update a Streamlit progress bar); it's
    called as `progress_callback(completed_count, total_count)` after
    each row finishes.

    Parameters
    ----------
    excel_df : pd.DataFrame
        Must contain columns: 'Collection_Date_text', 'Collection_Time_text',
        'USGS Gauge', 'Site_ID'.
    max_workers : int, default 10
        Thread pool size for parallel USGS requests.
    progress_callback : callable, optional
        `f(completed: int, total: int) -> None`, called after each
        request completes.

    Returns
    -------
    (discharge_df, errors)
        discharge_df : pd.DataFrame with columns Site_ID, Collection_Date,
            Collection_Time, Discharge.
        errors : list of (row_index, error_message) for rows that raised
            an exception during processing (empty list if none did).
    """
    required_cols = ["Collection_Date_text", "Collection_Time_text", "USGS Gauge", "Site_ID"]
    missing = [c for c in required_cols if c not in excel_df.columns]
    if missing:
        raise ValueError(
            f"fetch_all_discharges_parallel: uploaded file is missing required column(s) "
            f"{missing}. Columns present: {list(excel_df.columns)}"
        )

    df = excel_df.copy()
    df["datetime"] = pd.to_datetime(
        df["Collection_Date_text"].astype(str) + " " + df["Collection_Time_text"].astype(str),
        format="%Y-%m-%d %H:%M:%S",
        errors="coerce",
    )
    df.dropna(subset=["datetime"], inplace=True)

    site_nos = df["USGS Gauge"].values
    dates = df["Collection_Date_text"].values
    times = df["Collection_Time_text"].values
    site_ids = df["Site_ID"].values

    total_records = len(site_nos)
    if total_records == 0:
        return pd.DataFrame(columns=["Site_ID", "Collection_Date", "Collection_Time", "Discharge"]), []

    urls = build_url_batch(site_nos, dates)

    results = []
    errors: list[tuple[int, str]] = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetch_single_discharge, site_no, date, times[i], site_ids[i], url): i
            for i, (site_no, date, url) in enumerate(urls)
        }

        completed = 0
        for future in as_completed(futures):
            idx = futures[future]
            try:
                result = future.result()
                results.append((idx, result))
            except Exception as e:
                errors.append((idx, str(e)))
                results.append((idx, (site_ids[idx], dates[idx], times[idx], "Missing Data")))

            completed += 1
            if progress_callback is not None:
                progress_callback(completed, total_records)

    results.sort(key=lambda x: x[0])
    data_records = [r[1] for r in results]
    columns = ["Site_ID", "Collection_Date", "Collection_Time", "Discharge"]
    discharge_df = pd.DataFrame(data_records, columns=columns)

    return discharge_df, errors
