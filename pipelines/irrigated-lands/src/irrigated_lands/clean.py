"""Clean: person-free attribute extracts + the manifest -> three validated CSVs.

- ``irrigated_parcels.csv``: every irrigated-lands layer of every extracted zip,
  stacked. ``cal_year`` comes from the layer name; the up-to-9 ditch WDIDs and
  up-to-20 well ids of a parcel are joined with ``;`` into ``sw_wdids`` / ``gw_ids``.
- ``irrigated_acres.csv``: acres and parcel counts grouped by archive (``region``),
  year, division, water district, crop and irrigation method, with DWR division and
  district names from the shared reference lookups (#94).
- ``gis_archive.csv``: one row per upstream zip from ``manifest.json``.
- ``parcel_uses.csv`` and ``parcel_use_acres.csv`` (#161): Divisions 4-7 per ditch, from
  the DWR REST pages (``parcel_uses``). Not built if a configured district was not pulled.

Every row carries ``run_id``. A failure is logged to
``data/audit/extraction_errors.json``; the rest continue.
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import provenance, reference

from irrigated_lands import config, fetch, parcel_uses, schema, sources


def _join_ids(df: pd.DataFrame, cols: list[str]) -> pd.Series:
    vals = df.reindex(columns=cols).fillna("").astype(str).apply(lambda s: s.str.strip())
    return vals.apply(lambda r: schema.LIST_SEP.join(v for v in r if v), axis=1)


def build_parcels(raw: pd.DataFrame, region: str, run_id: str) -> pd.DataFrame:
    df = raw.rename(columns=schema.PARCEL_RENAME)
    df["sw_wdids"] = _join_ids(raw, schema.SW_COLUMNS)
    df["gw_ids"] = _join_ids(raw, schema.GW_COLUMNS)
    df = df.assign(region=region, cal_year=raw["layer_year"], run_id=run_id)
    df = schema.coerce(df.reindex(columns=schema.COLUMNS["irrigated_parcels"]))
    df["acres"] = df["acres"].round(4)
    return df.reset_index(drop=True)


def build_acres(parcels: pd.DataFrame, run_id: str) -> pd.DataFrame:
    key = schema.KEYS["irrigated_acres"]
    g = (parcels.groupby(key, dropna=False, sort=True)
         .agg(parcels=("acres", "size"), acres=("acres", "sum")).reset_index())
    g["acres"] = g["acres"].round(2)
    div = reference.load("waterdivision")[["division", "divisionName"]]
    wd = reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]]
    for frame, col in ((div, "division"), (wd, "waterDistrict")):
        frame[col] = pd.to_numeric(frame[col], errors="coerce").astype("Int64")
    g = (g.merge(div.rename(columns={"divisionName": "division_name"}), on="division",
                 how="left")
          .merge(wd.rename(columns={"waterDistrict": "water_district",
                                    "waterDistrictName": "water_district_name"}),
                 on="water_district", how="left"))
    g = schema.coerce(g.assign(run_id=run_id).reindex(columns=schema.COLUMNS["irrigated_acres"]))
    return g.sort_values(key, kind="stable", na_position="last").reset_index(drop=True)


def build_archive(manifest: dict, run_id: str) -> pd.DataFrame:
    rows = []
    for name, m in sorted(manifest.items()):
        years = [int(layer.rsplit("_", 1)[-1]) for layer in m.get("layers", [])]
        rows.append({"archive": name, "file": m["file"], "url": m["url"],
                     "description": m.get("description", ""), "bytes": m["bytes"], "sha256": m["sha256"],
                     "last_modified": m.get("last_modified", ""),
                     "retrieved_at": m["retrieved_at"],
                     "layers": schema.LIST_SEP.join(m.get("layers", [])),
                     "first_year": min(years) if years else None,
                     "last_year": max(years) if years else None,
                     "parcel_rows": m.get("rows", 0), "run_id": run_id})
    return schema.coerce(pd.DataFrame(rows, columns=schema.COLUMNS["gis_archive"]))


def run(*, run_id: str, write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every extract and build the output tables. Returns ``{table: frame}``."""
    manifest = fetch.read_manifest()
    out: dict[str, pd.DataFrame] = {}
    prov: list[provenance.ProvenanceRecord] = []
    errors: list[dict] = []
    parcels = []
    for art in sources.discover():
        meta = manifest.get(art.name)
        if not meta:
            continue
        quality, notes = "clean", ""
        try:
            if art.extract:
                raw = pd.read_csv(art.local_path, dtype=str, keep_default_na=False)
                parcels.append(build_parcels(raw, art.name, run_id))
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name,
                           "artifact": str(art.local_path),
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            quality, notes = "degraded", f"failed: {type(err).__name__}"
        notes = "; ".join(n for n in (
            notes, f"bytes={meta['bytes']}",
            f"last_modified={meta.get('last_modified', '')}",
            (f"layers={len(meta.get('layers', []))}; person-free attribute extract"
             if art.extract else "archived checksum only (same layers as another zip)"))
            if n)
        prov.append(provenance.ProvenanceRecord(
            source=art.name, vintage=art.vintage, source_url=art.url,
            retrieved_at=meta.get("retrieved_at", ""), sha256=meta["sha256"],
            extraction_quality=quality, extraction_notes=notes,
            parser_module="irrigated_lands.parsers", source_license=art.license))
    for m in sorted(parcel_uses.read_manifest().values(),
                    key=lambda m: (m["water_district"], m["page"])):
        if m["purpose"] != "publish":
            continue
        prov.append(provenance.ProvenanceRecord(
            source=f"rest_wd{m['water_district']:02d}", vintage="current",
            source_url=m["url"], retrieved_at=m["retrieved_at"], sha256=m["sha256"],
            extraction_quality="clean",
            extraction_notes=(f"page {m['page']}; rows={m['rows']}"
                              + ("" if m["file"] else "; zero records (HTTP 404)")),
            parser_module="irrigated_lands.parcel_uses", source_license=m["license"]))
    for table, build in (
            ("irrigated_parcels", lambda: pd.concat(parcels, ignore_index=True)),
            ("irrigated_acres", lambda: build_acres(out["irrigated_parcels"], run_id)),
            ("gis_archive", lambda: build_archive(manifest, run_id)),
            ("parcel_uses", lambda: parcel_uses.build_parcel_uses(parcel_uses.load(), run_id)),
            ("parcel_use_acres", lambda: parcel_uses.build_acres(out["parcel_uses"], run_id))):
        try:
            out[table] = schema.validate(table, build())
        except Exception as err:  # noqa: BLE001
            errors.append({"source": "clean", "name": table,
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
