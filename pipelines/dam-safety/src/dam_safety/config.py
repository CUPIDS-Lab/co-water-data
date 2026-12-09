"""Paths, HTTP defaults and the sources registry.

Non-secret configuration (endpoints, the requested columns) lives in
``data/lookups/sources.yaml``. This pipeline needs **no API key**: a full run is
three anonymous DWR REST calls and two data.colorado.gov requests.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/dam-safety/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

REST_DIR = ORIGINAL / "dwr_rest"              # one JSON response per table
SOCRATA_DIR = ORIGINAL / "socrata"            # the design-review rows (JSON list)
MANIFEST = ORIGINAL / "manifest.json"         # sha256 + retrieval time of every raw file
PROVENANCE_CSV = PROCESSED / "provenance.csv"
SNAPSHOTS = PROCESSED / "snapshots"           # committed, append-only (#101)
SOURCES_YAML = LOOKUPS / "sources.yaml"

# ── HTTP defaults ────────────────────────────────────────────────────────────
# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 180
RATE_LIMIT_SECONDS = float(os.environ.get("DAM_SAFETY_RATE_LIMIT", "0.5"))
MAX_RETRIES = int(os.environ.get("DAM_SAFETY_MAX_RETRIES", "4"))


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)
