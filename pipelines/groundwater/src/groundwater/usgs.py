"""The USGS cross-walk (#155): DWR water-level wells that carry a ``usgsSiteId`` →
the USGS groundwater site and its own water-level record.

Most of DWR's water-level measurements are USGS's (``dataSource = USGS``): DWR
re-serves them, as CDSS re-serves USGS stream gages in ``pipelines/streamflow/``.
The cross-walk says, for every USGS site id that a DWR well carries, whether USGS
knows the site, what USGS says it is (site type, aquifer, depth) and the span of
USGS's own depth-to-water field measurements (parameter ``72019``), so a user can
see where USGS's record runs past DWR's copy.

What is **not** fetched or written: coordinates (every request sets
``skipGeometry=true``), the USGS station name (for wells it is a local well number
that encodes township, range, section and quarters), and anything else that would
restore a precise location that ``clean`` rounds away (``GOVERNANCE.md`` rule 3).
Requests name their columns with ``properties=``.

Pure helpers: ``fetch.fetch_usgs`` does the HTTP (saving each batch under
``data/original/usgs_gw_sites/<vintage>/``) and ``clean`` writes
``data/processed/usgs-crosswalk.csv``. The table is rebuilt on every live run rather
than committed as a seed, because USGS's end dates move every month.
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

import pandas as pd

OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
HOST = "api.waterdata.usgs.gov"
SOURCE = "usgs_gw_sites"
LICENSE = "Public domain (U.S. Geological Survey, Water Data OGC API)"
#: site ids per request; keeps the URL near 4 KB and one response under the
#: 10,000-feature page (a site has at most a few 72019 series).
BATCH = 200
#: USGS parameter code for depth to water below land surface (ft), the DWR
#: ``depthWaterBelowLandSurface`` equivalent.
LEVEL_PARAM = "72019"
#: monitoring-locations properties requested: none locates the well.
LOCATION_PROPERTIES = ["monitoring_location_number", "agency_code", "site_type_code",
                       "aquifer_code", "national_aquifer_code", "aquifer_type_code",
                       "well_constructed_depth", "hole_constructed_depth"]
SERIES_PROPERTIES = ["monitoring_location_id", "parameter_code", "begin", "end"]
#: Never requested or written (tests/test_usgs.py checks both lists).
LOCATING_PROPERTIES = {"monitoring_location_name", "geometry", "latitude", "longitude",
                       "minor_civil_division_code", "hydrologic_unit_code",
                       "horizontal_positional_accuracy_code", "original_horizontal_datum"}

CROSSWALK_COLUMNS = ["usgsSiteId", "dwr_wells", "usgs_found", "usgs_agency_code",
                     "usgs_site_type_code", "usgs_aquifer_code", "usgs_national_aquifer_code",
                     "usgs_aquifer_type_code", "usgs_well_depth_ft", "usgs_hole_depth_ft",
                     "usgs_levels_begin", "usgs_levels_end"]

_SITE_RE = re.compile(r"^\d{8,15}$")


def normalize_site_id(value) -> str | None:
    """A USGS site number as text (8 to 15 digits), or ``None``. DWR stores it as
    text; a float read (``3.7e14``) or stray spaces must not change the key."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    text = text.removesuffix(".0")
    return text if _SITE_RE.match(text) else None


def encodes_location(ids: pd.Series) -> int:
    """How many ids are 15-digit USGS site numbers: those are assigned from the site's
    latitude and longitude (DDMMSS + DDDMMSS + a 2-digit sequence), so they place a
    well to about 30 m. On 2026-12-09, 96.6% of the 20,115 non-network wells carrying
    one were within 250 m of DWR's own coordinate (median 46 m)."""
    return int(ids.map(normalize_site_id).dropna().str.len().eq(15).sum())


def site_ids(wells: pd.DataFrame) -> pd.Series:
    """Number of DWR wells per distinct USGS site id (index: ``usgsSiteId``)."""
    ids = wells["usgsSiteId"].map(normalize_site_id).dropna()
    return ids.value_counts().sort_index().rename("dwr_wells")


def batches(ids: list[str], size: int) -> list[list[str]]:
    return [ids[i:i + size] for i in range(0, len(ids), size)]


def _q(ids: list[str]) -> str:
    return ",".join(f"USGS-{s}" for s in ids)


def locations_url(ids: list[str], *, limit: int = 10000) -> str:
    """``monitoring-locations`` for ``ids``: no geometry, only the listed properties."""
    q = {"f": "json", "skipGeometry": "true", "limit": limit, "id": _q(ids),
         "properties": ",".join(LOCATION_PROPERTIES)}
    return f"{OGC}/monitoring-locations/items?{urlencode(q)}"


def level_series_url(ids: list[str], *, limit: int = 10000) -> str:
    """``field-measurements-metadata``: the span of each site's depth-to-water series."""
    q = {"f": "json", "skipGeometry": "true", "limit": limit, "monitoring_location_id": _q(ids),
         "parameter_code": LEVEL_PARAM, "properties": ",".join(SERIES_PROPERTIES)}
    return f"{OGC}/field-measurements-metadata/items?{urlencode(q)}"


def discover(ids: list[str], *, size: int = BATCH) -> list[tuple[str, str]]:
    """``(file name, URL)`` per request: a locations and a level-series request for
    each batch of ids. Cheap: builds URLs, no I/O."""
    out = []
    for n, chunk in enumerate(batches(sorted(ids), size), 1):
        out.append((f"locations_b{n:03d}.json", locations_url(chunk)))
        out.append((f"levels_b{n:03d}.json", level_series_url(chunk)))
    return out


