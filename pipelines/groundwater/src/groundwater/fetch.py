"""Downloader: the only code that writes to ``data/original/``.

- Each request is paged: page 1's ``PageCount`` says how many ``pageSize`` pages
  follow; each page is saved as its own file, and its URL is recorded in
  ``_urls.json`` beside it for ``provenance.csv``.
- HTTP 404 means zero records (DWR convention); 403 (throttle or the anonymous
  daily limit) and 429/503 are retried with back-off, then logged.
- Errors are durable, not fatal: a failure goes to ``data/audit/fetch_errors.json``
  and the run continues. An existing page is not fetched again, so an interrupted
  ``--mode history`` resumes with ``--no-fresh``.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core.provenance import sha256_file

from groundwater import config, sources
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


def fetch_all(arts: list[Artifact], *, force: bool = False, log=print) -> list[Path]:
    """Fetch ``arts``; append to the sha256 manifest and the error log. Returns paths."""
    sess = session()
    saved: list[Path] = []
    errors: list[dict] = []
    for i, art in enumerate(arts, 1):
        try:
            paths = fetch_artifact(sess, art, force=force)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "url": art.url,
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ {art.table} {art.key}: {type(err).__name__}: {err}")
            continue
        saved += paths
        if len(arts) <= 30 or i % 500 == 0:
            log(f"  → {art.table} {art.key}: {len(paths)} page(s)  [{i}/{len(arts)}]")
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    manifest.update({str(p.relative_to(config.ORIGINAL)): sha256_file(p) for p in saved})
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    err_path = config.AUDIT / "fetch_errors.json"
    old = json.loads(err_path.read_text()) if err_path.exists() else []
    err_path.write_text(json.dumps(old + errors, indent=2))
    return saved
