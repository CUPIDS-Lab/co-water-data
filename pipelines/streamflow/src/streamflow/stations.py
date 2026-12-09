"""Gage enumeration: build each source's station-catalog URL + parse it into the
seed (``data/lookups/sites.csv``).

The curated seed ships hand-picked major-river gages (broadening it is #76). These
helpers are how you *refresh* or *scale* it — e.g. swap the curated set for "all active CO discharge
gages." They build URLs and parse responses; the actual HTTP GET is the caller's
(keeps "no network on import" — see AGENTS.md). ``resolve_dwr_abbrev`` is also how
the seed's DWR rows are generated from a list of USGS site numbers (DWR re-serves
many USGS gages and exposes the cross-link via ``usgsSiteId``).
"""
from __future__ import annotations

import io

import pandas as pd

from streamflow import config

USGS_STATE_FIPS_CO = "08"


def _ogc_base() -> str:
    return config.load_sources_config()["usgs_nwis"]["base_url"].rstrip("/")


def usgs_locations_url(site_nos: list[str] | None = None, *, state_code: str = USGS_STATE_FIPS_CO,
                       site_type_code: str = "ST", limit: int = 10000) -> str:
    """USGS Water Data OGC API ``monitoring-locations``: name, coordinates (GeoJSON
    geometry), altitude, county and site type.

    With ``site_nos``, those gages (comma-joined ids, one request); without, every
    location of ``site_type_code`` (``ST`` = stream) in the state. Replaces the
    WaterServices site service, decommissioned 2027-02-22 (#74)."""
    from urllib.parse import urlencode
    q = {"f": "json", "limit": limit}
    if site_nos:
        q["id"] = ",".join(f"USGS-{s}" for s in site_nos)
    else:
        q.update({"state_code": state_code, "site_type_code": site_type_code})
    return f"{_ogc_base()}/collections/monitoring-locations/items?{urlencode(q)}"


def usgs_daily_series_url(site_nos: list[str], *, param_cd: str = "00060",
                          statistic_id: str = "00003", limit: int = 10000) -> str:
    """USGS Water Data OGC API ``time-series-metadata`` for the daily-mean series of
    ``param_cd`` at ``site_nos``: its ``begin``/``end`` is the period of record."""
    from urllib.parse import urlencode
    q = {"f": "json", "skipGeometry": "true", "limit": limit,
         "monitoring_location_id": ",".join(f"USGS-{s}" for s in site_nos),
         "parameter_code": param_cd, "statistic_id": statistic_id,
         "computation_period_identifier": "Daily"}
    return f"{_ogc_base()}/collections/time-series-metadata/items?{urlencode(q)}"


def parse_usgs_locations(payload: dict) -> pd.DataFrame:
    """Parse a ``monitoring-locations`` FeatureCollection into station-metadata rows.

    ``altitude`` is in the location's ``vertical_datum`` (also returned by the API).
    For the 33 seed gages it equals the legacy site service's ``alt_va`` (checked
    2026-12-09)."""
    recs = []
    for f in payload.get("features", []) or []:
        p = f.get("properties", {}) or {}
        no = p.get("monitoring_location_number") or str(f.get("id", "")).removeprefix("USGS-")
        coords = (f.get("geometry") or {}).get("coordinates") or [None, None]
        county = (p.get("county_name") or "").removesuffix(" County").strip() or None
        recs.append({
            "source": "usgs_nwis", "site_id": no,
            "site_name": " ".join((p.get("monitoring_location_name") or "").split()),
            "usgs_site_no": no, "latitude": coords[1], "longitude": coords[0],
            "elevation_ft": p.get("altitude"), "county": county,
            "site_type_code": p.get("site_type_code"),
        })
    return pd.DataFrame(recs)


def parse_usgs_daily_series(payload: dict) -> pd.DataFrame:
    """Period of record per gage from ``time-series-metadata`` (earliest ``begin``,
    latest ``end`` across a gage's daily series), as ``YYYY-MM-DD``."""
    recs = [{"usgs_site_no": str(p.get("monitoring_location_id", "")).removeprefix("USGS-"),
             "start_date": (p.get("begin") or "")[:10] or None,
             "end_date": (p.get("end") or "")[:10] or None}
            for p in ((f.get("properties") or {}) for f in payload.get("features", []) or [])]
    df = pd.DataFrame(recs, columns=["usgs_site_no", "start_date", "end_date"])
    return df.groupby("usgs_site_no", as_index=False).agg(start_date=("start_date", "min"),
                                                          end_date=("end_date", "max"))


