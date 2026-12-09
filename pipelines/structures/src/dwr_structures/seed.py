"""The committed conveyance seed: ``data/lookups/conveyances.csv``.

The conveyance structures #76 deferred out of streamflow (ditches, canals, feeders,
pipelines, transmountain tunnels) are identified by **DWR's own classification**, not
by name: every active telemetry station whose ``stationType`` is
``Diversion Structure`` (677 stations on 2026-12-09, 642 distinct WDIDs). A name test
would misfile river gages such as "... BELOW GRAND VALLEY DIV NR PALISADE" (#76).

The seed changes only by regenerating it with ``scripts/build_conveyance_seed.py``
(one anonymous REST call), which also rewrites ``data/lookups/manifest.csv`` with the
source URL, retrieval time and checksums. Log each regeneration in
``docs/reference/decision-log.md``.

Personal information (#93): ``stationName`` is blanked where the station's
``structureType`` is a well (or blank), as for ``structureName`` in structures.csv.
"""
from __future__ import annotations

import pandas as pd
from co_pipeline_core import personal_info
from co_pipeline_core.provenance import sha256_file

from dwr_structures import config

CONVEYANCE_STATION_TYPE = "Diversion Structure"

SEED_COLUMNS = ["wdid", "abbrev", "stationName", "structureType", "dataSourceAbbrev",
                "division", "waterDistrict", "county", "waterSource", "usgsStationId",
                "stationPorStart"]
MANIFEST_COLUMNS = ["table", "source_url", "retrieved_at", "rows", "raw_sha256", "csv_sha256"]


def build_from_stations(stations: pd.DataFrame) -> pd.DataFrame:
    """Telemetry station list -> one row per (WDID, station) for diversion structures.

    A station that records several WDIDs (``"0304603, 4704603"``) gets one row per WDID.
    """
    df = stations[stations["stationType"] == CONVEYANCE_STATION_TYPE].copy()
    df = df[df["wdid"].notna() & (df["wdid"].astype(str).str.strip() != "")]
    df["wdid"] = df["wdid"].astype(str).str.split(",")
    df = df.explode("wdid")
    df["wdid"] = df["wdid"].str.strip()
    df = df[df["wdid"].str.fullmatch(r"\d{7}")]
    well = personal_info.is_well_type(df["structureType"])
    df["stationName"] = df["stationName"].astype(object).where(~well, pd.NA)
    df["stationPorStart"] = df["stationPorStart"].astype("string").str.slice(0, 10)
    df = df.drop_duplicates(["wdid", "abbrev"])
    out = df[SEED_COLUMNS].sort_values(["wdid", "abbrev"]).reset_index(drop=True)
    for c in ("division", "waterDistrict"):
        out[c] = pd.to_numeric(out[c], errors="coerce").astype("Int64")
    return out


def load_conveyances() -> pd.DataFrame:
    """The committed seed (WDIDs and station abbreviations as text)."""
    return pd.read_csv(config.CONVEYANCES_CSV, dtype=str, keep_default_na=False).replace("", pd.NA)


def write_seed(seed: pd.DataFrame, *, raw_path, source_url: str, retrieved_at: str) -> None:
    """Write ``conveyances.csv`` and its provenance row in ``manifest.csv``."""
    config.LOOKUPS.mkdir(parents=True, exist_ok=True)
    seed.to_csv(config.CONVEYANCES_CSV, index=False, lineterminator="\n")
    pd.DataFrame([{"table": "conveyances", "source_url": source_url,
                   "retrieved_at": retrieved_at, "rows": len(seed),
                   "raw_sha256": sha256_file(raw_path),
                   "csv_sha256": sha256_file(config.CONVEYANCES_CSV)}],
                 columns=MANIFEST_COLUMNS).to_csv(config.LOOKUPS / "manifest.csv", index=False,
                                                  lineterminator="\n")
