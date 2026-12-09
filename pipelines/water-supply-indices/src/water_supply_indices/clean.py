"""Clean: saved row lists -> four validated CSVs + provenance.

- ``swsi_basin.csv``, ``swsi_huc.csv``, ``swsi_components.csv``: the SWSI history as
  published (2010-10 on), each with ``division`` (the DWR water division the SWSI
  basin matches, ``data/lookups/swsi_basins.csv``) and ``report_date``.
- ``swsp_plans.csv``: today's active substitute water supply plans, stamped with
  ``snapshot_date`` and the dataset's ``rowsUpdatedAt``, with DWR division and
  district names from the shared reference lookups (#94).

Every row carries ``run_id``. A dataset that fails to parse or validate is logged
to ``data/audit/extraction_errors.json``; the rest continue.
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import provenance, reference
from co_pipeline_core.provenance import sha256_file

from water_supply_indices import config, fetch, parsers, schema, sources


def basins() -> pd.DataFrame:
    """The SWSI basin crosswalk: SWSI basin -> DWR division -> snowpack basins."""
    df = pd.read_csv(config.BASINS_CSV, dtype=str, keep_default_na=False)
    df["division"] = df["division"].astype(int)
    return df


def _swsi(raw: pd.DataFrame, table: str, run_id: str) -> pd.DataFrame:
    df = schema.coerce(raw)
    df["basin"] = df["basin"].astype("string").str.strip()
    df = df.merge(basins()[["basin", "division"]], on="basin", how="left")
    df["division"] = df["division"].astype("Int64")
    df["report_date"] = pd.to_datetime(
        {"year": df["report_year"], "month": df["report_month"], "day": 1},
        errors="coerce").dt.strftime("%Y-%m-%d")
    df = df.assign(run_id=run_id).reindex(columns=schema.COLUMNS[table])
    return df.sort_values(schema.KEYS[table], kind="stable").reset_index(drop=True)


def build_plans(raw: pd.DataFrame, run_id: str, snapshot_date: str,
                rows_updated_at: str) -> pd.DataFrame:
    df = schema.coerce(raw.rename(columns=schema.PLAN_RENAME))
    for col in ("plan_type", "plan_status", "county"):
        df[col] = df[col].astype("string").str.strip()
    div = reference.load("waterdivision")[["division", "divisionName"]]
    wd = reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]]
    df = (df.merge(div.rename(columns={"divisionName": "division_name"}), on="division", how="left")
            .merge(wd.rename(columns={"waterDistrict": "water_district",
                                      "waterDistrictName": "water_district_name"}),
                   on="water_district", how="left"))
    df = df.assign(snapshot_date=snapshot_date, source_rows_updated_at=rows_updated_at,
                   run_id=run_id).reindex(columns=schema.COLUMNS["swsp_plans"])
    return df.sort_values(schema.KEYS["swsp_plans"], kind="stable").reset_index(drop=True)


def run(*, run_id: str, snapshot_date: str | None = None,
        write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every saved dataset and build the output tables. Returns ``{table: frame}``."""
    snapshot_date = snapshot_date or _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d")
    manifest = fetch.read_manifest()
    out: dict[str, pd.DataFrame] = {}
    prov: list[provenance.ProvenanceRecord] = []
    errors: list[dict] = []
    for art in sources.discover():
        if not art.local_path.exists():
            continue
        meta = manifest.get(str(art.local_path.relative_to(config.ORIGINAL)), {})
        updated = meta.get("rows_updated_at", "")
        try:
            raw = parsers.parse_socrata(art.local_path, art.metadata["select"])
            if art.name == "swsp_plans":
                df = build_plans(raw, run_id, snapshot_date, updated)
            else:
                df = _swsi(raw, art.name, run_id)
            out[art.name] = schema.validate(art.name, df)
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name,
                           "artifact": str(art.local_path),
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            quality, notes = "degraded", f"failed: {type(err).__name__}"
        notes = "; ".join(n for n in (notes, f"dataset={art.metadata['dataset_id']}",
                                      f"rowsUpdatedAt={updated}" if updated else "") if n)
        prov.append(provenance.ProvenanceRecord(
            source=art.name, vintage=art.vintage, source_url=art.url,
            retrieved_at=meta.get("retrieved_at", ""), sha256=sha256_file(art.local_path),
            extraction_quality=quality, extraction_notes=notes,
            parser_module="water_supply_indices.parsers", source_license=art.license))
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        for table, df in out.items():
            df.to_csv(config.PROCESSED / f"{table}.csv", index=False, lineterminator="\n")
        provenance.write(prov, config.PROVENANCE_CSV)
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "extraction_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    return out
