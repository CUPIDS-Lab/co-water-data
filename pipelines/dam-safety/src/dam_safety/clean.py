"""Clean: saved responses -> three validated CSVs + provenance.

- ``dams.csv`` — jurisdictional and non-jurisdictional dams stacked, with a
  ``jurisdiction`` column; the non-jurisdictional rows leave the jurisdictional-only
  columns (hazard class, EAP, restrictions, NID id ...) blank. ``nidFederalId`` is the
  USACE National Inventory of Dams id (``CO`` + DWR's five-digit ``nidId``).
- ``livestock_erosion_dams.csv`` — livestock water tanks and erosion-control dams.
- ``design_review.csv`` — today's Active Design Review window, renamed into the REST
  vocabulary and stamped with ``snapshot_date`` and the dataset's ``rowsUpdatedAt``.

Every row carries ``run_id``; the dam tables get ``divisionName`` and
``waterDistrictName`` from the shared DWR reference lookups (#94, #122). A table that
fails to parse is logged to ``data/audit/extraction_errors.json``; the rest continue.
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import provenance, reference
from co_pipeline_core.provenance import sha256_file

from dam_safety import config, fetch, parsers, schema, sources

JURISDICTION = {"jurisdictional": "jurisdictional", "non_jurisdictional": "non-jurisdictional"}


def _reference_names(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``divisionName`` / ``waterDistrictName`` (joined on the row's own codes)."""
    div = reference.load("waterdivision")[["division", "divisionName"]]
    wd = reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]]
    out = df.merge(div, on="division", how="left").merge(wd, on="waterDistrict", how="left")
    out.index = df.index
    return out


def build_dams(frames: dict[str, pd.DataFrame], run_id: str) -> pd.DataFrame:
    parts = []
    for name, label in JURISDICTION.items():
        if name in frames:
            parts.append(frames[name].assign(jurisdiction=label))
    df = schema.coerce(pd.concat(parts, ignore_index=True))
    nid = df["nidId"].astype("string").str.strip()
    df["nidFederalId"] = ("CO" + nid).where(nid.str.fullmatch(r"\d{5}").fillna(False))
    df = _reference_names(df).assign(run_id=run_id)
    df = df.reindex(columns=schema.dams_columns())
    return df.sort_values("damId", kind="stable").reset_index(drop=True)


def build_livestock(raw: pd.DataFrame, run_id: str) -> pd.DataFrame:
    df = _reference_names(schema.coerce(raw)).assign(run_id=run_id)
    df = df.reindex(columns=schema.livestock_columns())
    return df.sort_values("receipt", kind="stable").reset_index(drop=True)


def build_design_review(raw: pd.DataFrame, run_id: str, snapshot_date: str,
                        rows_updated_at: str) -> pd.DataFrame:
    df = schema.coerce(raw.rename(columns=schema.DESIGN_REVIEW_RENAME))
    for col in ("damName", "projectType", "status", "designFirm", "county"):
        df[col] = df[col].astype("string").str.strip()
    df = df.assign(snapshot_date=snapshot_date, source_rows_updated_at=rows_updated_at,
                   run_id=run_id).reindex(columns=schema.design_review_columns())
    return df.sort_values(["damId", "receivedDate", "projectType", "status"],
                          kind="stable", na_position="last").reset_index(drop=True)


def _parse(art: sources.Artifact) -> pd.DataFrame:
    if art.source == sources.SOCRATA:
        return parsers.parse_socrata(art.local_path, art.metadata["select"])
    return parsers.parse_rest(art.local_path, art.metadata["fields"])


def run(*, run_id: str, snapshot_date: str | None = None,
        write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every saved artifact and build the output tables. Returns ``{table: frame}``."""
    snapshot_date = snapshot_date or _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d")
    raw_manifest = fetch.read_manifest()
    raw: dict[str, pd.DataFrame] = {}
    prov: list[provenance.ProvenanceRecord] = []
    errors: list[dict] = []
    meta_of: dict[str, dict] = {}
    for art in sources.discover():
        if not art.local_path.exists():
            continue
        meta = raw_manifest.get(str(art.local_path.relative_to(config.ORIGINAL)), {})
        meta_of[art.name] = meta
        try:
            raw[art.name] = _parse(art)
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name,
                           "artifact": str(art.local_path),
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            quality, notes = "degraded", f"parse failed: {type(err).__name__}"
        if art.source == sources.SOCRATA and meta.get("rows_updated_at"):
            notes = (notes + "; " if notes else "") + f"rowsUpdatedAt={meta['rows_updated_at']}"
        prov.append(provenance.ProvenanceRecord(
            source=art.name, vintage=art.vintage, source_url=art.url,
            retrieved_at=meta.get("retrieved_at", ""), sha256=sha256_file(art.local_path),
            extraction_quality=quality, extraction_notes=notes,
            parser_module="dam_safety.parsers", source_license=art.license))

    out: dict[str, pd.DataFrame] = {}
    builders = {
        "dams": (lambda: build_dams(raw, run_id))
        if {"jurisdictional", "non_jurisdictional"} <= set(raw) else None,
        "livestock_erosion_dams": (lambda: build_livestock(raw["livestock_erosion"], run_id))
        if "livestock_erosion" in raw else None,
        "design_review": (lambda: build_design_review(
            raw["design_review"], run_id, snapshot_date,
            meta_of.get("design_review", {}).get("rows_updated_at", "")))
        if "design_review" in raw else None,
    }
    for table, build in builders.items():
        if build is None:
            continue
        try:
            out[table] = schema.validate(table, build())
        except Exception as err:  # noqa: BLE001
            errors.append({"source": "build", "name": table, "artifact": "",
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        for table, df in out.items():
            df.to_csv(config.PROCESSED / f"{table}.csv", index=False, lineterminator="\n")
        provenance.write(prov, config.PROVENANCE_CSV)
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "extraction_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    return out
