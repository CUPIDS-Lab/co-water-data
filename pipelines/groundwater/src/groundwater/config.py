"""Paths, HTTP defaults and the CDSS key loader.

Endpoints and paging live in ``data/lookups/sources.yaml``; the column lists sent as
``fields=`` live in :mod:`groundwater.sources`, where a test checks them against the
personal-information rule. The CDSS API key is optional and never committed.
"""
from __future__ import annotations

import os
from pathlib import Path

from co_pipeline_core import config as _core

PKG_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent           # pipelines/groundwater/
DATA = PROJECT_DIR / "data"
ORIGINAL = DATA / "original"
PROCESSED = DATA / "processed"
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"
SOURCES_YAML = LOOKUPS / "sources.yaml"

WELLS_CSV = PROCESSED / "wells.csv"
LEVELS_CSV = PROCESSED / "water-levels.csv"
LOG_WELLS_CSV = PROCESSED / "geophysical-log-wells.csv"
PICKS_CSV = PROCESSED / "geophysical-log-picks.csv"
USGS_XWALK_CSV = PROCESSED / "usgs-crosswalk.csv"
PROVENANCE_CSV = PROCESSED / "provenance.csv"
MANIFEST = ORIGINAL / "manifest.json"

USER_AGENT = _core.user_agent("groundwater")
REQUEST_TIMEOUT = 300
RATE_LIMIT_SECONDS = float(os.environ.get("GROUNDWATER_RATE_LIMIT", "0.5"))
MAX_RETRIES = int(os.environ.get("GROUNDWATER_MAX_RETRIES", "5"))
# Circuit breaker: after this many requests in a row fail on a throttle (DWR's 403
# "Exceeded Call Limit" / "Exceeded Daily Data Limit", after the retries), the rest
# of the run's requests are skipped and logged as one ``skipped_after_throttle``
# entry. A daily limit does not reset within a run, so asking on only wastes calls.
MAX_CONSECUTIVE_THROTTLES = int(os.environ.get("GROUNDWATER_MAX_THROTTLED", "3"))

# Optional for the monthly run (about 20 calls). The full per-well history is about
# 23,000 calls, beyond the anonymous 1,000 a day: set the key for --mode history.
CDSS_API_KEY = _core.load_cdss_api_key(PROJECT_DIR)
# USGS Water Data OGC API (the cross-walk, #155): no key needed for its ~210 calls;
# an optional key raises the rate limit. Sent only to USGS, in the X-Api-Key header.
USGS_API_KEY = os.environ.get("USGS_API_KEY", "").strip()


def load_sources_config() -> dict:
    return _core.read_sources_yaml(SOURCES_YAML)
