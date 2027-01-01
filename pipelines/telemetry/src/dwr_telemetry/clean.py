"""Clean: saved pages -> one validated CSV per table + provenance.

Pages are found through ``data/original/manifest.json`` and parsed offline. A page
that fails to parse is recorded in ``data/audit/extraction_errors.json`` and the rest
continue (durable, not fatal).

- ``stations`` / ``series`` / ``parameters`` from the inventory
  (``telemetrystationdatatypes``): well-type stations lose ``stationName`` and get
  0.01-degree coordinates (issue #93); division and district names are joined from
  ``co_pipeline_core.reference`` (#122); each series carries the ``scope`` of the
  committed seed (a series missing from the seed is ``new``: regenerate the seed);
  ``parameters`` summarizes each code, its units, and whether DWR's own
  ``telemetryparams`` list defines it.
- ``telemetry_daily``: only the in-scope (station, parameter) pairs (a request asks
  for every parameter at every station in its batch).
- archive tables: as published, with ``point`` (the row's order within its table or
  curve, since X/Y pairs have no other key).
"""
from __future__ import annotations

import datetime as _dt
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info, provenance, reference

from dwr_telemetry import config, fetch, parsers, schema, seed


def _record_error(errors: list, endpoint: str, path: str, err: Exception) -> None:
    errors.append({"endpoint": endpoint, "artifact": path,
                   "error": f"{type(err).__name__}: {err}",
                   "at": _dt.datetime.now(_dt.UTC).isoformat()})


def is_well(df: pd.DataFrame) -> pd.Series:
    return personal_info.is_well_type(df["structureType"])


# ── per-table transforms (pure; unit-tested) ─────────────────────────────────
def clean_inventory(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns={"latdecdeg": "latitude", "longdecdeg": "longitude"})
    df["parameter"] = seed.normalize_parameter(df["parameter"])
    for c in ("parameterPorStart", "parameterPorEnd"):
        df[c] = df[c].astype("string").str.slice(0, 10)
    return df


def stations_table(inv: pd.DataFrame) -> pd.DataFrame:
    df = inv.drop_duplicates("abbrev").copy()
    well = is_well(df)
    df["stationName"] = df["stationName"].astype(object).where(~well, pd.NA)
    df = personal_info.generalize_coords(df, exempt=~well)
    for c in ("division", "waterDistrict"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df = df.merge(reference.load("waterdivision"), on="division", how="left")
    return df.merge(reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]],
                    on="waterDistrict", how="left")


def series_table(inv: pd.DataFrame, committed: pd.DataFrame) -> pd.DataFrame:
    df = inv.drop_duplicates(["abbrev", "parameter"])
    scope = committed[["abbrev", "parameter", "scope", "scope_basis"]]
    df = df.merge(scope, on=["abbrev", "parameter"], how="left")
    new = df["scope"].isna()
    df.loc[new, "scope"] = "new"
    df.loc[new, "scope_basis"] = "not in the committed seed: run scripts/build_series_seed.py"
    return df


def parameters_table(series: pd.DataFrame) -> pd.DataFrame:
    known = set(reference.load("telemetryparams")["parameter"])
    g = series.groupby("parameter")
    out = pd.DataFrame({
        "units": g["parameterUnit"].agg(lambda s: " | ".join(sorted(set(s.dropna())))),
        "series": g.size(),
        "series_in_scope": g["scope"].agg(lambda s: int((s == "in").sum())),
        "stations": g["abbrev"].nunique(),
        "station_types": g["stationType"].agg(lambda s: " | ".join(sorted(set(s.dropna())))),
    }).reset_index()
    out["in_reference"] = out["parameter"].isin(known)
    return out


