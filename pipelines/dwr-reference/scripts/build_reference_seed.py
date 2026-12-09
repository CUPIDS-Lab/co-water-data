#!/usr/bin/env python3
"""Regenerate the committed DWR reference lookups in ``data/lookups/`` (issue #94).

    cd pipelines/dwr-reference
    uv run python scripts/build_reference_seed.py

Runs a fresh live pull (16 anonymous DWR REST calls + 4 boundary zips from the DNR
file server; no API key), prints the version check against the lookups now
committed, and rewrites ``data/lookups/<table>.csv`` + ``manifest.csv`` only when
every table parsed and the join-integrity checks passed. Review ``git diff
data/lookups/`` and record the regeneration in docs/reference/decision-log.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dwr_reference import pipeline

if __name__ == "__main__":
    raise SystemExit(pipeline.run(mode="live", fresh=True, update_lookups=True))
