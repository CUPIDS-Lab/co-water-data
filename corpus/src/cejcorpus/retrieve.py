"""Retrieval clients: Media Cloud, GDELT, sitemaps, Wayback CDX, library exports (nb-02).

Every client is a stub behind the ingest gate: retrieval is how article text enters
the project, and that waits on the blocking governance items (#32-#36, #83). Library
databases (Nexis Uni, NewsBank, ProQuest, Factiva) are manual-export only and never
scraped (``docs/governance/contributed-data-intake.md``).

``canonical_url`` is pure and works today: it is the dedupe key across sources.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import config as _config
from . import stub

TRACKING_PARAMS = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "cmpid")


def canonical_url(url: str) -> str:
    """Normalize a URL for deduplication.

    Lowercases scheme and host, drops ``www.``, default ports, fragments, tracking
    parameters, and a trailing slash; sorts the remaining query parameters.
    """
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    host = host.removeprefix("www.")
    port = parts.port
    if port and not ((parts.scheme == "http" and port == 80)
                     or (parts.scheme == "https" and port == 443)):
        host = f"{host}:{port}"
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith(TRACKING_PARAMS))
    path = parts.path.rstrip("/") or ""
    return urlunsplit(("https" if parts.scheme in ("http", "https", "") else parts.scheme,
                       host, path, urlencode(query), ""))


# === STUB:MANUAL-RETRIEVAL ===  register M4: Media Cloud query parameters per run.

def media_cloud_search(query: dict, *, cfg: _config.Config | None = None) -> list[dict]:
    """Search Media Cloud for candidate article URLs. Stub (M4; ingest gate)."""
    _config.ingest_gate(cfg, "retrieve.media_cloud_search")
    _config.require_stage(cfg, "retrieve")
    raise stub("M4", "Media Cloud client not built")


def gdelt_search(query: dict, *, cfg: _config.Config | None = None) -> list[dict]:
    """Search the GDELT DOC 2.0 API (recent ~3 months only). Stub (ingest gate)."""
    _config.ingest_gate(cfg, "retrieve.gdelt_search")
    raise stub("M4", "GDELT client not built")


def sitemap_urls(outlet: dict, *, cfg: _config.Config | None = None) -> list[str]:
    """Enumerate an outlet's article URLs from its sitemap (trafilatura). Stub."""
    _config.ingest_gate(cfg, "retrieve.sitemap_urls")
    raise stub("M2", "sitemap enumeration not built")


def wayback_cdx(domain: str, *, cfg: _config.Config | None = None) -> list[dict]:
    """List captured URLs for a domain from the Wayback CDX API. Stub (ingest gate)."""
    _config.ingest_gate(cfg, "retrieve.wayback_cdx")
    raise stub("M4", "Wayback CDX client not built")


# === STUB:MANUAL-RETRIEVAL ===  register M5: licensed-database exports are manual only.

def ingest_library_export(path: Path | str, *, cfg: _config.Config | None = None) -> list[dict]:
    """Ingest a manual library-database export (rows flagged ``links_unavailable``).

    Stub (M5; ingest gate). Exports are restricted tier and never committed.
    """
    _config.ingest_gate(cfg, "retrieve.ingest_library_export")
    raise stub("M5", "library-export ingest not built")