def daily_table(raw: pd.DataFrame, in_scope: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["parameter"] = seed.normalize_parameter(df["parameter"])
    df["measDate"] = df["measDate"].astype("string").str.slice(0, 10)
    keep = set(zip(in_scope["abbrev"], in_scope["parameter"]))
    mask = pd.Series([p in keep for p in zip(df["abbrev"], df["parameter"])], index=df.index,
                     dtype=bool)
    return _one_row_per_day(df[mask])


def _one_row_per_day(df: pd.DataFrame) -> pd.DataFrame:
    """DWR can send a series' day twice (2027-01-01 monthly run). Keep the row it
    modified last, as the other pipelines do, and say how many were dropped."""
    key = ["abbrev", "parameter", "measDate"]
    if not df.duplicated(key).any():
        return df
    when = pd.to_datetime(df["modified"], errors="coerce", utc=True, format="ISO8601") \
        if "modified" in df else pd.Series(pd.NaT, index=df.index)
    order = when.sort_values(kind="stable", na_position="first").index
    out = df.loc[order].drop_duplicates(key, keep="last").sort_index()
    differ = df[df.duplicated(key, keep=False)].drop_duplicates(
        [c for c in df.columns if c != "modified"]).duplicated(key).sum()
    print(f"      telemetry_daily: dropped {len(df) - len(out)} repeated row(s) from DWR "
          f"({differ} differing in value)")
    return out


def xy_table(raw: pd.DataFrame, name_col: str) -> pd.DataFrame:
    df = raw.copy()
    df["point"] = df.groupby(df[name_col].fillna(""), sort=False).cumcount() + 1
    return df


# ── orchestration ────────────────────────────────────────────────────────────
def _parse_endpoint(endpoint: str, pages: list[tuple[str, dict]], errors: list,
                    prov: list) -> pd.DataFrame | None:
    frames = []
    for rel, meta in pages:
        path = config.ORIGINAL / rel
        try:
            frames.append(parsers.parse_page(path, meta["fields"]))
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            _record_error(errors, endpoint, rel, err)
            quality, notes = "degraded", f"parse failed: {type(err).__name__}"
        prov.append(provenance.ProvenanceRecord(
            source=f"{endpoint}/{meta['request']}", vintage=f"page {meta['page']}",
            source_url=meta["url"], retrieved_at=meta["retrieved_at"],
            sha256=provenance.sha256_file(path) if path.exists() else "",
            extraction_quality=quality, extraction_notes=notes,
            parser_module="dwr_telemetry.parsers", source_license=meta.get("license", "")))
    return pd.concat(frames, ignore_index=True) if frames else None


def run(*, write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every saved page; return ``{table: frame}`` for the tables that validated."""
    grouped: dict[str, list] = defaultdict(list)
    for rel, meta in sorted(fetch.read_manifest().items()):
        grouped[meta["endpoint"]].append((rel, meta))
    errors: list[dict] = []
    prov: list[provenance.ProvenanceRecord] = []
    committed = seed.load_series()
    raw = {ep: _parse_endpoint(ep, pages, errors, prov) for ep, pages in grouped.items()
           if ep in schema.ENDPOINT_TABLE}

    candidates: dict[str, callable] = {}
    inv = raw.get("datatypes")
    if inv is not None:
        inv = clean_inventory(inv)
        series = series_table(inv, committed)
        candidates["stations"] = lambda: stations_table(inv)
        candidates["series"] = lambda: series
        candidates["parameters"] = lambda: parameters_table(series)
    if raw.get("daily") is not None:
        candidates["telemetry_daily"] = lambda: daily_table(raw["daily"], seed.in_scope(committed))
    if raw.get("dischargemeasurements") is not None:
        candidates["discharge_measurements"] = lambda: raw["dischargemeasurements"]
    if raw.get("ratingtables") is not None:
        candidates["rating_tables"] = lambda: xy_table(raw["ratingtables"], "ratingTableName")
    if raw.get("shiftcurves") is not None:
        candidates["shift_curves"] = lambda: xy_table(raw["shiftcurves"], "shiftCurveName")

    built: dict[str, pd.DataFrame] = {}
    for table, make in candidates.items():
        try:
            built[table] = schema.validate(table, make())
        except Exception as err:  # noqa: BLE001
            _record_error(errors, table, table, err)

    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        for table, df in built.items():
            df.to_csv(config.PROCESSED / f"{table}.csv", index=False, lineterminator="\n")
        provenance.write(prov, config.PROVENANCE_CSV)
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "extraction_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    return built


def read_table(name: str, directory: Path | None = None) -> pd.DataFrame:
    """Read a written table back with the schema's types."""
    path = Path(directory or config.PROCESSED) / f"{name}.csv"
    df = pd.read_csv(path, dtype=str, keep_default_na=False).replace("", pd.NA)
    return schema.coerce(name, df)
