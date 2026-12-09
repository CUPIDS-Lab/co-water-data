"""Clean: saved pages -> one validated CSV per table + provenance.

Pages are found through ``data/original/manifest.json`` (endpoint, request, page) and
parsed offline. A page that fails to parse is recorded in
``data/audit/extraction_errors.json`` and the rest continue (durable, not fatal); a
table that fails validation is left out and the pipeline exits 1.

What happens per table:

- ``structures``: the personal-information rule (issue #93,
  ``co_pipeline_core.personal_info``): on well rows (``structureType`` WELL or blank)
  ``structureName``, ``associatedAkas`` and ``utmX``/``utmY`` are blanked and
  latitude/longitude rounded to 0.01 degree (``coord_precision_deg``); ditches,
  canals, tunnels, reservoirs and other structures keep their names and full
  coordinates. Division, district and in-use-status names are joined from the
  shared DWR reference lookups (``co_pipeline_core.reference``, #122).
- ``water_classes``: ``waterclassNum`` renamed ``waterClassNum``; and
  ``water_class_codes``, the distinct source / use / type codes with their
  descriptions (the vocabulary of the SFUTG water-class identifier).
- ``diversions_*``: ``obsCodeLong`` joined by code *and year* (DWR reused ``U``).
- ``telemetry_discharge_daily``: the station's WDID joined from the conveyance seed.
"""
from __future__ import annotations

import datetime as _dt
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info, provenance, reference

from dwr_structures import config, fetch, parsers, schema, seed

#: Name-like columns blanked on well rows, beyond ``personal_info.WELL_ROW_DROP``:
#: an alias list can repeat the owner's name ("SMITH WELL NO 2"). The fetch step has
#: already blanked them in the raw page (``privacy``); this repeats it on the frame.
EXTRA_WELL_ROW_BLANK = ["associatedAkas"]


def _record_error(errors: list, endpoint: str, path: str, err: Exception) -> None:
    errors.append({"endpoint": endpoint, "artifact": path,
                   "error": f"{type(err).__name__}: {err}",
                   "at": _dt.datetime.now(_dt.UTC).isoformat()})


def pages_by_endpoint(manifest: dict) -> dict[str, list[tuple[str, dict]]]:
    out: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for rel, meta in sorted(manifest.items()):
        out[meta["endpoint"]].append((rel, meta))
    return out


# ── per-table transforms (pure; unit-tested) ─────────────────────────────────
def is_well(df: pd.DataFrame) -> pd.Series:
    return personal_info.is_well_type(df["structureType"])


def clean_structures(raw: pd.DataFrame, conveyance_wdids: set[str] | None = None) -> pd.DataFrame:
    df = raw.rename(columns={"latdecdeg": "latitude", "longdecdeg": "longitude"})
    well = is_well(df)
    df = personal_info.blank_well_rows(df, well)
    for col in EXTRA_WELL_ROW_BLANK:
        df[col] = df[col].astype(object).where(~well, pd.NA)
    df = personal_info.generalize_coords(df, exempt=~well)
    for c in ("division", "waterDistrict"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df = df.merge(reference.load("waterdivision"), on="division", how="left")
    df = df.merge(reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]],
                  on="waterDistrict", how="left")
    df = df.merge(reference.load("currentinusecodes"), on="ciuCode", how="left")
    df["is_conveyance"] = df["wdid"].isin(conveyance_wdids or set())
    for c in ("porStart", "porEnd"):
        df[c] = df[c].astype("string").str.slice(0, 10)
    return df


def _distinct(values: pd.Series):
    vals = list(dict.fromkeys(str(v).strip() for v in values.dropna()))
    return " | ".join(vals) if vals else pd.NA


