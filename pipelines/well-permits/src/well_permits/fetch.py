"""Downloader: the only code that writes to ``data/original/``.

- DWR REST is partitioned by the receipt's first character and paged within it.
  Page 1's ``PageCount`` says how many ``pageSize``-row pages follow; each page is
  saved as its own file.
- HTTP 404 means zero records (DWR convention); 403 is the anonymous daily limit
  (or a throttle) and is retried with back-off, then logged.
- Errors are durable, not fatal: a failure goes to ``data/audit/fetch_errors.json``
  and the run continues with the next prefix.
- The permit action history (#140) is swept by :class:`sources.ActionWindow`
  (division x action name x date range). A window DWR can't answer (HTTP 500, or no
  answer within ``request_timeout``) is cut in half and both halves are fetched, down
  to ``min_window_days``. A 403 that survives the retries is the daily limit: the
  sweep stops, and ``--no-fresh`` resumes from the pages on disk.
- The requests cache only ever sees the person-free URLs built in
  :mod:`well_permits.sources`.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

import requests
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


class WindowTooBig(Exception):
    """DWR could not answer an action window (HTTP 500 or a timeout): split it."""


def _action_page(sess, window: sources.ActionWindow, page: int, timeout: int):
    """One action-history page, or ``None`` for DWR's 404 "zero records". A 500 or a
    timeout raises :class:`WindowTooBig` without retrying: a smaller window is the fix.
    A 403 / 429 / 503 is retried (``MAX_RETRIES``), then raises ``RateLimited``."""
    url = sources.action_url(window, page_index=page)
    try:
        resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                         timeout=timeout, retry_codes=(429, 403, 503))
    except requests.Timeout as err:
        raise WindowTooBig(f"timeout after {timeout}s") from err
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    if resp.status_code == 404:
        return None
    if resp.status_code >= 500:
        raise WindowTooBig(f"HTTP {resp.status_code}")
    resp.raise_for_status()
    return _check_json(resp)


def fetch_action_window(sess, window: sources.ActionWindow, vintage: str, *,
                        timeout: int, force: bool = False) -> list[Path]:
    """Every page of one window, saved as ``<stem>_pNNN.json``. On
    :class:`WindowTooBig` the window's partial pages are deleted before re-raising,
    so a split never leaves overlapping pages behind."""
    first = sources.action_page_path(window, vintage, 1)
    first.parent.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    try:
        if first.exists() and not force:
            payload = json.loads(first.read_text())
        else:
            payload = _action_page(sess, window, 1, timeout)
            if payload is None:
                return []
            first.write_text(json.dumps(payload))
        paths.append(first)
        for page in range(2, pages_needed(payload, 1) + 1):
            path = sources.action_page_path(window, vintage, page)
            if force or not path.exists():
                nxt = _action_page(sess, window, page, timeout)
                if nxt is None:
                    break
                path.write_text(json.dumps(nxt))
            paths.append(path)
    except WindowTooBig:
        for p in paths:
            p.unlink(missing_ok=True)
        raise
    return paths


def fetch_actions(vintage: str, *, sess=None, divisions: list[int] | None = None,
                  force: bool = False, log=print) -> tuple[list[Path], list[dict]]:
    """Sweep the action history for a snapshot. Returns (saved pages, errors)."""
    sess = sess or session()
    cfg = config.load_sources_config()["dwr_permitaction"]
    timeout, min_days = int(cfg.get("request_timeout", 180)), int(cfg["min_window_days"])
    todo = list(reversed(sources.action_windows(vintage, divisions=divisions)))
    saved: list[Path] = []
    errors: list[dict] = []
    splits = 0
    while todo:
        window = todo.pop()
        try:
            saved += fetch_action_window(sess, window, vintage, timeout=timeout, force=force)
        except WindowTooBig as err:
            if window.days <= min_days:
                errors.append({"source": "dwr_permitaction", "url": sources.action_url(window),
                               "error": f"{err} at the minimum window ({window.days} days)",
                               "at": _dt.datetime.now(_dt.UTC).isoformat()})
                continue
            splits += 1
            todo += list(reversed(window.halves()))   # earlier half next
        except _corefetch.RateLimited as err:
            errors.append({"source": "dwr_permitaction", "url": sources.action_url(window),
                           "error": f"daily limit? {err}; sweep stopped, resume with --no-fresh",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
            log(f"  ✗ dwr_permitaction: {err}; stopping the sweep ({len(todo)} window(s) left)")
            break
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": "dwr_permitaction", "url": sources.action_url(window),
                           "error": f"{type(err).__name__}: {err}",
                           "at": _dt.datetime.now(_dt.UTC).isoformat()})
    log(f"  → dwr_permitaction: {len(saved)} page(s), {splits} window split(s), "
        f"{len(errors)} error(s)")
    return saved, errors


def _log_errors(errors: list[dict]) -> None:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    path = config.AUDIT / "fetch_errors.json"
    old = json.loads(path.read_text()) if path.exists() else []
    path.write_text(json.dumps(old + errors, indent=2))


def fetch_all(vintage: str, *, sources_: list[str] | None = None,
              prefixes: str | None = None, divisions: list[int] | None = None,
              force: bool = False, log=print) -> list[Path]:
    """Fetch every artifact of a snapshot; write the sha256 manifest. Returns paths.
    ``divisions`` limits the action-history sweep (the other sources ignore it)."""
    sess = session()
    arts = sources.discover(vintage, sources=sources_, prefixes=prefixes)
    saved: list[Path] = []
    errors: list[dict] = []
    if not sources_ or "dwr_permitaction" in sources_:
        pages, errs = fetch_actions(vintage, sess=sess, divisions=divisions, force=force, log=log)
        saved += pages
        errors += errs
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

