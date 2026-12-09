"""Link-rot defense: Wayback Save-Page-Now and CDX lookups (nb-06; methodology 4.4).

The network calls are stubs: they run on cited URLs pulled from articles, so they wait
for the ingest gate. ``raw_memento_url`` and ``wayback_timestamp`` are pure helpers.
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime

from . import config as _config
from . import stub

WAYBACK = "https://web.archive.org/web"


def wayback_timestamp(when: date | datetime | str) -> str:
    """Format a date as a 14-digit Wayback timestamp (``YYYYMMDDhhmmss``)."""
    if isinstance(when, str):
        digits = re.sub(r"\D", "", when)
        if len(digits) < 8:
            raise ValueError(f"not a date: {when!r}")
        return digits[:14].ljust(14, "0")
    if not isinstance(when, datetime):
        when = datetime(when.year, when.month, when.day, tzinfo=UTC)
    return when.strftime("%Y%m%d%H%M%S")


def raw_memento_url(url: str, when: date | datetime | str) -> str:
    """The ``id_`` raw-memento URL: the original bytes, no Wayback toolbar or rewriting."""
    return f"{WAYBACK}/{wayback_timestamp(when)}id_/{url}"


def save_page_now(url: str, *, cfg: _config.Config | None = None) -> dict:
    """Force a fresh Wayback capture of a cited URL. Stub (ingest gate; rate-limited)."""
    _config.ingest_gate(cfg, "archive.save_page_now")
    raise stub(None, "Save-Page-Now client not built")


def cdx_nearest(url: str, when: date | datetime | str, *, cfg: _config.Config | None = None
                ) -> dict | None:
    """The Wayback snapshot nearest the article's publication date. Stub (ingest gate)."""
    _config.ingest_gate(cfg, "archive.cdx_nearest")
    raise stub(None, "CDX lookup not built")