def clean_water_classes(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename ``waterclassNum`` and fold DWR's duplicate rows into one per class.

    DWR returns a class twice when one of its codes has two descriptions (on
    2026-12-09 class 118564 at 0602901: use code described both as "Change of Use
    Return Flows" and "Cumulative Accretion to river"); the differing values are
    kept, joined with `` | ``."""
    df = raw.rename(columns={"waterclassNum": "waterClassNum"})
    for c in ("porStart", "porEnd"):
        df[c] = df[c].astype("string").str.slice(0, 10)
    key = ["wdid", "waterClassNum"]
    dup = df.duplicated(key, keep=False)
    if dup.any():
        folded = df[dup].groupby(key, as_index=False, sort=False).agg(_distinct)
        df = pd.concat([df[~dup], folded[df.columns]], ignore_index=True)
    return df


def water_class_codes(classes: pd.DataFrame) -> pd.DataFrame:
    """The distinct SOURCE / USE / TYPE codes of the water classes, with descriptions."""
    frames = []
    for part in ("source", "use", "type"):
        sub = classes[[f"{part}Code", f"{part}Descr"]].dropna(subset=[f"{part}Code"])
        sub = sub.rename(columns={f"{part}Code": "code", f"{part}Descr": "description"})
        g = (sub.groupby(["code"], dropna=False)
             .agg(description=("description", lambda s: _distinct(
                      s.astype("string").str.split(r" \| ").explode())),
                  water_classes=("description", "size"))
             .reset_index())
        g.insert(0, "part", part)
        frames.append(g)
    return pd.concat(frames, ignore_index=True)


def obs_code_long(codes: pd.Series, dates: pd.Series) -> pd.Series:
    """Each observation code's meaning in its record's year (``divrecobservationcodes``
    keys on code + start year: ``U`` meant "User Supplied" through 2010 and "User
    Supplied - Unknown Reliability" from 2011). Unknown codes stay blank."""
    lk = reference.load("divrecobservationcodes")
    years = pd.to_numeric(dates.astype("string").str.slice(0, 4), errors="coerce")
    out = pd.Series(pd.NA, index=codes.index, dtype=object)
    for row in lk.itertuples(index=False):
        hit = (codes == row.obsCode) & (years >= row.startIyr)
        if pd.notna(row.endIyr):
            hit &= years <= row.endIyr
        out[hit.fillna(False)] = row.obsCodeLong
    return out


def clean_diversions(raw: pd.DataFrame, interval: str) -> pd.DataFrame:
    df = raw.copy()
    if interval == "daily":
        df["dataMeasDate"] = df["dataMeasDate"].astype("string").str.slice(0, 10)
    else:
        df["dataMeasDate"] = df["dataMeasDate"].astype("string")
    df["obsCodeLong"] = obs_code_long(df["obsCode"], df["dataMeasDate"])
    return df


def clean_telemetry(raw: pd.DataFrame, conveyances: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["measDate"] = df["measDate"].astype("string").str.slice(0, 10)
    # A station can serve more than one WDID; the cross-check compares each.
    first = conveyances.drop_duplicates("abbrev")[["abbrev", "wdid"]]
    return df.merge(first, on="abbrev", how="left")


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
            parser_module="dwr_structures.parsers", source_license=meta.get("license", "")))
    if not frames:
        return None
    return pd.concat(frames, ignore_index=True)


def run(*, write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every saved page; return ``{table: frame}`` for the tables that validated."""
    manifest = fetch.read_manifest()
    grouped = pages_by_endpoint(manifest)
    errors: list[dict] = []
    prov: list[provenance.ProvenanceRecord] = []
    conveyances = seed.load_conveyances()
    conveyance_wdids = set(conveyances["wdid"].dropna())

    raw = {ep: _parse_endpoint(ep, pages, errors, prov) for ep, pages in grouped.items()
           if ep in schema.ENDPOINT_TABLE}
    built: dict[str, pd.DataFrame] = {}
    transforms = {
        "structures": lambda df: clean_structures(df, conveyance_wdids),
        "waterclasses": clean_water_classes,
        "divrecyear": lambda df: clean_diversions(df, "annual"),
        "divrecmonth": lambda df: clean_diversions(df, "monthly"),
        "divrecday": lambda df: clean_diversions(df, "daily"),
        "telemetryday": lambda df: clean_telemetry(df, conveyances),
    }
    for ep, df in raw.items():
        if df is None:
            continue
        table = schema.ENDPOINT_TABLE[ep]
        try:
            built[table] = schema.validate(table, transforms[ep](df))
        except Exception as err:  # noqa: BLE001
            _record_error(errors, ep, table, err)
    if "water_classes" in built:
        try:
            built["water_class_codes"] = schema.validate(
                "water_class_codes", water_class_codes(built["water_classes"]))
        except Exception as err:  # noqa: BLE001
            _record_error(errors, "waterclasses", "water_class_codes", err)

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
