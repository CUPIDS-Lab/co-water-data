"""Saved pages → the four published tables + ``provenance.csv``.

Per table: parse every saved page of the run's ``vintage`` → concatenate → keep one
row per key (the latest ``modified``) → round coordinates → stamp ``source``,
``snapshot_date``, ``run_id`` → validate → write.

Coordinates (``GOVERNANCE.md`` rule 3): a water-level well that DWR publishes in
one of its basin water-level networks (``publicationName`` set) is on a public
agency's monitoring network, identified by its data source, and keeps full
precision (``monitoring_network = True``, blank ``coord_precision_deg``). Every other
well, and every geophysical-log well, is rounded to 0.01°.

The USGS cross-walk (#155, ``usgs-crosswalk.csv``) is built when the run saved USGS
responses: one row per USGS site id carried by a well in ``wells.csv``.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info, reference

from groundwater import config, schema, sources, usgs
from groundwater.parsers import dwr_rest
from groundwater.provenance import ProvenanceRecord, sha256_file, write

KEYS = {"wells": ["wellId"], "levels": ["wellId", "measurementDate"],
        "log_wells": ["wellId"], "picks": ["wellId", "aquifer"]}


def latest_vintage() -> str | None:
    root = config.ORIGINAL / sources.SOURCE_SLUG["wells"]
    dates = sorted(p.name for p in root.glob("????-??-??") if p.is_dir()) if root.exists() else []
    return dates[-1] if dates else None


def _record_error(source: str, path: Path, err: Exception) -> None:
    errs_path = config.AUDIT / "extraction_errors.json"
    errs = json.loads(errs_path.read_text()) if errs_path.exists() else []
    errs.append({"source": source, "artifact": str(path), "error": f"{type(err).__name__}: {err}"})
    errs_path.parent.mkdir(parents=True, exist_ok=True)
    errs_path.write_text(json.dumps(errs, indent=2))


def _ingest(table: str, vintage: str, prov: list[ProvenanceRecord]) -> pd.DataFrame:
    source = sources.SOURCE_SLUG[table]
    folder = config.ORIGINAL / source / vintage
    urls = json.loads((folder / "_urls.json").read_text()) if (folder / "_urls.json").exists() else {}
    frames = []
    for path in sorted(folder.glob("*_p*.json")):
        try:
            frames.append(dwr_rest.parse(path, sources.FIELDS[table]))
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            _record_error(source, path, err)
            quality, notes = "degraded", f"parse failed: {type(err).__name__}"
        mtime = _dt.datetime.fromtimestamp(path.stat().st_mtime, _dt.UTC)
        prov.append(ProvenanceRecord(
            source=source, vintage=vintage, source_url=urls.get(path.name, ""),
            retrieved_at=mtime.isoformat().replace("+00:00", "Z"), sha256=sha256_file(path),
            extraction_quality=quality, extraction_notes=notes,
            parser_module="groundwater.parsers.dwr_rest", source_license=sources.LICENSE))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return dwr_rest.parse_empty(sources.FIELDS[table])
    return pd.concat(frames, ignore_index=True)


def latest_per_key(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """One row per key: the most recently modified (a monthly window and a per-well
    history can both hold the same measurement)."""
    return (df.drop_duplicates()
              .sort_values("modified", na_position="first", kind="stable")
              .drop_duplicates(KEYS[table], keep="last")
              .sort_values(KEYS[table], kind="stable")
              .reset_index(drop=True))


def _stamp(df: pd.DataFrame, table: str, vintage: str, run_id: str) -> pd.DataFrame:
    df = df.copy()
    df.insert(0, "run_id", run_id)
    df.insert(0, "snapshot_date", vintage)
    df.insert(0, "source", sources.SOURCE_SLUG[table])
    return df


def with_reference_names(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``divisionName`` / ``waterDistrictName`` from the shared DWR reference
    lookups (``co_pipeline_core.reference``, #122; district numbers are unique
    statewide). A blank, ``0`` or unknown code gets a blank name."""
    div = reference.load("waterdivision")
    wd = reference.load("waterdistrict")
    out = df.copy()
    division = pd.to_numeric(out["division"], errors="coerce").astype("Int64")
    district = pd.to_numeric(out["waterDistrict"], errors="coerce").astype("Int64")
    out["divisionName"] = division.map(
        dict(zip(div["division"], div["divisionName"], strict=True))).astype("string")
    out["waterDistrictName"] = district.map(
        dict(zip(wd["waterDistrict"], wd["waterDistrictName"], strict=True))).astype("string")
    return out


