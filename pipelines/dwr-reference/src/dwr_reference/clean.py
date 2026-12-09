"""Clean: saved responses -> one validated CSV per table + provenance + manifest.

Each REST response and each boundary zip is parsed on its own; a failure is
recorded in ``data/audit/extraction_errors.json`` and the rest continue (durable,
not fatal). Outputs in ``data/processed/``:

- ``<table>.csv`` for the 16 REST tables and the 4 boundary attribute tables;
- ``provenance.csv`` (the shared per-extract sidecar, ``co_pipeline_core.provenance``;
  one row per table, ``source`` = the table name);
- ``manifest.csv`` (per table: source URL, retrieval time, rows, raw + CSV sha256,
  CRS for boundaries). ``seed.update_lookups`` commits it with the lookups.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path

import pandas as pd
from co_pipeline_core import provenance
from co_pipeline_core.provenance import sha256_file

from dwr_reference import config, fetch, parsers, schema, sources

MANIFEST_COLUMNS = ["table", "source", "source_url", "retrieved_at", "rows", "raw_file",
                    "raw_bytes", "raw_sha256", "csv_sha256", "crs", "source_last_updated"]


def table_name(art: sources.Artifact) -> str:
    """The output table an artifact produces."""
    if art.source == sources.GIS:
        return schema.BOUNDARY_TABLES[art.name]["table"]
    return art.name


def crs_name(wkt: str) -> str:
    m = re.match(r'\s*(?:PROJCS|GEOGCS)\["([^"]+)"', wkt)
    return m.group(1) if m else ""


def parse(art: sources.Artifact) -> pd.DataFrame:
    if art.source == sources.GIS:
        df = parsers.parse_boundary(art.local_path, art.name)
    else:
        df = parsers.parse_rest(art.local_path, art.metadata["fields"])
    return schema.validate(table_name(art), df)


def _record_error(errors: list, art: sources.Artifact, err: Exception) -> None:
    errors.append({"source": art.source, "name": art.name, "artifact": str(art.local_path),
                   "error": f"{type(err).__name__}: {err}",
                   "at": _dt.datetime.now(_dt.UTC).isoformat()})


def run(*, tables: set[str] | None = None, write: bool = True) -> dict[str, pd.DataFrame]:
    """Parse every saved artifact. Returns ``{table: frame}`` for the tables that parsed."""
    raw_manifest = fetch.read_manifest()
    frames: dict[str, pd.DataFrame] = {}
    prov: list[provenance.ProvenanceRecord] = []
    rows: list[dict] = []
    errors: list[dict] = []
    for art in sources.discover(tables):
        if not art.local_path.exists():
            continue
        name = table_name(art)
        rel = str(art.local_path.relative_to(config.ORIGINAL))
        meta = raw_manifest.get(rel, {})
        raw_sha = sha256_file(art.local_path)
        try:
            df = parse(art)
            quality, notes = "clean", ""
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            _record_error(errors, art, err)
            df, quality, notes = None, "degraded", f"parse failed: {type(err).__name__}"
        prov.append(provenance.ProvenanceRecord(
            source=name, vintage=art.vintage, source_url=art.url,
            retrieved_at=meta.get("retrieved_at", ""), sha256=raw_sha,
            extraction_quality=quality, extraction_notes=notes,
            parser_module="dwr_reference.parsers", source_license=art.license))
        if df is None:
            continue
        frames[name] = df
        csv_path = config.PROCESSED / f"{name}.csv"
        if write:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(csv_path, index=False, lineterminator="\n")
        rows.append({
            "table": name, "source": art.source, "source_url": art.url,
            "retrieved_at": meta.get("retrieved_at", ""), "rows": len(df), "raw_file": rel,
            "raw_bytes": art.local_path.stat().st_size, "raw_sha256": raw_sha,
            "csv_sha256": sha256_file(csv_path) if write else "",
            "crs": crs_name(parsers.read_prj(art.local_path)) if art.source == sources.GIS else "",
            "source_last_updated": art.metadata.get("source_last_updated", ""),
        })
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        provenance.write(prov, config.PROVENANCE_CSV)
        pd.DataFrame(rows, columns=MANIFEST_COLUMNS).to_csv(
            config.PROCESSED / "manifest.csv", index=False, lineterminator="\n")
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "extraction_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    return frames


def read_table(name: str, directory: Path) -> pd.DataFrame:
    """Read a written table back as text (exact comparison, no type coercion)."""
    return pd.read_csv(Path(directory) / f"{name}.csv", dtype=str, keep_default_na=False)
