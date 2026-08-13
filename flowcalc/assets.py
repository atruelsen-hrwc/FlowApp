"""
flowcalc.assets
=================

Loads static files bundled with the project, replacing the original
`load_static_file()` in sl_FlowCalc_All.py, which read from a hardcoded
path on one machine (`~/Desktop/Python/HRWC/FlowProcessing/...`) --
that only worked for the original author, on the original computer.

The template now lives in the project itself at
`flowcalc/assets/USGSFlowCalcTemplate.xlsx`, loaded by a path relative
to this file, so it works for anyone who clones/deploys the project.
"""

from __future__ import annotations

from pathlib import Path

ASSETS_DIR = Path(__file__).parent / "assets"
USGS_TEMPLATE_PATH = ASSETS_DIR / "USGSFlowCalcTemplate.xlsx"


def load_usgs_template() -> bytes:
    """
    Return the raw bytes of the USGS flow-calc input template
    (USGSFlowCalcTemplate.xlsx), for use with st.download_button().

    Raises
    ------
    FileNotFoundError
        With a clear message if the template hasn't been placed in
        flowcalc/assets/ yet.
    """
    if not USGS_TEMPLATE_PATH.exists():
        raise FileNotFoundError(
            f"Expected the USGS input template at {USGS_TEMPLATE_PATH}, but it's "
            "missing. Place USGSFlowCalcTemplate.xlsx in flowcalc/assets/."
        )
    return USGS_TEMPLATE_PATH.read_bytes()
