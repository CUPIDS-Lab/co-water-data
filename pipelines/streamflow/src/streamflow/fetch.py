"""Idempotent downloader: walk every Source.discover(), GET, save, hash.

Writes are the *only* path into ``data/original/`` (immutable thereafter). Uses
``requests-cache`` for HTTP-layer idempotence and ``tenacity`` for retries on
*transient* failures (connection/timeout), with a polite rate-limit and a
descriptive User-Agent.

**Errors are durable, not fatal.** Two behaviors make this essential:

- **CDSS returns HTTP 404 for a query that matches zero records** — the body
  literally says "returns zero records from CDSS." A 404 therefore means *no data
  for this query*, not a broken pipeline; we skip it, we don't crash. (USGS
  instead returns HTTP 200 with an empty ``timeSeries`` list, which the parser
  turns into an empty frame — also a non-error no-data outcome.)
- A single bad artifact (a gage with no series, a 5xx) must not abort the whole
  retrieval. Each failure is logged to ``data/audit/fetch_errors.json`` and the
  run continues.

CDSS surface-water daily fits one ``pageSize`` page. The USGS Water Data OGC API
(vintage ``ogcapi``, replacing the WaterServices ``dv`` service decommissioned
2027-02-22, #74) caps a page at 50,000 rows, so gages with records back to the
1880s span two pages: ``collect_ogc_pages`` follows the ``links[rel=next]``
cursor and saves the merged series as one raw file. This module performs network I/O only when a notebook/CLI calls it —
never on import.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from streamflow import config, provenance
from streamflow.sources import Artifact

from co_pipeline_core import fetch as _corefetch


def _session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,),
                                   cdss_api_key=config.CDSS_API_KEY)


# USGS Water Data OGC API (vintage ``ogcapi``) ─────────────────────────────────
OGC_RETRY_CODES = (429, 500, 502, 503, 504)


def _is_ogc(art: Artifact) -> bool:
    return art.source == "usgs_nwis" and art.vintage == "ogcapi"


def _usgs_session():
    """A plain (uncached) session for the USGS OGC API.

    Uncached because a full period of record can be ~10 MB per page and the
    reservoir pipeline found ``requests-cache`` returning empty bodies for large
    paginated responses; the saved raw file already makes re-runs idempotent.
    The optional ``USGS_API_KEY`` goes in the ``X-Api-Key`` header, so it never
    lands in a URL, the provenance CSV, or an error log, and the session is only
    used for USGS URLs, so the key never reaches another host.
    """
    import requests

    sess = requests.Session()
    sess.headers.update({"User-Agent": config.USER_AGENT})
    if config.USGS_API_KEY:
        sess.headers["X-Api-Key"] = config.USGS_API_KEY
    return sess


def _next_link(payload: dict) -> str | None:
    for link in payload.get("links", []) or []:
        if link.get("rel") == "next" and link.get("href"):
            return link["href"]
    return None


def _ogc_get(sess, url: str):
    return _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT,
                                     retry_codes=OGC_RETRY_CODES)


def collect_ogc_pages(sess, first_url: str, *, max_pages: int = 1000) -> dict | None:
    """Walk an OGC API Features ``links[rel=next]`` cursor; return one merged
    FeatureCollection, or ``None`` if the first page is HTTP 404.

    A failed page raises: a series must never be saved silently truncated (the
    caller logs the artifact as an error and writes nothing). The ``next`` href is
    followed verbatim (it can name a newer ``/ogcapi/vN`` path) but must stay on
    the same host, so the API key header is never sent elsewhere.
    """
    from urllib.parse import urlparse

    host = urlparse(first_url).netloc
    resp = _ogc_get(sess, first_url)
    if resp.status_code == 404:
        return None  # unknown location/series: no data, as with CDSS
    resp.raise_for_status()
    payload = resp.json()
    features = list(payload.get("features", []) or [])
    nxt, pages = _next_link(payload), 1
    while nxt:
        if urlparse(nxt).netloc != host:
            raise RuntimeError(f"pagination left {host}: {nxt}")
        if pages >= max_pages:
            raise RuntimeError(f"more than {max_pages} pages for {first_url}")
        time.sleep(config.RATE_LIMIT_SECONDS)
        resp = _ogc_get(sess, nxt)
        resp.raise_for_status()
        page = resp.json()
        rows = page.get("features", []) or []
        if not rows:
            break
        features.extend(rows)
        nxt, pages = _next_link(page), pages + 1
    return {"type": "FeatureCollection", "numberReturned": len(features),
            "pages": pages, "features": features}


def fetch_artifact(sess, art: Artifact, *, force: bool = False, usgs_sess=None) -> Path | None:
    """Download one artifact. Returns its path, or ``None`` when the source
    reports zero records (HTTP 404) — a non-error 'no data' outcome.

    USGS OGC artifacts walk every page and save them as one file; an empty
    ``features`` list is saved as-is (the parser turns it into an empty frame)."""
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    if art.local_path.exists() and not force:
        return art.local_path
    if _is_ogc(art):
        merged = collect_ogc_pages(usgs_sess or _usgs_session(), art.url)
        if merged is None:
            return None
        art.local_path.write_text(json.dumps(merged))
        time.sleep(config.RATE_LIMIT_SECONDS)
        return art.local_path
    resp = _corefetch.get_with_retry(sess, art.url, max_retries=config.MAX_RETRIES, timeout=config.REQUEST_TIMEOUT, retry_codes=(429, 403, 503))
    if resp.status_code == 404:
        return None  # zero records — not an error (CDSS convention)
    resp.raise_for_status()  # other 4xx/5xx are real failures (caught by fetch_all)
    art.local_path.write_bytes(resp.content)
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    return art.local_path




def _progress_message(ev: dict) -> str:
    """Render one progress event as a human line (pure; unit-tested)."""
    ph = ev.get("phase")
    if ph == "start":
        srcs = ", ".join(ev["sources"])
        return f"⏳ fetching ~{ev['total']} series from {len(ev['sources'])} source(s): {srcs}"
    if ph == "source":
        return f"  → {ev['source']}: {ev['count']} series"
    if ph == "tick":
        pct = 100 * ev["done"] // max(1, ev["total"])
        site = ev.get("site") or ""
        return (f"    {ev['done']}/{ev['total']} ({pct}%) · {ev['fetched']} ok · "
                f"{ev['no_data']} no-data · {ev['errors']} err  {site}").rstrip()
    if ph == "done":
        return (f"✓ fetched {ev['fetched']} · {ev['no_data']} no-data · "
                f"{ev['errors']} errors (see data/audit/fetch_errors.json)")
    return ""


def _make_emitter(progress):
    """Throttled printer over this pipeline's _progress_message (shared)."""
    return _corefetch.make_emitter(progress, _progress_message)


