"""Saved responses → the two published tables + ``provenance.csv``.

Steps, per table: parse every saved page of the snapshot → concatenate → drop rows
that became exact duplicates once the personal columns were gone (``wellpermit``
repeats a permit once per contact) → round coordinates to 0.01 degree with
``co_pipeline_core.personal_info.generalize_coords`` → stamp ``source``,
``snapshot_date``, ``run_id`` → validate → write.

The published tables are an entity snapshot, not a time series, so this does not
use ``co_pipeline_core.clean`` (which is built for tidy-long observations).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info, reference

from well_permits import config, schema, sources
from well_permits.parsers import dwr_action, dwr_rest, socrata
from well_permits.provenance import ProvenanceRecord, sha256_file, write

_PAGE = re.compile(r"receipt-(.)_p(\d+)\.json$")


def latest_vintage(source: str = "dwr_wellpermit") -> str | None:
    """The newest snapshot date present under ``data/original/<source>/``."""
    root = config.ORIGINAL / source
    dates = sorted(p.name for p in root.glob("????-??-??") if p.is_dir()) if root.exists() else []
    return dates[-1] if dates else None


def _files(source: str, vintage: str) -> list[Path]:
    return sorted((config.ORIGINAL / source / vintage).glob("*.json"))


def _url_for(source: str, path: Path) -> str:
    if source == "dwr_permitaction":
        window, page = sources.parse_action_path(path)
        return sources.action_url(window, page_index=page)
    m = _PAGE.search(path.name)
    if m:
        return sources.rest_url(source, prefix=m.group(1), page_index=int(m.group(2)))
    page = int(re.search(r"p(\d+)\.json$", path.name).group(1))
    limit = config.load_sources_config()[source]["page_size"]
    return sources.socrata_url(source, offset=(page - 1) * limit)


def _provenance(source: str, path: Path, vintage: str, quality: str, notes: str,
                parser: str) -> ProvenanceRecord:
    mtime = _dt.datetime.fromtimestamp(path.stat().st_mtime, _dt.UTC)
    return ProvenanceRecord(
        source=source, vintage=vintage, source_url=_url_for(source, path),
        retrieved_at=mtime.isoformat().replace("+00:00", "Z"), sha256=sha256_file(path),
        extraction_quality=quality, extraction_notes=notes, parser_module=parser,
        source_license=sources.LICENSES[source])


def _record_error(source: str, path: Path, err: Exception) -> None:
    errs_path = config.AUDIT / "extraction_errors.json"
    errs = json.loads(errs_path.read_text()) if errs_path.exists() else []
    errs.append({"source": source, "artifact": str(path), "error": f"{type(err).__name__}: {err}"})
    errs_path.parent.mkdir(parents=True, exist_ok=True)
    errs_path.write_text(json.dumps(errs, indent=2))


def _ingest(source: str, vintage: str, parse, columns: list[str], parser: str,
            prov: list[ProvenanceRecord]) -> pd.DataFrame:
    frames = []
    for path in _files(source, vintage):
        try:
            frames.append(parse(path, columns))
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            _record_error(source, path, err)
            quality, notes = "degraded", f"parse failed: {type(err).__name__}"
        prov.append(_provenance(source, path, vintage, quality, notes, parser))
    frames = [f for f in frames if not f.empty]
    return (pd.concat(frames, ignore_index=True) if frames
            else pd.DataFrame(columns=columns))


def _stamp(df: pd.DataFrame, source: str, vintage: str, run_id: str) -> pd.DataFrame:
    df = df.copy()
    df.insert(0, "run_id", run_id)
    df.insert(0, "snapshot_date", vintage)
    df.insert(0, "source", source)
    return df


def with_reference_names(df: pd.DataFrame, which: str) -> pd.DataFrame:
    """Add the DWR division / district names (``co_pipeline_core.reference``, #122)
    after the table's own code columns. District numbers are unique statewide; a
    blank, ``0`` or unknown code gets a blank name."""
    div_col, wd_col, (div_name, wd_name) = schema.NAME_COLUMNS[which]
    div = reference.load("waterdivision")
    wd = reference.load("waterdistrict")
    out = df.copy()
    division = pd.to_numeric(out[div_col], errors="coerce").astype("Int64")
    district = pd.to_numeric(out[wd_col], errors="coerce").astype("Int64")
    out[div_name] = division.map(
        dict(zip(div["division"], div["divisionName"], strict=True))).astype("string")
    out[wd_name] = district.map(
        dict(zip(wd["waterDistrict"], wd["waterDistrictName"], strict=True))).astype("string")
    return out


def build_permits(raw: pd.DataFrame, vintage: str, run_id: str) -> pd.DataFrame:
    df = raw.drop_duplicates().reset_index(drop=True)
    df = personal_info.generalize_coords(df)
    # Rounding can make two location rows of one permit identical; collapse those too.
    df = df.drop_duplicates().reset_index(drop=True)
    df = _stamp(df, "dwr_wellpermit", vintage, run_id)
    df["receipt"] = df["receipt"].astype(str)
    df = with_reference_names(df, "permits")
    return df[schema.PERMIT_COLUMNS]


def build_actions(raw: pd.DataFrame, vintage: str, run_id: str) -> pd.DataFrame:
    """DWR repeats an action once per contact; without the contact columns those rows
    are identical and collapse. Sorted by receipt, date and action name."""
    df = raw.drop_duplicates().sort_values(["receipt", "actionDate", "actionName"],
                                           na_position="last", kind="stable")
    df = _stamp(df.reset_index(drop=True), "dwr_permitaction", vintage, run_id)
    df["receipt"] = df["receipt"].astype(str)
    df["division"] = pd.to_numeric(df["division"]).astype("Int64")
    for col in ("permit", "actionName", "actionDate"):
        df[col] = df[col].astype(object).where(df[col].notna(), None)
    return df[schema.ACTION_COLUMNS]


def run(vintage: str | None = None, *, run_id: str | None = None,
        write_files: bool = True, fail_on_empty: bool = False) -> dict[str, pd.DataFrame]:
    """Build the three tables from the saved snapshot ``vintage`` (default: newest).
    The action history is empty when the snapshot didn't fetch it."""
    vintage = vintage or latest_vintage()
    if vintage is None:
        raise RuntimeError("no snapshot under data/original/dwr_wellpermit/ — retrieve first")
    run_id = run_id or _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    errs = config.AUDIT / "extraction_errors.json"
    if errs.exists():
        errs.unlink()
    prov: list[ProvenanceRecord] = []
    permits_raw = _ingest("dwr_wellpermit", vintage, dwr_rest.parse, sources.WELLPERMIT_FIELDS,
                          "well_permits.parsers.dwr_rest", prov)
    finals_raw = _ingest("gwc_final_permits", vintage, socrata.parse,
                         sources.FINAL_PERMIT_SELECT, "well_permits.parsers.socrata", prov)
    actions_raw = _ingest("dwr_permitaction", vintage, dwr_action.parse, sources.ACTION_FIELDS,
                          "well_permits.parsers.dwr_action", prov)

    permits = schema.validate(build_permits(permits_raw, vintage, run_id), "permits")
    finals = schema.validate(
        with_reference_names(
            _stamp(finals_raw.drop_duplicates().reset_index(drop=True), "gwc_final_permits",
                   vintage, run_id), "final_permits")[schema.FINAL_PERMIT_COLUMNS],
        "final_permits")
    actions = schema.validate(
        build_actions(actions_raw.reindex(columns=schema.ACTION_COLUMNS[3:]), vintage, run_id),
        "actions")

    if fail_on_empty and permits.empty:
        raise RuntimeError("clean.run produced zero permits — likely a layout/endpoint regression.")
    if write_files:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        permits.to_csv(config.PERMITS_CSV, index=False)
        finals.to_csv(config.FINAL_PERMITS_CSV, index=False)
        actions.to_csv(config.ACTIONS_CSV, index=False)
        write(prov, config.PROVENANCE_CSV)
    return {"permits": permits, "final_permits": finals, "actions": actions,
            "provenance": pd.DataFrame([p.__dict__ for p in prov]),
            "raw_permit_rows": pd.DataFrame({"n": [len(permits_raw)]})}
