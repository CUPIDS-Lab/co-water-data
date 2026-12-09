"""Paths, HTTP defaults, and the table/layer registry.

Non-secret configuration (endpoints, requested fields, GIS file names) lives in
``data/lookups/sources.yaml`` so it is editable without touching code. This
pipeline needs **no API key**: every reference table is one anonymous REST call.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/dwr-reference/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

REST_DIR = ORIGINAL / "dwr_rest"              # one JSON response per table
GIS_DIR = ORIGINAL / "dwr_gis"                # the zipped shapefiles, byte-for-byte
MANIFEST = ORIGINAL / "manifest.json"         # sha256 of every raw file
PROVENANCE_CSV = PROCESSED / "provenance.csv"
SOURCES_YAML = LOOKUPS / "sources.yaml"
LOOKUP_MANIFEST = LOOKUPS / "manifest.csv"    # committed: what each lookup came from

# ── HTTP defaults ────────────────────────────────────────────────────────────
# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 120
RATE_LIMIT_SECONDS = float(os.environ.get("DWR_REFERENCE_RATE_LIMIT", "0.5"))
MAX_RETRIES = int(os.environ.get("DWR_REFERENCE_MAX_RETRIES", "4"))


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)
