"""Regenerate the committed lookups in ``data/lookups/`` from a processed run.

The only way the committed tables change (repo rule: a seed changes only by
regenerating it with the pipeline's seed builder, and the change is logged in the
decision log). Refuses to write unless every table parsed and the join-integrity
checks passed, so a partial or broken pull can never replace a good lookup.
"""
from __future__ import annotations

import shutil

from dwr_reference import config, schema


def update_lookups(frames: dict, checks: list[dict]) -> list[str]:
    """Copy ``data/processed/<table>.csv`` + ``manifest.csv`` into ``data/lookups/``."""
    missing = [t for t in schema.ALL_TABLES if t not in frames]
    if missing:
        raise RuntimeError(f"refusing to update lookups: tables missing from this run: {missing}")
    failed = [c["check"] for c in checks if not c["ok"]]
    if failed:
        raise RuntimeError(f"refusing to update lookups: integrity check(s) failed: {failed}")
    config.LOOKUPS.mkdir(parents=True, exist_ok=True)
    written = []
    for name in schema.ALL_TABLES + ["manifest"]:
        src = config.PROCESSED / f"{name}.csv"
        shutil.copyfile(src, config.LOOKUPS / src.name)
        written.append(src.name)
    return written
