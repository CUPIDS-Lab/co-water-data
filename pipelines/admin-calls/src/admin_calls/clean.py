"""Cleanup: saved responses → one validated call table + provenance.

The shared ``co_pipeline_core.clean.run`` de-duplicates on a time-series key
``(source, id, datetime, variable)``; a call is an event keyed on ``call_number``
alone, and the two endpoints overlap (the history includes every call still in
effect), so the merge rule is domain logic and lives here. Everything else is the
shared pattern: errors are durable, not fatal (a parser failure is logged to
``data/audit/extraction_errors.json`` and marks the extract ``degraded`` in
``provenance.csv``), and provenance rows come from ``co_pipeline_core.provenance``.

**Merge rule.** History and the active list are concatenated; for a
``call_number`` in both, the row with the later ``modified`` wins, and on a tie the
active list (the fresher read) wins. ``source`` records which endpoint the kept row
came from.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd

from admin_calls import config, provenance, schema


def _record_error(source: str, artifact_path: Path, err: Exception) -> None:
    errs_path = config.AUDIT / "extraction_errors.json"
    errs = json.loads(errs_path.read_text()) if errs_path.exists() else []
    errs.append({"source": source, "artifact": str(artifact_path),
                 "error": f"{type(err).__name__}: {err}",
                 "at": _dt.datetime.now(_dt.UTC).isoformat()})
    errs_path.parent.mkdir(parents=True, exist_ok=True)
    errs_path.write_text(json.dumps(errs, indent=2))


def merge(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate per-source frames and keep one row per ``call_number``."""
    frames = [f for f in frames if len(f)]
    if not frames:
        return pd.DataFrame(columns=schema.LONG_COLUMNS)
    order = {slug: i for i, slug in enumerate(schema.SOURCE_SLUGS)}   # history < active
    data = pd.concat(frames, ignore_index=True)
    data = (data.assign(_mod=pd.to_datetime(data["modified"], utc=True, errors="coerce"),
                        _src=data["source"].map(order))
                .sort_values(["call_number", "_mod", "_src"], na_position="first")
                .drop_duplicates("call_number", keep="last")
                .drop(columns=["_mod", "_src"])
                .sort_values("call_number")
                .reset_index(drop=True))
    return data[schema.LONG_COLUMNS]


def run(*, sources: list[str] | None = None, fail_on_empty: bool = False,
        write: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ingest → merge → validate → write. Returns ``(data, provenance)`` frames."""
    errs_path = config.AUDIT / "extraction_errors.json"
    if errs_path.exists():
        errs_path.unlink()

    frames: list[pd.DataFrame] = []
    prov: list[provenance.ProvenanceRecord] = []
    now = _dt.datetime.now(_dt.UTC).isoformat()
    for slug, src in config.get_sources().items():
        if sources and slug not in sources:
            continue
        for art in src.discover():
            if not art.local_path.exists():
                continue  # not fetched yet (or zero records) — retrieve first
            try:
                frames.append(src.ingest(art))
                quality, notes = "clean", ""
            except Exception as err:  # noqa: BLE001  # durable, not fatal
                _record_error(slug, art.local_path, err)
                quality, notes = "degraded", f"parse failed: {type(err).__name__}"
            prov.append(provenance.ProvenanceRecord(
                source=slug, vintage=art.vintage, source_url=art.url, retrieved_at=now,
                sha256=provenance.sha256_file(art.local_path),
                extraction_quality=quality, extraction_notes=notes,
                parser_module="admin_calls.parsers.dwr_calls", source_license=src.license))

    data = schema.with_reference_names(merge(frames))
    if not data.empty:
        data = schema.validate(data)
    if fail_on_empty and data.empty:
        raise RuntimeError("clean.run produced zero rows — likely a layout/endpoint regression.")

    prov_df = pd.DataFrame([p.__dict__ for p in prov], columns=provenance.PROVENANCE_COLUMNS)
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        data.to_csv(config.CANONICAL_CSV, index=False)
        prov_df.to_csv(config.PROVENANCE_CSV, index=False)
    return data, prov_df
