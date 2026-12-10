"""Downloader: the only code that writes to ``data/original/``.

- Each request is paged: page 1's ``PageCount`` says how many ``pageSize`` pages
  follow; each page is saved as its own file, and its URL is recorded in
  ``_urls.json`` beside it for ``provenance.csv``.
- HTTP 404 means zero records (DWR convention); 403 (throttle or the anonymous
  daily limit) and 429/503 are retried with back-off, then logged.
- The USGS cross-walk (#155) is ``fetch_usgs``: about 210 batched requests to the
  USGS Water Data OGC API, saved under ``data/original/usgs_gw_sites/<vintage>/``
  with the same ``_urls.json`` index, through a plain session that sends the
  optional ``USGS_API_KEY`` to USGS only.
- Errors are durable, not fatal: a failure goes to ``data/audit/fetch_errors.json``
  and the run continues. An existing page is not fetched again, so an interrupted
  ``--mode history`` resumes with ``--no-fresh``.
- Circuit breaker: after ``config.MAX_CONSECUTIVE_THROTTLES`` requests in a row
  fail on a throttle, the rest are not requested; one ``skipped_after_throttle``
  entry lists them, and the run is partial (#155: on 2026-12-10 the per-well
  history hit DWR's keyed call limit after about 1,170 wells and would otherwise
  have retried each of the ~6,100 remaining wells against a spent limit).
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core.provenance import sha256_file

from groundwater import config, sources, usgs
from groundwater.sources import Artifact


def session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,),
                                   cdss_api_key=config.CDSS_API_KEY)


def _get_json(sess, url: str):
    """GET → parsed JSON, or ``None`` for 404 (zero records)."""
    resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT, retry_codes=(429, 403, 503))
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    payload = resp.json()
    if isinstance(payload, str):   # DWR answers some errors with a JSON string
        raise RuntimeError(f"DWR error: {payload}")  # noqa: TRY004
    return payload


def _record_url(path: Path, url: str) -> None:
    index = path.parent / "_urls.json"
    urls = json.loads(index.read_text()) if index.exists() else {}
    urls[path.name] = url
    index.write_text(json.dumps(urls, indent=1, sort_keys=True))


def fetch_artifact(sess, art: Artifact, *, force: bool = False) -> list[Path]:
    """Fetch every page of one request. Returns the saved paths ([] = no records)."""
    first = art.page_path(1)
    first.parent.mkdir(parents=True, exist_ok=True)
    if first.exists() and not force:
        payload = json.loads(first.read_text())
    else:
        payload = _get_json(sess, art.url)
        if payload is None:
            return []
        first.write_text(json.dumps(payload))
        _record_url(first, art.url)
    paths = [first]
    for page in range(2, int(payload.get("PageCount") or 1) + 1):
        path = art.page_path(page)
        if not path.exists() or force:
            page_url = sources.url(art.table, art.params, page_index=page)
            data = _get_json(sess, page_url)
            if data is None:
                break
            path.write_text(json.dumps(data))
            _record_url(path, page_url)
        paths.append(path)
    return paths


def is_throttle(err: Exception) -> bool:
    """A throttle that outlasted the retries: the core retry helper's ``RateLimited``
    (DWR's 403 daily limit, 429), or an HTTP error carrying 403 / 429."""
    if isinstance(err, _corefetch.RateLimited):
        return True
    code = getattr(getattr(err, "response", None), "status_code", None)
    return code in (403, 429)


def fetch_all(arts: list[Artifact], *, force: bool = False, log=print,
              sess=None) -> list[Path]:
    """Fetch ``arts``; append to the sha256 manifest and the error log. Returns paths.

    After ``config.MAX_CONSECUTIVE_THROTTLES`` throttled requests in a row the rest
    are skipped (one ``skipped_after_throttle`` error entry lists their keys); a
    re-run with ``--no-fresh`` resumes, since saved pages are not fetched again."""
    sess = sess or session()
    saved: list[Path] = []
    errors: list[dict] = []
    throttled = 0
    for i, art in enumerate(arts, 1):
        if throttled >= config.MAX_CONSECUTIVE_THROTTLES:
            rest = arts[i - 1:]
            errors.append({"source": art.source, "url": None,
                           "error": f"skipped_after_throttle: {len(rest)} request(s) not "
                                    f"made after {throttled} consecutive throttled requests "
                                    "(DWR's daily limit; re-run with --no-fresh and the same "
                                    "--vintage once it resets)",
                           "skipped": [f"{a.table}/{a.key}" for a in rest],
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ throttled {throttled} times in a row: skipping the remaining "
                f"{len(rest)} request(s); resume with --no-fresh --vintage {art.vintage}")
            break
        try:
            paths = fetch_artifact(sess, art, force=force)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "url": art.url,
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ {art.table} {art.key}: {type(err).__name__}: {err}")
            throttled = throttled + 1 if is_throttle(err) else 0
            continue
        throttled = 0
        saved += paths
        if len(arts) <= 30 or i % 500 == 0:
            log(f"  → {art.table} {art.key}: {len(paths)} page(s)  [{i}/{len(arts)}]")
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    manifest.update({str(p.relative_to(config.ORIGINAL)): sha256_file(p) for p in saved})
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    _append_errors(errors)
    return saved


def usgs_session():
    """A plain (uncached) session for the USGS OGC API. The optional key goes in the
    ``X-Api-Key`` header; ``fetch_usgs`` refuses any URL off the USGS host, so the
    key never reaches another host or a URL."""
    import requests

    sess = requests.Session()
    sess.headers.update({"User-Agent": config.USER_AGENT})
    if config.USGS_API_KEY:
        sess.headers["X-Api-Key"] = config.USGS_API_KEY
    return sess


def _append_errors(errors: list[dict]) -> None:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    err_path = config.AUDIT / "fetch_errors.json"
    old = json.loads(err_path.read_text()) if err_path.exists() else []
    err_path.write_text(json.dumps(old + errors, indent=2))


def fetch_usgs(vintage: str, ids: list[str], *, force: bool = False, sess=None,
               log=print) -> list[Path]:
    """The USGS cross-walk requests for ``ids`` (USGS site numbers). A saved batch is
    not fetched again. A response with a ``next`` page is an error, never saved
    truncated. Returns the saved paths."""
    from urllib.parse import urlparse

    sess = sess or usgs_session()
    folder = config.ORIGINAL / usgs.SOURCE / vintage
    folder.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    errors: list[dict] = []
    plan = usgs.discover(ids)
    for name, url in plan:
        path = folder / name
        try:
            if urlparse(url).hostname != usgs.HOST:
                raise ValueError(f"not a USGS URL: {url}")
            if force or not path.exists():
                resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                                 timeout=config.REQUEST_TIMEOUT,
                                                 retry_codes=(429, 500, 502, 503, 504))
                resp.raise_for_status()
                payload = resp.json()
                if any(lk.get("rel") == "next" for lk in payload.get("links", []) or []):
                    raise RuntimeError("more than one page; lower usgs.BATCH")
                path.write_text(json.dumps(payload))
                _record_url(path, url)
                time.sleep(config.RATE_LIMIT_SECONDS)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": usgs.SOURCE, "url": url,
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ usgs {name}: {type(err).__name__}: {err}")
            continue
        saved.append(path)
    log(f"  → usgs cross-walk: {len(saved)}/{len(plan)} request(s) for {len(ids):,} site ids")
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    manifest.update({str(p.relative_to(config.ORIGINAL)): sha256_file(p) for p in saved})
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    _append_errors(errors)
    return saved
