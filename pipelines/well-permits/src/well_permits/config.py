"""Paths, HTTP defaults and the CDSS key loader.

Non-secret source configuration (base URLs, page size, divisions) lives in
``data/lookups/sources.yaml``. The column lists sent as ``fields=`` / ``$select=``
live in :mod:`well_permits.sources`, where a test checks them against the
personal-information rule. The CDSS API key is optional and never committed.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/well-permits/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"
SOURCES_YAML = LOOKUPS / "sources.yaml"

PERMITS_CSV = PROCESSED / "well-permits.csv"
FINAL_PERMITS_CSV = PROCESSED / "final-permits.csv"
ACTIONS_CSV = PROCESSED / "permit-actions.csv"
PROVENANCE_CSV = PROCESSED / "provenance.csv"
MANIFEST = ORIGINAL / "manifest.json"

# A generic User-Agent: no personal name or address goes out with a request.
USER_AGENT = ("co-water-data/1.0 (research data pipeline; well-permits; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 300        # seconds; a 50,000-row page is tens of MB
RATE_LIMIT_SECONDS = float(os.environ.get("WELL_PERMITS_RATE_LIMIT", "1.0"))
MAX_RETRIES = int(os.environ.get("WELL_PERMITS_MAX_RETRIES", "5"))

# Optional. Anonymous DWR REST allows 1,000 calls and 600,000 rows a day, so a full
# snapshot (about 650,000 permit rows) needs a key, or two days split by --divisions.
CDSS_API_KEY = _core.load_cdss_api_key(PROJECT_DIR)


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)
