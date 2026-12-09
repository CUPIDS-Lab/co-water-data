"""The committed series seed: ``data/lookups/series.csv``.

One row per active telemetry station x parameter (``telemetrystationdatatypes``),
each with a ``scope`` and the reason for it, so that **no series has two copies in
the Hub** (#100: "avoid two copies of a series"):

- ``out:rise`` — the station's data source is USBR (``BOR`` / ``NWBOR``):
  Reclamation RISE is the source of record (reservoir-storage pulls it there).
- ``out:reservoir-storage`` — ``STORAGE`` / ``ELEV`` at a station in
  ``pipelines/reservoir-storage/data/lookups/reservoirs.csv``.
- ``out:streamflow`` — ``DISCHRG`` at a DWR station that streamflow has in scope
  (``pipelines/streamflow/data/lookups/sites.csv``, ``scope`` = ``in``; streamflow
  publishes DWR's ``surfacewatertsday`` record of the same gage).
- ``out:blank-parameter`` — a series DWR lists with no parameter code.
- ``in`` — everything else: gage height, precipitation, air and water temperature,
  water level, water quality, the other discharge channels, and discharge at diversion
  structures and at gages streamflow does not carry.

The seed changes only by regenerating it with ``scripts/build_series_seed.py`` (one
anonymous REST call plus the two sibling seeds), which also rewrites
``data/lookups/manifest.csv``. Log each regeneration in ``docs/reference/decision-log.md``.
"""
from __future__ import annotations

import pandas as pd
from co_pipeline_core.provenance import sha256_file

from dwr_telemetry import config

SEED_COLUMNS = ["abbrev", "parameter", "parameterUnit", "stationType", "structureType",
                "dataSourceAbbrev", "division", "waterDistrict", "wdid", "parameterPorStart",
                "scope", "scope_basis"]
#: Stands in for a blank parameter code, so the (abbrev, parameter) key is never null.
NO_PARAMETER = "(none)"

MANIFEST_COLUMNS = ["table", "source_url", "retrieved_at", "rows", "raw_sha256", "csv_sha256",
                    "reservoir_storage_sha256", "streamflow_sha256"]


def normalize_parameter(values: pd.Series) -> pd.Series:
    """Strip DWR's stray whitespace (``"STORAGE "``) and name the blank code."""
    s = values.astype("string").str.strip()
    return s.mask(s.isna() | (s == ""), NO_PARAMETER)


def sibling_paths(cfg: dict | None = None) -> dict[str, object]:
    cfg = cfg or config.load_sources_config()
    return {k: config.PIPELINES_DIR / v for k, v in cfg["siblings"].items()}


def sibling_series(cfg: dict | None = None) -> dict[str, set[tuple[str, str]]]:
    """The (abbrev, parameter) pairs the sibling pipelines already publish."""
    paths = sibling_paths(cfg)
    res = pd.read_csv(paths["reservoir_storage"], dtype=str)
    res_ids = set(res.loc[res["source"] == "dwr_cdss", "reservoir_id"].dropna())
    sf = pd.read_csv(paths["streamflow"], dtype=str)
    sf_ids = set(sf.loc[(sf["source"] == "dwr_cdss") & (sf["scope"] == "in"), "site_id"].dropna())
    return {"reservoir-storage": {(a, p) for a in res_ids for p in ("STORAGE", "ELEV")},
            "streamflow": {(a, "DISCHRG") for a in sf_ids}}


def assign_scope(inventory: pd.DataFrame, cfg: dict | None = None) -> pd.DataFrame:
    """Add ``scope`` and ``scope_basis`` to an inventory frame (``abbrev``, ``parameter``,
    ``dataSourceAbbrev``)."""
    cfg = cfg or config.load_sources_config()
    sib = sibling_series(cfg)
    df = inventory.copy()
    df["parameter"] = normalize_parameter(df["parameter"])
    pairs = list(zip(df["abbrev"], df["parameter"]))
    rules = [
        (df["parameter"] == NO_PARAMETER, "out:blank-parameter",
         "DWR lists the series with no parameter code"),
        (df["dataSourceAbbrev"].isin(cfg["rise_sources"]), "out:rise",
         "USBR station: Reclamation RISE is the source of record"),
        (pd.Series([p in sib["reservoir-storage"] for p in pairs], index=df.index),
         "out:reservoir-storage", "STORAGE/ELEV published by pipelines/reservoir-storage"),
        (pd.Series([p in sib["streamflow"] for p in pairs], index=df.index),
         "out:streamflow", "DISCHRG published by pipelines/streamflow (surfacewatertsday)"),
    ]
    df["scope"], df["scope_basis"] = "in", "not published by another pipeline"
    assigned = pd.Series(False, index=df.index)
    for mask, scope, basis in rules:
        hit = mask.fillna(False).astype(bool) & ~assigned
        df.loc[hit, "scope"], df.loc[hit, "scope_basis"] = scope, basis
        assigned |= hit
    return df


def build_from_inventory(inventory: pd.DataFrame, cfg: dict | None = None) -> pd.DataFrame:
    df = assign_scope(inventory, cfg)
    df["parameterPorStart"] = df["parameterPorStart"].astype("string").str.slice(0, 10)
    df = df.drop_duplicates(["abbrev", "parameter"])
    out = df[SEED_COLUMNS].sort_values(["abbrev", "parameter"]).reset_index(drop=True)
    for c in ("division", "waterDistrict"):
        out[c] = pd.to_numeric(out[c], errors="coerce").astype("Int64")
    return out


def load_series() -> pd.DataFrame:
    """The committed seed (codes as text)."""
    return pd.read_csv(config.SERIES_CSV, dtype=str, keep_default_na=False)


def in_scope(series: pd.DataFrame | None = None) -> pd.DataFrame:
    s = load_series() if series is None else series
    return s[s["scope"] == "in"]


def write_seed(seed: pd.DataFrame, *, raw_path, source_url: str, retrieved_at: str,
               cfg: dict | None = None) -> None:
    config.LOOKUPS.mkdir(parents=True, exist_ok=True)
    seed.to_csv(config.SERIES_CSV, index=False, lineterminator="\n")
    sib = sibling_paths(cfg)
    pd.DataFrame([{"table": "series", "source_url": source_url, "retrieved_at": retrieved_at,
                   "rows": len(seed), "raw_sha256": sha256_file(raw_path),
                   "csv_sha256": sha256_file(config.SERIES_CSV),
                   "reservoir_storage_sha256": sha256_file(sib["reservoir_storage"]),
                   "streamflow_sha256": sha256_file(sib["streamflow"])}],
                 columns=MANIFEST_COLUMNS).to_csv(config.LOOKUPS / "manifest.csv", index=False,
                                                  lineterminator="\n")
