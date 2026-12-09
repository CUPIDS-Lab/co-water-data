"""Paths, HTTP defaults and the sources registry.

Non-secret configuration (dataset ids, the requested columns) lives in
``data/lookups/sources.yaml``; the SWSI basin crosswalk in
``data/lookups/swsi_basins.csv``. No API key or app token.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/water-supply-indices/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

SOCRATA_DIR = ORIGINAL / "socrata"            # one JSON row list per dataset
MANIFEST = ORIGINAL / "manifest.json"         # sha256, retrieval time, rowsUpdatedAt
PROVENANCE_CSV = PROCESSED / "provenance.csv"
SNAPSHOTS = PROCESSED / "snapshots"           # committed, append-only (#102)
SOURCES_YAML = LOOKUPS / "sources.yaml"
BASINS_CSV = LOOKUPS / "swsi_basins.csv"

# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 180
MAX_RETRIES = int(os.environ.get("WSI_MAX_RETRIES", "4"))


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)