def parse_files(folder) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every saved batch in ``folder`` → (locations, level series)."""
    import json
    from pathlib import Path

    folder = Path(folder)
    locs = [parse_locations(json.loads(p.read_text())) for p in sorted(folder.glob("locations_b*.json"))]
    ser = [parse_level_series(json.loads(p.read_text())) for p in sorted(folder.glob("levels_b*.json"))]
    locs = pd.concat(locs, ignore_index=True) if locs else parse_locations({})
    ser = pd.concat(ser, ignore_index=True) if ser else parse_level_series({})
    return locs, ser


def _props(payload: dict) -> list[dict]:
    return [f.get("properties", {}) or {} for f in payload.get("features", []) or []]


def parse_locations(payload: dict) -> pd.DataFrame:
    """monitoring-locations → one row per site with the ``usgs_*`` columns."""
    rows = []
    for p in _props(payload):
        no = normalize_site_id(p.get("monitoring_location_number")
                               or str(p.get("id", "")).removeprefix("USGS-"))
        if no is None:
            continue
        rows.append({"usgsSiteId": no, "usgs_agency_code": p.get("agency_code"),
                     "usgs_site_type_code": p.get("site_type_code"),
                     "usgs_aquifer_code": p.get("aquifer_code"),
                     "usgs_national_aquifer_code": p.get("national_aquifer_code"),
                     "usgs_aquifer_type_code": p.get("aquifer_type_code"),
                     "usgs_well_depth_ft": p.get("well_constructed_depth"),
                     "usgs_hole_depth_ft": p.get("hole_constructed_depth")})
    cols = ["usgsSiteId"] + [c for c in CROSSWALK_COLUMNS if c.startswith("usgs_")
                             and c not in ("usgs_found", "usgs_levels_begin", "usgs_levels_end")]
    return pd.DataFrame(rows, columns=cols)


def parse_level_series(payload: dict) -> pd.DataFrame:
    """field-measurements-metadata → the earliest ``begin`` and latest ``end`` (dates)
    of each site's ``72019`` series. A site can have several series (sublocations)."""
    rows = [{"usgsSiteId": normalize_site_id(str(p.get("monitoring_location_id", ""))
                                             .removeprefix("USGS-")),
             "begin": (p.get("begin") or "")[:10] or None, "end": (p.get("end") or "")[:10] or None}
            for p in _props(payload) if str(p.get("parameter_code", LEVEL_PARAM)) == LEVEL_PARAM]
    df = pd.DataFrame(rows, columns=["usgsSiteId", "begin", "end"]).dropna(subset=["usgsSiteId"])
    if df.empty:
        return pd.DataFrame(columns=["usgsSiteId", "usgs_levels_begin", "usgs_levels_end"])
    out = df.groupby("usgsSiteId").agg(usgs_levels_begin=("begin", "min"),
                                       usgs_levels_end=("end", "max"))
    return out.reset_index()


def build_crosswalk(counts: pd.Series, locations: pd.DataFrame,
                    series: pd.DataFrame) -> pd.DataFrame:
    """One row per USGS site id a DWR well carries. ``usgs_found`` is False when USGS
    does not list the id (a typo in DWR's record, or a site USGS retired)."""
    base = counts.rename("dwr_wells").rename_axis("usgsSiteId").reset_index()
    loc = locations.drop_duplicates("usgsSiteId")
    out = base.merge(loc, on="usgsSiteId", how="left").merge(series, on="usgsSiteId", how="left")
    out["usgs_found"] = out["usgsSiteId"].isin(set(loc["usgsSiteId"]))
    for col in ("usgs_well_depth_ft", "usgs_hole_depth_ft"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
    for col in CROSSWALK_COLUMNS:
        if col.startswith("usgs_") and col not in ("usgs_found", "usgs_well_depth_ft",
                                                   "usgs_hole_depth_ft"):
            out[col] = out[col].astype("string")
    out["usgsSiteId"] = out["usgsSiteId"].astype("string")
    out["dwr_wells"] = out["dwr_wells"].astype("int64")
    return out[CROSSWALK_COLUMNS].sort_values("usgsSiteId", kind="stable").reset_index(drop=True)


def compare_spans(wells: pd.DataFrame, crosswalk: pd.DataFrame) -> dict:
    """How DWR's period of record compares with USGS's own record, per DWR well that
    carries a found USGS id. Counts only; for the build report and the decision log."""
    w = wells.assign(usgsSiteId=wells["usgsSiteId"].map(normalize_site_id)).dropna(
        subset=["usgsSiteId"])
    m = w.merge(crosswalk[crosswalk["usgs_found"]], on="usgsSiteId", how="inner")
    has = m["usgs_levels_end"].notna()
    por_start = m["porStart"].astype("string").str[:10]
    por_end = m["porEnd"].astype("string").str[:10]
    return {
        "wells_with_usgs_id": len(w),
        "wells_usgs_found": len(m),
        "wells_usgs_levels": int(has.sum()),
        "usgs_starts_earlier": int((has & (m["usgs_levels_begin"] < por_start)).sum()),
        "usgs_ends_later": int((has & (m["usgs_levels_end"] > por_end)).sum()),
        "dwr_ends_later": int((has & (por_end > m["usgs_levels_end"])).sum()),
    }
