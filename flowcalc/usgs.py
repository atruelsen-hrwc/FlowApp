"""
flowcalc.usgs
==============

Discharge lookup from USGS gauge data: builds request URLs, scrapes the
USGS tab-separated web service, and interpolates discharge at a target
sample datetime.
"""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

import pandas as pd
import requests

# Number of decimal places that reported discharge values are rounded to.
DISCHARGE_DECIMALS = 3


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

        # Parse from the response text already fetched above, rather than
        # calling pd.read_csv(url, ...) directly. The latter would issue a
        # second HTTP request for the same URL -- doubling load on the USGS
        # service (worse under the ThreadPoolExecutor's concurrent workers)
        # and risking that the two requests return inconsistent data.
        df = pd.read_csv(io.StringIO(response.text), sep="\t", skiprows=header_index, header=0, comment="#")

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
    string form.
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


def get_discharge_vectorized(df: Optional[pd.DataFrame], target_datetime: pd.Timestamp) -> tuple[float | str, str]:
    """
    Get the discharge and approval status at (or interpolated around) a target datetime
    from a scraped USGS DataFrame.

    Returns (discharge, approval_code).
    """
    if df is None or df.empty:
        return "Missing Data", "Missing Data"

    column_names = list(df.columns)
    if len(column_names) < 5:
        return "Missing Data", "Missing Data"

    try:
        val_col = column_names[4]
        # Column 5 contains the qualification/approval code (e.g., 'P' or 'A')
        cd_col = column_names[5] if len(column_names) > 5 else None

        df["discharge_float"] = pd.to_numeric(df[val_col], errors="coerce")

        exact_match = df[df["datetime"] == target_datetime]
        if not exact_match.empty:
            q = float(exact_match.iloc[0]["discharge_float"])
            # Only trust the exact-timestamp reading if it actually parsed
            # to a real number. Otherwise fall through to interpolating
            # from the surrounding readings instead of silently returning
            # NaN (which would break the "Missing Data" convention used
            # everywhere else in this function).
            if pd.notna(q):
                code = (
                    str(exact_match.iloc[0][cd_col])
                    if cd_col and pd.notna(exact_match.iloc[0][cd_col])
                    else "Unknown"
                )
                return round(q, DISCHARGE_DECIMALS), code

        before = df[df["datetime"] < target_datetime]
        after = df[df["datetime"] > target_datetime]

        if not before.empty and not after.empty:
            q1 = before.iloc[-1]["discharge_float"]
            q2 = after.iloc[0]["discharge_float"]
            if pd.notna(q1) and pd.notna(q2):
                q_avg = round(float((q1 + q2) / 2), DISCHARGE_DECIMALS)
                
                # Combine codes if they differ between before/after readings
                code1 = str(before.iloc[-1][cd_col]) if cd_col and pd.notna(before.iloc[-1][cd_col]) else ""
                code2 = str(after.iloc[0][cd_col]) if cd_col and pd.notna(after.iloc[0][cd_col]) else ""
                
                if code1 == code2:
                    code = code1
                else:
                    code = f"{code1}/{code2}".strip("/")
                return q_avg, code or "Unknown"

        return "Missing Data", "Missing Data"
    except Exception:
        return "Missing Data", "Missing Data"


def fetch_single_discharge(site_no: str, date: str, time: str, site_id: str, url: str) -> tuple:
    """
    Fetch discharge and approval code for a single site/date/time.
    Returns (site_id, date, time, discharge, approval).
    """
    try:
        df = scrape_usgs_to_dataframe(url)
        datetime_str = f"{date} {time}"
        target_datetime = pd.to_datetime(datetime_str, format="%Y-%m-%d %H:%M:%S")
        discharge, approval = get_discharge_vectorized(df, target_datetime)
        return (site_id, date, time, discharge, approval)
    except Exception:
        return (site_id, date, time, "Missing Data", "Missing Data")


def fetch_all_discharges_parallel(
    excel_df: pd.DataFrame,
    max_workers: int = 10,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> tuple[pd.DataFrame, list[tuple[int, str]]]:
    """
    Fetch USGS discharge and approval status for every row in excel_df in parallel.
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
        return pd.DataFrame(columns=["Site_ID", "Collection_Date", "Collection_Time", "Discharge", "Approval"]), []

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
                results.append((idx, (site_ids[idx], dates[idx], times[idx], "Missing Data", "Missing Data")))

            completed += 1
            if progress_callback is not None:
                progress_callback(completed, total_records)

    results.sort(key=lambda x: x[0])
    data_records = [r[1] for r in results]
    columns = ["Site_ID", "Collection_Date", "Collection_Time", "Discharge", "Approval"]
    discharge_df = pd.DataFrame(data_records, columns=columns)

    return discharge_df, errors