"""Downloader: the only code that writes to ``data/original/``.

- DWR REST is partitioned by the receipt's first character and paged within it.
  Page 1's ``PageCount`` says how many ``pageSize``-row pages follow; each page is
  saved as its own file.
- HTTP 404 means zero records (DWR convention); 403 is the anonymous daily limit
  (or a throttle) and is retried with back-off, then logged.
- Errors are durable, not fatal: a failure goes to ``data/audit/fetch_errors.json``
  and the run continues with the next prefix.
- The requests cache only ever sees the person-free URLs built in
  :mod:`well_permits.sources`.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core.provenance import sha256_file

from well_permits import config, sources
from well_permits.sources import Artifact


def session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,),
                                   cdss_api_key=config.CDSS_API_KEY)


def _get(sess, url: str):
    resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT, retry_codes=(429, 403, 503))
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    return resp


def _check_json(resp) -> object:
    """DWR answers some errors with a 200 and a JSON *string* (e.g. the daily limit)."""
    payload = resp.json()
    if isinstance(payload, str):
        raise RuntimeError(f"DWR error: {payload}")  # noqa: TRY004
    return payload


def pages_needed(payload: dict, page_size: int) -> int:
    """How many pages a partition has, from page 1 of a ``pageSize``-row query.
    DWR's ``PageCount`` is the page count for the requested page size."""
    return int(payload.get("PageCount") or 1) if page_size else 1


def fetch_rest(sess, art: Artifact, *, force: bool = False) -> list[Path]:
    """Fetch every page of one receipt prefix. Returns the saved paths."""
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    prefix = art.metadata["prefix"]
    if art.local_path.exists() and not force:
        payload = json.loads(art.local_path.read_text())
    else:
        resp = _get(sess, art.url)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = _check_json(resp)
        art.local_path.write_text(json.dumps(payload))
    page_size = config.load_sources_config()[art.source]["page_size"]
    n_pages = pages_needed(payload, page_size)
    paths = [art.local_path]
    for page in range(2, n_pages + 1):
        path = sources.page_path(art.source, art.vintage, prefix, page)
        if not path.exists() or force:
            resp = _get(sess, sources.rest_url(art.source, prefix=prefix, page_index=page))
            if resp.status_code == 404:
                break
            resp.raise_for_status()
            path.write_text(json.dumps(_check_json(resp)))
        paths.append(path)
    return paths


def fetch_socrata(sess, art: Artifact, *, force: bool = False) -> list[Path]:
    """Fetch the Socrata dataset, paging by ``$offset`` until a short page."""
    limit = config.load_sources_config()[art.source]["page_size"]
    paths, offset, page = [], 0, 1
    while True:
        path = art.local_path.with_name(f"p{page:03d}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not force:
            rows = json.loads(path.read_text())
        else:
            resp = _get(sess, sources.socrata_url(art.source, offset=offset))
            resp.raise_for_status()
            rows = resp.json()
            path.write_text(json.dumps(rows))
        paths.append(path)
        if len(rows) < limit:
            return paths
        offset += limit
        page += 1


def fetch_counts(sess=None, *, vintage: str | None = None) -> dict:
    """Per-division permit counts from REST and from the Socrata mirror (cheap: seven
    one-row REST calls and one aggregate Socrata query). Saved under
    ``data/original/counts/<date>/`` for the reconciliation audit."""
    sess = sess or session()
    vintage = vintage or _dt.datetime.now(_dt.UTC).date().isoformat()
    out_dir = config.ORIGINAL / "counts" / vintage
    out_dir.mkdir(parents=True, exist_ok=True)
    rest: dict[str, dict] = {}
    errors = []
    for div in config.load_sources_config()["dwr_wellpermit"]["divisions"]:
        try:
            resp = _get(sess, sources.count_url(div))
            resp.raise_for_status()
            rest[str(div)] = _check_json(resp)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"url": sources.count_url(div), "error": f"{type(err).__name__}: {err}"})
    (out_dir / "dwr_wellpermit_counts.json").write_text(json.dumps(rest, indent=1))
    try:
        resp = _get(sess, sources.socrata_count_url())
        resp.raise_for_status()
        (out_dir / "socrata_wumm_counts.json").write_text(json.dumps(resp.json()))
    except Exception as err:  # noqa: BLE001  (durable, not fatal)
        errors.append({"url": sources.socrata_count_url(), "error": f"{type(err).__name__}: {err}"})
    _log_errors(errors)
    return {"dir": out_dir, "errors": errors}


def _log_errors(errors: list[dict]) -> None:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    path = config.AUDIT / "fetch_errors.json"
    old = json.loads(path.read_text()) if path.exists() else []
    path.write_text(json.dumps(old + errors, indent=2))


def fetch_all(vintage: str, *, sources_: list[str] | None = None,
              prefixes: str | None = None, force: bool = False,
              log=print) -> list[Path]:
    """Fetch every artifact of a snapshot; write the sha256 manifest. Returns paths."""
    sess = session()
    arts = sources.discover(vintage, sources=sources_, prefixes=prefixes)
    saved: list[Path] = []
    errors: list[dict] = []
    for art in arts:
        label = (f"{art.source} receipt {art.metadata['prefix']}*" if "prefix" in art.metadata
                 else art.source)
        try:
            paths = (fetch_socrata(sess, art, force=force) if art.source == "gwc_final_permits"
                     else fetch_rest(sess, art, force=force))
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "url": art.url,
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ {label}: {type(err).__name__}: {err}")
            continue
        log(f"  → {label}: {len(paths)} page(s)")
        saved += paths
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    manifest.update({str(p.relative_to(config.ORIGINAL)): sha256_file(p) for p in saved})
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    _log_errors(errors)
    return saved

