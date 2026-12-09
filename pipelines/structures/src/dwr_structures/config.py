"""Paths, HTTP defaults, the optional CDSS key, and the endpoint registry.

Non-secret configuration (endpoints, the ``fields=`` lists, batch sizes, the
anonymous-run limits) lives in ``data/lookups/sources.yaml`` so it is editable
without touching code. The CDSS API key is optional: it is read from
``$CDSS_API_KEY`` or a git-ignored ``dwr_api.json`` and sent only in the ``Token``
header (``co_pipeline_core.fetch.make_session``), never in a URL.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/structures/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

REST_DIR = ORIGINAL / "dwr_rest"              # one JSON response per request (page)
MANIFEST = ORIGINAL / "manifest.json"         # sha256 + request of every raw file
PROVENANCE_CSV = PROCESSED / "provenance.csv"
SOURCES_YAML = LOOKUPS / "sources.yaml"
CONVEYANCES_CSV = LOOKUPS / "conveyances.csv"  # the committed seed (scripts/build_conveyance_seed.py)

# ── HTTP defaults ────────────────────────────────────────────────────────────
# A generic, person-free User-Agent (no name or email in requests).
USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")
REQUEST_TIMEOUT = 180
RATE_LIMIT_SECONDS = float(os.environ.get("STRUCTURES_RATE_LIMIT", "1.0"))
MAX_RETRIES = int(os.environ.get("STRUCTURES_MAX_RETRIES", "4"))

#: 1 cubic foot per second for one day, in acre-feet (86,400 ft^3 / 43,560 ft^3).
CFS_DAY_IN_AF = 86400 / 43560


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml``."""
    return _core.read_sources_yaml(SOURCES_YAML)


def cdss_api_key() -> str:
    """The optional CDSS key (``$CDSS_API_KEY`` or ``dwr_api.json``), or ``""``."""
    return _core.load_cdss_api_key(PROJECT_DIR)
