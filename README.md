# Flow Data Processing Tool (restructured)

A multipage Streamlit app replacing the single-file
`sl_FlowCalc_All.py`.

## Run it

```bash
pip install -r requirements.txt
streamlit run flowcalc_app.py
```

## Project layout

```
flowcalc_app.py          Entrypoint: page config, shared header, and
                          st.navigation() defining the two pages
flowcalc/
  field.py                 Field-collected transect discharge
                          (trapezoidal/mid-section method)
  usgs.py                   USGS gauge discharge lookup (scrape +
                          interpolate), parallelized fetch
  assets.py                 Loads the bundled USGS input template
  assets/
    USGSFlowCalcTemplate.xlsx
  views/
    field_page.py            UI for the Field Discharge page
    usgs_page.py              UI for the USGS Discharge page
requirements.txt
```

`flowcalc/*.py` (not `views/`) has no Streamlit calls in it -- pure
functions that take data in and return data out. All `st.*` calls live
in `flowcalc_app.py` and `flowcalc/views/*.py`. This mirrors the
ChemFlow project: package = logic, app/views = orchestration only.

## What changed vs. the original single file

1. **Multipage navigation**, using Streamlit's current recommended
   `st.Page` / `st.navigation` API (not the older magic `pages/`
   directory) -- `flowcalc_app.py` is the entrypoint/router, each
   section is its own file under `flowcalc/views/`.
2. **`st.title(..., text_alignment="center")` was not a valid call.**
   Checked against current Streamlit docs -- `st.title()` has no
   `text_alignment` parameter, so this would have raised a `TypeError`
   the moment the app ran. Replaced with an `st.markdown(...,
   unsafe_allow_html=True)` block using CSS `text-align: center` for
   the shared header in `flowcalc_app.py`; the per-page titles use
   plain `st.title()` (left-aligned, like the rest of Streamlit's
   defaults).
3. **The hardcoded template path is gone.**
   `~/Desktop/Python/HRWC/FlowProcessing/USGSFlowCalcTemplate.xlsx`
   only worked on the original author's machine. The template now
   lives in the project at `flowcalc/assets/USGSFlowCalcTemplate.xlsx`
   and is loaded by a path relative to `flowcalc/assets.py`, so it
   works wherever the project is cloned or deployed.
4. **USGS fetch logic no longer calls Streamlit directly.** The
   original `USGS_discharge_vectorized()` called `st.status`,
   `st.progress`, `st.warning`, and `st.error` from inside the fetch
   function itself, so it couldn't run or be tested outside a live
   Streamlit session. `flowcalc.usgs.fetch_all_discharges_parallel()`
   is the same parallelized fetch, but takes an optional
   `progress_callback(completed, total)` instead, and returns a list of
   per-row errors rather than writing them to the UI directly.
   `flowcalc/views/usgs_page.py` owns the `st.status`/`st.progress`
   widgets and passes in a callback that updates them.
5. **Dropped the unused `from PIL import Image` import** -- nothing in
   the original file used it.
6. **The download filename's `year` field is now guarded.** Previously
   an empty year input produced a filename like
   `_FieldDischarges_All.csv`. Now falls back to `"UnknownYear"` with a
   visible warning if left blank.
7. **`year` is now explicit shared state.** In the original single-page
   script, `year` was just a local variable available to both sections
   because they were the same script. Now that Field and USGS are
   separate pages, `year` is written to `st.session_state["flow_year"]`
   on the Field page and read back on the USGS page -- if you go
   straight to the USGS page without visiting Field first, the
   download falls back to `"UnknownYear"` (with a note telling you why).

## Stress-tested against edge cases

15 edge cases (empty/single-point transects, malformed dates, missing
columns, unusual gauge-number formats, network failures, etc.) were run
against the pipeline. Two real bugs were found and fixed:

- **USGS gauge-number formatting -- the important one.** The original
  code always built the request URL as `f"?sites=0{site_no}"`. Depending
  on how Excel stored the gauge number, this produced a wrong or
  invalid site number with no error raised:
  - A float gauge number (e.g. `4174490.0`) became `sites=04174490.0`
    -- an invalid site ID containing a decimal point.
  - A gauge number already stored as a zero-padded string (e.g.
    `"04174490"`) became `sites=004174490` -- silently querying the
    *wrong* USGS site.

  `flowcalc.usgs._normalize_usgs_site_number()` now handles int,
  float, and already-padded string input uniformly, verified to
  produce the identical correct URL in both cases above.
- **Single-reading-point transects crashed** (`IndexError`) in
  `flowcalc_trapezoidal()` -- the mid-section length formula assumed at
  least two verticals. A lone reading point now gets the full channel
  width (edge to edge) assigned to it instead of indexing a
  nonexistent neighbor.

Also hardened: missing required columns (`ParentGlobalID`,
`Edge_of_Water___Minimum/Maximum`, `Collection_Date_text`, etc.) now
raise a specific `ValueError` naming exactly what's missing, caught in
both Streamlit pages and shown with `st.error()` instead of a raw
`KeyError` traceback.

Confirmed already working correctly, no changes needed: malformed
date/time text (invalid calendar values), duplicate rows, a USGS
response missing its `datetime` column, and network failures were all
already handled gracefully via `errors="coerce"` and try/except.

## Known open item

The original app's "Download Data from Survey123" section under USGS
Discharge just says `st.write("Sample text")` -- looks like a
placeholder that was never filled in. Left as-is since I don't have the
actual instructions; search for `"Sample text"` in
`flowcalc/views/usgs_page.py` to fill it in.
