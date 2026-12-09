"""NOAA GHCN-Daily as a cross-check for CDSS climate data (issue #81).

Many CDSS climate rows are re-served from NOAA's Global Historical Climatology
Network - Daily (GHCN-Daily): NOAA COOP and ASOS stations, CoCoRaHS observers, and
SNOTEL precipitation and temperature. Comparing a CDSS series with the same
station's GHCN-Daily series day by day tests that CDSS carried the values (and
flags) over intact. It is a fidelity check against the upstream archive, not an
independent second measurement: where the two agree, they are the same report.

Data come from the NCEI Access Data Service (``daily-summaries``; public, no key),
in standard units (inches, degF). Only URL building and parsing live here; the
caller does the HTTP GET (no network on import). Station id mapping:

- NOAA and CoCoRaHS stations: the CDSS ``siteId`` *is* the GHCN-Daily id
  (``USC00…``, ``USW00…``, ``US1CO…``).
- NRCS SNOTEL stations: ``USS00`` + the legacy SNOTEL code (``05M07S`` →
  ``USS0005M07S``). Snow courses and the CoAgMet / NCWCD networks are not in
  GHCN-Daily.
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

import pandas as pd

BASE_URL = "https://www.ncei.noaa.gov/access/services/data/v1"

# GHCN-Daily element -> this pipeline's variable (units=standard: in, degF)
ELEMENT_MAP = {
    "PRCP": "precip_in",
    "SNOW": "snowfall_in",
    "SNWD": "snow_depth_in",
    "WESD": "swe_in",
    "TMAX": "temp_max_f",
    "TMIN": "temp_min_f",
}
_GHCN_US = re.compile(r"^US[A-Z0-9]{9}$")
_SNOTEL_CODE = re.compile(r"^\d{2}[A-Z]\d{2}S$")

COLUMNS = ["site_id", "datetime", "variable", "ghcn_value", "ghcn_flag"]


def ghcn_id(network: str | None, site_id_network: str | None) -> str | None:
    """The GHCN-Daily station id for a CDSS station, or ``None`` if it has none."""
    sid = (site_id_network or "").strip()
    if network in ("NOAA", "CoCoRaHS") and _GHCN_US.match(sid):
        return sid
    if network == "NRCS":
        if _SNOTEL_CODE.match(sid):
            return f"USS00{sid}"
        if sid.startswith("USS00") and _GHCN_US.match(sid):
            return sid
    return None


def daily_url(station: str, start: str, end: str,
              elements: tuple[str, ...] = tuple(ELEMENT_MAP)) -> str:
    """NCEI Access Data Service URL for one station's daily summaries, with flags
    (``includeAttributes``) and standard units. ``start``/``end`` are ISO dates."""
    q = {"dataset": "daily-summaries", "stations": station, "startDate": start,
         "endDate": end, "dataTypes": ",".join(elements), "format": "json",
         "includeAttributes": "true", "units": "standard"}
    return f"{BASE_URL}?{urlencode(q)}"


def _tagged(attrs: str | None) -> str | None:
    """GHCN ``"m,q,s,t"`` attributes -> the pipeline's ``"A:m B:q C:s D:t"`` form."""
    parts = (attrs or "").split(",")
    toks = [f"{pos}:{v.strip()}" for pos, v in zip("ABCD", parts) if v.strip()]
    return " ".join(toks) or None


def parse(payload: list[dict], site_id: str) -> pd.DataFrame:
    """Parse an Access Data Service JSON response into long rows keyed like the
    processed CSV (``site_id`` = the CDSS ``stationNum``, ``datetime`` = date)."""
    rows = []
    for rec in payload or []:
        date = rec.get("DATE")
        for el, var in ELEMENT_MAP.items():
            raw = rec.get(el)
            if raw in (None, ""):
                continue
            try:
                val = float(raw)
            except ValueError:
                continue
            rows.append({"site_id": str(site_id), "datetime": date, "variable": var,
                         "ghcn_value": val, "ghcn_flag": _tagged(rec.get(f"{el}_ATTRIBUTES"))})
    return pd.DataFrame(rows, columns=COLUMNS)
