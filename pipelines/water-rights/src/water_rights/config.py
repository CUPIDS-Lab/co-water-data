"""Paths, HTTP defaults, and the SOURCES registry.

Non-secret per-source configuration (base URL, endpoints, the ``fields=`` lists,
the division partition) lives in ``data/lookups/sources.yaml`` so it is editable
without touching code. The CDSS API key is optional and secret: it comes from the
environment or a git-ignored ``dwr_api.json`` and is never committed or written
into a URL.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/water-rights/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

NET_AMOUNTS_CSV = PROCESSED / "net-amounts.csv"
TRANSACTIONS_CSV = PROCESSED / "transactions.csv"
STRUCTURES_CSV = PROCESSED / "structures.csv"
PROVENANCE_CSV = PROCESSED / "provenance.csv"
MANIFEST = ORIGINAL / "manifest.json"
SOURCES_YAML = LOOKUPS / "sources.yaml"

# ── HTTP defaults ────────────────────────────────────────────────────────────
# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 300        # seconds — a 50,000-row page is tens of MB
RATE_LIMIT_SECONDS = float(os.environ.get("WATER_RIGHTS_RATE_LIMIT", "1.0"))
MAX_RETRIES = int(os.environ.get("WATER_RIGHTS_MAX_RETRIES", "4"))

# Optional. Anonymous use is limited to 1,000 calls and 600,000 rows a day; a key
# raises the limits. Resolution order: $CDSS_API_KEY, else a git-ignored
# ``dwr_api.json`` (pipeline root, then repo root). Sent only in the ``Token``
# header (see fetch._session), never in a URL.
CDSS_API_KEY = _core.load_cdss_api_key(PROJECT_DIR)


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml`` (endpoints + per-source params)."""
    return _core.read_sources_yaml(SOURCES_YAML)


def get_sources() -> dict:
    """Instantiate the registered Source objects keyed by slug.

    Imported lazily to avoid a circular import (sources.py imports config).
    """
    from water_rights.sources import SOURCES

    return {slug: cls() for slug, cls in SOURCES.items()}
