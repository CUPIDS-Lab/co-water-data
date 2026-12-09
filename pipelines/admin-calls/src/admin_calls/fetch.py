"""Downloader: walk Source.discover(), GET, save, hash.

Writes are the only path into ``data/original/`` (immutable thereafter). Network
I/O happens only when a notebook / CLI / the daily archive job calls in — never on
import.

DWR REST conventions this module honors (see ``docs/survey-notes.md``):

- **404 means zero records**, not an error. For the active list that would mean no
  call in effect anywhere in Colorado; the fetch returns ``None`` and the archive
  records an empty snapshot.
- **403 means the anonymous daily limit was hit.** It is not retried (a retry only
  spends more of the limit). Two requests a day are far inside the limit.
- **The CDSS API key, when present, goes in the ``Token`` header** and only to
  ``dwr.state.co.us`` — never in the URL, which is recorded in ``provenance.csv``.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from co_pipeline_core import fetch as _corefetch

from admin_calls import config, provenance
from admin_calls.sources import Artifact


def session(*, api_key: str | None = None):
    """The shared core session (``requests-cache``, the pipeline's User-Agent, and the
    ``Token`` header to ``dwr.state.co.us`` only when a key is set, #105/#108).

    The full-history pull uses the cache so a development re-run does not
    re-download 30 MB. The daily archive turns it off (``live_get``): a snapshot
    must be a live answer, never a cached one."""
    key = config.CDSS_API_KEY if api_key is None else api_key
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT,
                                   allowable_codes=(200,), cdss_api_key=key)


def get(sess, url: str):
    """GET with retries on transient failures only (never on the 403 limit)."""
    return _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT,
                                     retry_codes=config.RETRY_CODES)


def live_get(sess, url: str):
    """``get`` with the HTTP cache bypassed (for the daily snapshot)."""
    if hasattr(sess, "cache_disabled"):
        with sess.cache_disabled():
            return get(sess, url)
    return get(sess, url)


def _page_url(url: str, page_index: int) -> str:
    return f"{url}&pageIndex={page_index}"


def fetch_artifact(sess, art: Artifact, *, force: bool = False) -> Path | None:
    """Download one artifact (following ``PageCount`` if the result spans pages).

    Returns its path, or ``None`` when DWR reports zero records (HTTP 404)."""
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    if art.local_path.exists() and not force:
        return art.local_path
    resp = get(sess, art.url)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    art.local_path.write_bytes(resp.content)
    pages = int(json.loads(resp.content).get("PageCount") or 1)
    for i in range(2, pages + 1):
        more = get(sess, _page_url(art.url, i))
        more.raise_for_status()
        art.local_path.with_name(f"{art.local_path.stem}_p{i}.json").write_bytes(more.content)
        time.sleep(config.RATE_LIMIT_SECONDS)
    return art.local_path


def _progress_message(ev: dict) -> str:
    """Render one progress event as a human line (pure; unit-tested)."""
    ph = ev.get("phase")
    if ph == "start":
        return f"⏳ fetching {ev['total']} endpoint(s): {', '.join(ev['sources'])}"
    if ph == "source":
        return f"  → {ev['source']}"
    if ph == "done":
        return (f"✓ fetched {ev['fetched']} · {ev['no_data']} no-data · "
                f"{ev['errors']} errors (see data/audit/fetch_errors.json)")
    return ""


def fetch_all(*, sources: list[str] | None = None, force: bool = False,
              progress=True) -> list[Artifact]:
    """Download every registered endpoint; refresh the sha256 manifest.

    Never raises on a single bad artifact: a 404 is counted as no-data, any other
    error is logged to ``data/audit/fetch_errors.json`` and the run continues."""
    sess = session()
    emit = _corefetch.make_emitter(progress, _progress_message)
    plan = [(slug, src) for slug, src in config.get_sources().items()
            if not sources or slug in sources]
    emit({"phase": "start", "total": len(plan), "sources": [s for s, _ in plan]})

    fetched: list[Artifact] = []
    manifest: dict[str, str] = {}
    errors: list[dict] = []
    no_data = 0
    for slug, src in plan:
        emit({"phase": "source", "source": slug})
        for art in src.discover():
            try:
                path = fetch_artifact(sess, art, force=force)
            except Exception as err:  # noqa: BLE001  # durable, not fatal
                errors.append({"source": slug, "url": art.url,
                               "error": f"{type(err).__name__}: {err}",
                               "at": _dt.datetime.now(_dt.UTC).isoformat()})
                continue
            if path is None:
                no_data += 1
                continue
            for p in sorted(path.parent.glob(f"{path.stem}*.json")):
                manifest[str(p.relative_to(config.ORIGINAL))] = provenance.sha256_file(p)
            fetched.append(art)
        time.sleep(config.RATE_LIMIT_SECONDS)

    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2))
    emit({"phase": "done", "fetched": len(fetched), "no_data": no_data, "errors": len(errors)})
    return fetched
