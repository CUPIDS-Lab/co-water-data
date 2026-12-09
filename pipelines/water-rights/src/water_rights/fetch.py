"""Downloader: walk each partition's pages, minimize, save, hash.

The only path into ``data/original/``. For each artifact (endpoint × partition)
it GETs page 1, reads ``PageCount`` and walks ``pageIndex`` to the end. Each page
is passed through :func:`water_rights.privacy.minimize_payload` **before** it is
written (``docs/governance/GOVERNANCE.md`` → *Personal information in public
agency records*, #93): fields outside the requested ``fields=`` list are dropped,
and well names are removed and well coordinates rounded to 0.01°. The saved page
is therefore the minimized response, and its SHA-256 is what ``provenance.csv``
records. Unlike the sibling pipelines this uses a plain session with **no
requests-cache on disk**, so an unminimized response never persists.

CDSS conventions (``docs/survey-notes.md``):

- **404 = zero records** for the query (not an error).
- **403 = the daily call/row limit is used up.** It does not clear until the
  daily reset, so the run stops requesting at once (:class:`DailyLimitExceeded`)
  instead of burning calls on retries; what was fetched is kept.
- 429 / 5xx and connection errors are retried with backoff (``co_pipeline_core``).

The optional ``CDSS_API_KEY`` is sent in the ``Token`` header, only to
``dwr.state.co.us`` (the same rule ``co_pipeline_core.fetch.make_session`` applies
since #108; that helper is not used here because it always keeps a disk cache).
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path
from urllib.parse import urlparse

from co_pipeline_core import fetch as _corefetch

from water_rights import config, privacy, provenance
from water_rights.sources import Artifact

CDSS_HOST = _corefetch.CDSS_HOST
RETRY_CODES = (429, 500, 502, 503)


class DailyLimitExceeded(RuntimeError):
    """CDSS answered 403: the daily call or row allowance is used up."""


def _session(api_key: str | None = None):
    """A plain ``requests`` session (no on-disk cache) with the generic User-Agent
    and, when a key is configured, the ``Token`` header for the CDSS host only."""
    import requests
    from requests.auth import AuthBase

    key = config.CDSS_API_KEY if api_key is None else api_key

    class _Session(requests.Session):
        def rebuild_auth(self, prepared, response):   # a redirect keeps headers:
            super().rebuild_auth(prepared, response)  # drop the key if it leaves the host
            if urlparse(prepared.url).hostname != CDSS_HOST:
                prepared.headers.pop("Token", None)

    class _CdssToken(AuthBase):
        def __call__(self, r):
            if urlparse(r.url).hostname == CDSS_HOST:
                r.headers["Token"] = key
            return r

    sess = _Session()
    sess.headers.update({"User-Agent": config.USER_AGENT})
    if key:
        sess.auth = _CdssToken()
    return sess


def _get(sess, url: str):
    resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT, retry_codes=RETRY_CODES)
    if resp.status_code == 403:
        raise DailyLimitExceeded(f"HTTP 403 from CDSS (daily limit): {resp.text[:200]}")
    return resp


def fetch_artifact(sess, art: Artifact, fields: list[str], *, force: bool = False,
                   sleep: float | None = None) -> list[Path]:
    """Download every page of one artifact. Returns the saved page paths; ``[]``
    when CDSS reports zero records (HTTP 404)."""
    pause = config.RATE_LIMIT_SECONDS if sleep is None else sleep
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    existing = art.pages_on_disk()
    if existing and not force:
        return existing
    saved: list[Path] = []
    page, page_count = 1, 1
    while page <= page_count:
        resp = _get(sess, art.page_url(page))
        if resp.status_code == 404:
            return saved   # zero records (or a page past the end)
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict) or "ResultList" not in payload:
            raise ValueError(f"unexpected CDSS response for {art.page_url(page)}: "
                             f"{str(payload)[:200]}")
        page_count = int(payload.get("PageCount") or 1)
        path = art.page_path(page)
        path.write_text(json.dumps(privacy.minimize_payload(payload, fields),
                                   separators=(",", ":")))
        saved.append(path)
        page += 1
        if pause:
            time.sleep(pause)
    return saved


def _progress_message(ev: dict) -> str:
    """Render one progress event as a human line (pure; unit-tested)."""
    ph = ev.get("phase")
    if ph == "start":
        return (f"⏳ fetching {ev['total']} partition(s) from {len(ev['sources'])} "
                f"endpoint(s): {', '.join(ev['sources'])}")
    if ph == "source":
        return f"  → {ev['source']}: {ev['count']} partition(s)"
    if ph == "tick":
        pct = 100 * ev["done"] // max(1, ev["total"])
        return (f"    {ev['done']}/{ev['total']} ({pct}%) · {ev['pages']} page(s) · "
                f"{ev['errors']} err  {ev.get('partition') or ''}").rstrip()
    if ph == "done":
        return (f"✓ fetched {ev['pages']} page(s) · {ev['no_data']} empty partition(s) · "
                f"{ev['errors']} error(s) (see data/audit/fetch_errors.json)")
    return ""


def _make_emitter(progress):
    return _corefetch.make_emitter(progress, _progress_message)


def fetch_all(*, sources: list[str] | None = None, divisions: list[int] | None = None,
              water_districts: list[int] | None = None, vintage: str | None = None,
              force: bool = False, progress=True, sess=None) -> list[Path]:
    """Fetch every (endpoint × partition); write the manifest and the error log.

    A single failed partition is logged to ``data/audit/fetch_errors.json`` and the
    run continues; a 403 (daily limit) stops the run. Returns the saved page paths.
    """
    sess = sess or _session()
    emit = _make_emitter(progress)
    registry = config.get_sources()
    plan = [(slug, src, list(src.discover(divisions=divisions,
                                          water_districts=water_districts, vintage=vintage)))
            for slug, src in registry.items() if not sources or slug in sources]
    total = sum(len(a) for _, _, a in plan)
    emit({"phase": "start", "total": total, "sources": [s for s, _, _ in plan]})

    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    errors: list[dict] = []
    saved: list[Path] = []
    no_data = done = 0
    stop = False
    for slug, src, arts in plan:
        if stop:
            break
        emit({"phase": "source", "source": slug, "count": len(arts)})
        fields = src.fields()
        for art in arts:
            emit({"phase": "tick", "done": done, "total": total, "pages": len(saved),
                  "errors": len(errors), "partition": art.metadata.get("partition")})
            try:
                pages = fetch_artifact(sess, art, fields, force=force)
            except Exception as err:  # noqa: BLE001 — durable, not fatal (except daily limit)
                errors.append({"source": slug, "url": art.url,
                               "error": f"{type(err).__name__}: {err}",
                               "at": _dt.datetime.now(_dt.UTC).isoformat()})
                pages = art.pages_on_disk()   # keep any pages saved before the failure
                if isinstance(err, DailyLimitExceeded):
                    stop = True
            else:
                if not pages:
                    no_data += 1
            for n, p in enumerate(pages, start=1):
                manifest[str(p.relative_to(config.ORIGINAL))] = {
                    "sha256": provenance.sha256_file(p), "url": art.page_url(n)}
            saved.extend(pages)
            done += 1
            if stop:
                break

    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2))
    emit({"phase": "done", "pages": len(saved), "no_data": no_data, "errors": len(errors)})
    return saved
