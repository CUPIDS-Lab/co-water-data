"""Paths, HTTP defaults, and the SOURCES registry.

Non-secret per-source configuration (base URLs, endpoint templates, parameter
codes) lives in ``data/lookups/sources.yaml`` so it is editable without touching
code. Secrets (the optional CDSS API key) come from the environment / ``.env``
and are never committed.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

# ── paths ────────────────────────────────────────────────────────────────────
PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/streamflow/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"

CANONICAL_CSV = PROCESSED / "streamflow.csv"
PROVENANCE_CSV = PROCESSED / "provenance.csv"
MANIFEST = ORIGINAL / "manifest.json"
SOURCES_YAML = LOOKUPS / "sources.yaml"
CONCEPTS_YAML = LOOKUPS / "concepts.yaml"
SITES_CSV = LOOKUPS / "sites.csv"
# The published station table: the seed + DWR reference division / district names (#122).
SITES_PROCESSED_CSV = PROCESSED / "sites.csv"

# ── HTTP defaults ────────────────────────────────────────────────────────────
USER_AGENT = _core.user_agent("streamflow")
REQUEST_TIMEOUT = 120        # seconds — USGS full-POR daily responses can be multi-MB
# Polite delay between requests + retry budget. Both are env-overridable because CDSS
# throttles a sustained burst of large full-history requests with HTTP 403 — raise
# STREAMFLOW_RATE_LIMIT (e.g. 3) and/or set CDSS_API_KEY for a clean full DWR pull.
RATE_LIMIT_SECONDS = float(os.environ.get("STREAMFLOW_RATE_LIMIT", "0.5"))
MAX_RETRIES = int(os.environ.get("STREAMFLOW_MAX_RETRIES", "5"))
# Circuit breaker: after this many artifacts in a row from one source fail on a
# throttle (CDSS 403 / USGS 429, each already retried with back-off), skip the rest
# of that source for the run instead of spending the back-off on every remaining
# gage. The anonymous CDSS limit is per day, so waiting does not help.
MAX_CONSECUTIVE_THROTTLES = int(os.environ.get("STREAMFLOW_MAX_THROTTLED", "3"))

# Secrets. CDSS works without a key, but a key RAISES its rate limits — required in
# practice for a full DWR pull (a keyless full-history burst trips a 403 IP throttle).
# Resolution order: $CDSS_API_KEY, else a git-ignored ``dwr_api.json`` (pipeline root,
# then repo root) holding ``{"CDSS_API_KEY": "..."}``.
CDSS_API_KEY = _core.load_cdss_api_key(PROJECT_DIR)
# USGS Water Data OGC API: no key needed. An optional key (free, from
# api.waterdata.usgs.gov) raises the rate limit for full-state pulls; it is sent
# only to USGS, in the X-Api-Key header (see fetch._usgs_session).
USGS_API_KEY = os.environ.get("USGS_API_KEY", "").strip()


def outputs_for(tier: str) -> tuple[Path, Path]:
    """``(data CSV, provenance CSV)`` for a refresh tier (#76).

    The monthly ``active`` refresh keeps the original names (``streamflow.csv``,
    ``provenance.csv``); the one-off ``discontinued`` extract and an ``all`` pull
    get their own files, so neither overwrites the monthly deliverable."""
    if tier == "active":
        return CANONICAL_CSV, PROVENANCE_CSV
    return PROCESSED / f"streamflow-{tier}.csv", PROCESSED / f"provenance-{tier}.csv"


def load_sources_config() -> dict:
    """Read ``data/lookups/sources.yaml`` (endpoints + per-source params)."""
    return _core.read_sources_yaml(SOURCES_YAML)


def get_sources() -> dict:
    """Instantiate the registered Source objects keyed by slug.

    Imported lazily to avoid a circular import (sources.py imports config).
    """
    from streamflow.sources import UsgsNwis, DwrCdss

    return {s.name: s for s in (UsgsNwis(), DwrCdss())}
