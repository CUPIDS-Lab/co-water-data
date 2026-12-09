"""Paths, HTTP defaults and the sources registry.

Non-secret configuration (archive file names, the attribute columns read) lives in
``data/lookups/sources.yaml``. No API key.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/irrigated-lands/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

PARCELS_DIR = ORIGINAL / "parcels"            # one person-free attribute extract per zip
MANIFEST = ORIGINAL / "manifest.json"         # per zip: bytes, sha256, Last-Modified, layers
PROVENANCE_CSV = PROCESSED / "provenance.csv"
SNAPSHOTS = PROCESSED / "snapshots"           # committed, append-only (#103)
SOURCES_YAML = LOOKUPS / "sources.yaml"

# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 600
MAX_RETRIES = int(os.environ.get("IRRIGATED_MAX_RETRIES", "4"))


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)
