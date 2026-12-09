"""Paths, HTTP defaults, and the SOURCES registry.

Non-secret configuration (base URL, endpoints, the requested ``fields=`` list) lives
in ``data/lookups/sources.yaml``. The CDSS API key is optional for this pipeline (two
requests a day fit the anonymous limit); when present it comes from ``$CDSS_API_KEY``
or a git-ignored ``dwr_api.json`` and is sent in the ``Token`` header, never the URL.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/admin-calls/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"
# Committed, append-only daily snapshots of the active list (the repo convention for
# snapshots, #78: the one committed path under data/processed/).
SNAPSHOTS = PROCESSED / "snapshots"

CANONICAL_CSV = PROCESSED / "admin-calls.csv"
PROVENANCE_CSV = PROCESSED / "provenance.csv"
MANIFEST = ORIGINAL / "manifest.json"
SOURCES_YAML = LOOKUPS / "sources.yaml"

# ── HTTP defaults ────────────────────────────────────────────────────────────
# A generic, person-free User-Agent (no maintainer name or email in requests).
USER_AGENT = ("co-water-data/admin-calls (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 180        # seconds — the full call history is a ~30 MB response
RATE_LIMIT_SECONDS = float(os.environ.get("ADMIN_CALLS_RATE_LIMIT", "1.0"))
MAX_RETRIES = int(os.environ.get("ADMIN_CALLS_MAX_RETRIES", "4"))
# Transient statuses worth a retry. NOT 403: on DWR REST a 403 means the anonymous
# daily limit was hit, and retrying only spends more of it.
RETRY_CODES = (429, 500, 502, 503, 504)

CDSS_API_KEY = _core.load_cdss_api_key(PROJECT_DIR)


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml`` (endpoints + the ``fields=`` list)."""
    return _core.read_sources_yaml(SOURCES_YAML)


def get_sources() -> dict:
    """Instantiate the registered Source objects keyed by slug (lazy import:
    sources.py imports config)."""
    from admin_calls.sources import SOURCES

    return {name: cls() for name, cls in SOURCES.items()}