def parse_usgs_sites(rdb_text: str) -> pd.DataFrame:
    """Parse a legacy NWIS site-service RDB (tab-separated, ``#`` comments, a type
    row under the header) into the station-metadata columns. Kept to read RDB files
    saved before WaterServices was decommissioned (2027-02-22); new enumeration
    uses :func:`usgs_locations_url` + :func:`parse_usgs_locations`. Coordinates and
    elevation are populated when the RDB was requested with ``siteOutput=expanded``
    (``dec_lat_va``, ``dec_long_va``, ``alt_va``)."""
    lines = [ln for ln in rdb_text.splitlines() if ln and not ln.startswith("#")]
    if len(lines) < 2:
        return pd.DataFrame(columns=["source", "site_id", "site_name", "usgs_site_no"])
    body = "\n".join([lines[0]] + lines[2:])  # drop the RDB type-definition row
    raw = pd.read_csv(io.StringIO(body), sep="\t", dtype=str)

    def col(name):  # tolerate the basic RDB (no expanded columns)
        return raw[name] if name in raw.columns else ""

    out = pd.DataFrame({
        "source": "usgs_nwis",
        "site_id": raw["site_no"],
        "site_name": raw["station_nm"],
        "usgs_site_no": raw["site_no"],
        "latitude": col("dec_lat_va"),
        "longitude": col("dec_long_va"),
        "elevation_ft": col("alt_va"),
    })
    return out


def dwr_stations_url(water_district: str | None = None, county: str | None = None) -> str:
    """CDSS surface-water station catalog URL (optionally scoped)."""
    cfg = config.load_sources_config()["dwr_cdss"]
    base = cfg["base_url"].rstrip("/")
    from urllib.parse import urlencode
    q = {"format": "json", "pageSize": 50000}
    if water_district:
        q["waterDistrict"] = water_district
    if county:
        q["county"] = county
    return f"{base}/surfacewater/surfacewaterstations/?{urlencode(q)}"


def resolve_dwr_abbrev_url(usgs_site_no: str) -> str:
    """URL that resolves a USGS site number to its CDSS surface-water station
    (abbrev) — the cross-link that lets one curated USGS list seed both sources."""
    cfg = config.load_sources_config()["dwr_cdss"]
    base = cfg["base_url"].rstrip("/")
    from urllib.parse import urlencode
    return (f"{base}/surfacewater/surfacewaterstations/?"
            f"{urlencode({'format': 'json', 'usgsSiteId': usgs_site_no})}")


# Station-metadata schema for the committed seed (data/lookups/sites.csv). The
# canonical generator is scripts/build_sites_seed.py; these helpers are the
# "scale to all gages" path and stay on the same columns so they don't drift.
SEED_COLUMNS = ["source", "site_id", "site_name", "basin", "usgs_site_no",
                "latitude", "longitude", "elevation_ft", "county", "start_date",
                "end_date", "notes"]


def parse_dwr_stations(payload: dict) -> pd.DataFrame:
    """Parse a CDSS surfacewaterstations response into station-metadata rows
    (site_id = abbrev), capturing the record's coordinates, county and period of
    record. The DWR record has no elevation — the builder borrows it from the USGS
    gage the station re-serves."""
    rows = payload.get("ResultList", []) or []
    recs = [{
        "source": "dwr_cdss",
        "site_id": r.get("abbrev"),
        "site_name": r.get("stationName"),
        "usgs_site_no": r.get("usgsSiteId") or None,
        "latitude": r.get("latitude"),
        "longitude": r.get("longitude"),
        "county": (r.get("county") or "").strip().title() or None,
        "start_date": (r.get("startDate") or "")[:10] or None,
        "end_date": (r.get("endDate") or "")[:10] or None,
    } for r in rows if r.get("abbrev")]
    return pd.DataFrame(recs)


def merge_into_seed(frames: list[pd.DataFrame], basin_lookup: dict | None = None) -> pd.DataFrame:
    """Concatenate per-source station frames into the ``sites.csv`` shape, de-duped
    on ``(source, site_id)``. ``basin_lookup`` optionally maps site_id → basin.
    Missing metadata columns are filled blank so partial parsers still merge."""
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=SEED_COLUMNS)
    if basin_lookup:
        df["basin"] = df["site_id"].map(basin_lookup).fillna(df.get("basin", ""))
    df = df.drop_duplicates(["source", "site_id"]).reset_index(drop=True)
    return df.reindex(columns=SEED_COLUMNS)  # add any missing cols as NaN, fix order