def build(raw: pd.DataFrame, table: str, vintage: str, run_id: str) -> pd.DataFrame:
    df = latest_per_key(raw, table)
    if table in ("wells", "log_wells"):
        df = with_reference_names(df)
    if table == "wells":
        df["monitoring_network"] = df["publicationName"].notna()
        df = personal_info.generalize_coords(df, exempt=df["monitoring_network"])
    elif table == "log_wells":
        df = personal_info.generalize_coords(df)
    return _stamp(df, table, vintage, run_id)[schema.TABLE_COLUMNS[table]]


def build_usgs_crosswalk(wells: pd.DataFrame, vintage: str,
                         prov: list[ProvenanceRecord]) -> pd.DataFrame | None:
    """``usgs-crosswalk.csv`` from the saved USGS batches, or ``None`` if the run saved
    none (demo without fixtures, or a run before #155)."""
    folder = config.ORIGINAL / usgs.SOURCE / vintage
    if not any(folder.glob("*_b*.json")):
        return None
    urls = json.loads((folder / "_urls.json").read_text()) if (folder / "_urls.json").exists() else {}
    for path in sorted(folder.glob("*_b*.json")):
        mtime = _dt.datetime.fromtimestamp(path.stat().st_mtime, _dt.UTC)
        prov.append(ProvenanceRecord(
            source=usgs.SOURCE, vintage=vintage, source_url=urls.get(path.name, ""),
            retrieved_at=mtime.isoformat().replace("+00:00", "Z"), sha256=sha256_file(path),
            extraction_quality="clean", extraction_notes="",
            parser_module="groundwater.usgs", source_license=usgs.LICENSE))
    locations, series = usgs.parse_files(folder)
    return usgs.build_crosswalk(usgs.site_ids(wells), locations, series)


def merge_levels_base(current: pd.DataFrame, base_csv: Path) -> pd.DataFrame:
    """Merge this run's measurements onto a previous ``water-levels.csv`` (a history
    vintage), one row per key, the most recently ``modified`` winning and this run's
    row winning a tie. Base rows keep the ``snapshot_date`` and ``run_id`` of the run
    that retrieved them. A measurement DWR deleted since the base stays in; re-run
    ``--mode history`` (yearly) to drop those."""
    base = pd.read_csv(base_csv, dtype={c: "string" for c in ("source", "snapshot_date", "run_id",
                                                              "dataSource", "published",
                                                              "publication")})
    typed = dwr_rest.retype(base.reindex(columns=sources.LEVEL_FIELDS))
    base = pd.concat([base[schema.STAMPS].astype(str), typed], axis=1)[schema.LEVEL_COLUMNS]
    both = pd.concat([base, current], ignore_index=True)
    return (both.sort_values("modified", na_position="first", kind="stable")
                .drop_duplicates(KEYS["levels"], keep="last")
                .sort_values(KEYS["levels"], kind="stable")
                .reset_index(drop=True))


def run(vintage: str | None = None, *, run_id: str | None = None, write_files: bool = True,
        fail_on_empty: bool = False, levels_base: Path | None = None) -> dict[str, pd.DataFrame]:
    vintage = vintage or latest_vintage()
    if vintage is None:
        raise RuntimeError("no snapshot under data/original/ — retrieve first")
    run_id = run_id or _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    errs = config.AUDIT / "extraction_errors.json"
    if errs.exists():
        errs.unlink()
    prov: list[ProvenanceRecord] = []
    tables = {t: schema.validate(build(_ingest(t, vintage, prov), t, vintage, run_id), t)
              for t in ("wells", "levels", "log_wells", "picks")}
    if levels_base is not None:
        tables["levels"] = schema.validate(merge_levels_base(tables["levels"], levels_base),
                                           "levels")
    xwalk = build_usgs_crosswalk(tables["wells"], vintage, prov)
    if xwalk is not None:
        tables["usgs_crosswalk"] = schema.validate_crosswalk(xwalk)
    if fail_on_empty and tables["wells"].empty:
        raise RuntimeError("clean.run produced zero wells — likely a layout/endpoint regression.")
    if write_files:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        for t, path in (("wells", config.WELLS_CSV), ("levels", config.LEVELS_CSV),
                        ("log_wells", config.LOG_WELLS_CSV), ("picks", config.PICKS_CSV)):
            tables[t].to_csv(path, index=False)
        if "usgs_crosswalk" in tables:
            tables["usgs_crosswalk"].to_csv(config.USGS_XWALK_CSV, index=False)
        write(prov, config.PROVENANCE_CSV)
    tables["provenance"] = pd.DataFrame([p.__dict__ for p in prov])
    return tables