def _is_throttle(err: Exception) -> bool:
    """A throttle that outlasted the retries: CDSS 403 / USGS 429 (raised by the
    core retry helper as ``RateLimited``) or an HTTP error carrying those codes."""
    if isinstance(err, _corefetch.RateLimited):
        return True
    code = getattr(getattr(err, "response", None), "status_code", None)
    return code in (403, 429)


def fetch_all(*, sources: list[str] | None = None, sites: set[str] | None = None,
              force: bool = False, progress=True, tier: str = "active",
              since: _dt.date | None = None,
              divisions: set[str] | None = None) -> list[Artifact]:
    """Discover + download every artifact; refresh the sha256 manifest.

    Never raises on a single bad artifact: a 404 (no data) is skipped silently,
    any other error is logged to ``data/audit/fetch_errors.json`` and the run
    continues. Returns the list of artifacts that actually produced a file.

    ``sites`` restricts to a subset of ``site_id`` values — the sampling hook for
    a fast end-to-end run over a handful of gages. ``tier`` picks the refresh tier
    when no ``sites`` are given (``active`` by default; see ``Source.discover``).
    ``since`` pulls a recent window instead of the full period of record, and
    ``divisions`` keeps the DWR stations in those water divisions (#128).
    ``progress`` reports how far along the run is; pass ``False`` to silence or a
    callable for raw events.

    Circuit breaker: after ``config.MAX_CONSECUTIVE_THROTTLES`` artifacts in a row
    from one source fail on a throttle, the rest of that source is skipped and
    logged as one error entry (``skipped_after_throttle``). A re-run with
    ``--no-fresh`` resumes, because saved files are not fetched again.
    """
    sess = _session()
    usgs_sess = _usgs_session()
    registry = config.get_sources()
    emit = _make_emitter(progress)

    # discover() is cheap (builds URLs, no I/O) — materialize it so we have a
    # denominator for "X/Y" without it being a hard promise about timing.
    plan = [(slug, src, list(src.discover(sites=sites, tier=tier, since=since,
                                               divisions=divisions)))
            for slug, src in registry.items()
            if not sources or slug in sources]
    total = sum(len(arts) for _, _, arts in plan)
    emit({"phase": "start", "total": total, "sources": [s for s, _, _ in plan]})

    fetched: list[Artifact] = []
    manifest: dict[str, str] = {}
    errors: list[dict] = []
    no_data = 0
    done = 0

    for slug, src, arts in plan:
        emit({"phase": "source", "source": slug, "count": len(arts)})
        throttled = 0
        for i, art in enumerate(arts):
            if throttled >= config.MAX_CONSECUTIVE_THROTTLES:
                skipped = len(arts) - i
                errors.append({"source": slug, "url": None,
                               "error": f"skipped_after_throttle: {skipped} artifact(s) not "
                                        f"requested after {throttled} consecutive throttled "
                                        "requests (set an API key, or re-run with --no-fresh "
                                        "once the limit resets)",
                               "skipped": [a.metadata.get("site_id") for a in arts[i:]],
                               "at": _dt.datetime.utcnow().isoformat() + "Z"})
                done += skipped
                break
            emit({"phase": "tick", "done": done, "total": total, "fetched": len(fetched),
                  "no_data": no_data, "errors": len(errors),
                  "site": art.metadata.get("site_name")})
            try:
                path = fetch_artifact(sess, art, force=force, usgs_sess=usgs_sess)
            except Exception as err:  # durable, not fatal
                errors.append({"source": slug, "url": art.url,
                               "error": f"{type(err).__name__}: {err}",
                               "at": _dt.datetime.utcnow().isoformat() + "Z"})
                throttled = throttled + 1 if _is_throttle(err) else 0
                path = None
            else:
                throttled = 0
                if path is None:
                    no_data += 1
                else:
                    manifest[str(path.relative_to(config.ORIGINAL))] = provenance.sha256_file(path)
                    fetched.append(art)
            done += 1

    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2))
    emit({"phase": "done", "fetched": len(fetched), "no_data": no_data, "errors": len(errors)})
    return fetched
