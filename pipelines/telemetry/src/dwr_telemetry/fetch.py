"""Downloader: GET each request (and its further pages), save byte-for-byte.

Writes are the only path into ``data/original/``. DWR REST conventions:

- **HTTP 404 means zero records** (a batch of stations with no values in the window): it is
  logged as ``zero records`` and nothing is written.
- **HTTP 403 means the daily limit was hit** (anonymous: 1,000 calls and 600,000 rows
  a day; the body reads ``Error: Exceeded Daily Data Limit``). It will not clear until
  tomorrow, so the fetch stops, logs it, and the pipeline exits 5 (incomplete).
- 429 / 500 / 502 / 503 are retried with backoff, then logged; one failed batch
  never aborts the others.

Personal information (#93): each page passes through ``privacy.minimize_payload``
before it is written (well-type stations lose their name; their coordinates are
rounded to 0.01 degree), and the session keeps **no HTTP cache on disk**, so an
unminimized response never persists.

Each saved page is recorded in ``data/original/manifest.json`` (endpoint, request,
page, rows, bytes, sha256, retrieval time). Network I/O happens only when a
notebook or the CLI calls this.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path
from urllib.parse import urlparse

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core.provenance import sha256_file

from dwr_telemetry import config, privacy
from dwr_telemetry.sources import Request


class LimitReached(RuntimeError):
    """HTTP 403: the CDSS daily call / row limit is spent."""


class ZeroRecords(Exception):
    """HTTP 404: DWR's answer for a query that matches nothing."""


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def session(api_key: str | None = None):
    """A plain ``requests`` session (no on-disk cache: a cached response would keep the
    unminimized well-station rows) with the generic User-Agent and, when a key is configured,
    the ``Token`` header on requests to the CDSS host only (dropped on a redirect that
    leaves it). ``co_pipeline_core.fetch.make_session`` always keeps a disk cache."""
    import requests
    from requests.auth import AuthBase

    key = config.cdss_api_key() if api_key is None else api_key
    host = _corefetch.CDSS_HOST

    class _Session(requests.Session):
        def rebuild_auth(self, prepared, response):
            super().rebuild_auth(prepared, response)
            if urlparse(prepared.url).hostname != host:
                prepared.headers.pop("Token", None)

    class _CdssToken(AuthBase):
        def __call__(self, r):
            if urlparse(r.url).hostname == host:
                r.headers["Token"] = key
            return r

    sess = _Session()
    sess.headers.update({"User-Agent": config.USER_AGENT})
    if key:
        sess.auth = _CdssToken()
    return sess


def check_payload(content: bytes) -> dict:
    """Parse a response body; raise ``ValueError`` unless it is a DWR result page."""
    try:
        doc = json.loads(content)
    except ValueError as err:
        raise ValueError(f"not JSON ({content[:80]!r})") from err
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"unexpected body ({content[:120]!r})")
    return doc


def _get(sess, url: str):
    resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT,
                                     retry_codes=(429, 500, 502, 503))
    if resp.status_code == 403:
        raise LimitReached(f"HTTP 403: {resp.text[:80].strip()} (CDSS daily limit; "
                           "retry tomorrow or set CDSS_API_KEY)")
    if resp.status_code == 404:
        raise ZeroRecords("HTTP 404: zero records")
    resp.raise_for_status()
    time.sleep(config.RATE_LIMIT_SECONDS)
    return resp


def _save(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def record(manifest: dict, req: Request, page: int, path: Path, rows: int, url: str,
           retrieved_at: str, pages: int | None = None) -> None:
    """Add one saved page to the raw manifest (``pages``: the request's page count)."""
    rel = str(path.relative_to(config.ORIGINAL))
    manifest[rel] = {"endpoint": req.endpoint, "request": req.name, "page": page, "url": url,
                     "fields": req.fields, "rows": rows, "retrieved_at": retrieved_at,
                     "bytes": path.stat().st_size, "sha256": sha256_file(path),
                     "license": req.license}
    if pages is not None:
        manifest[rel]["pages"] = pages


def fetch_request(sess, req: Request, manifest: dict, *, force: bool = False) -> int:
    """Download every page of one request. Returns the rows saved.

    A page already on disk (and in the manifest) is reused unless ``force``.
    """
    page, pages, rows = 1, 1, 0
    while page <= pages:
        path = req.page_path(page)
        rel = str(path.relative_to(config.ORIGINAL)) if path.is_relative_to(config.ORIGINAL) else ""
        if path.exists() and not force and rel in manifest and "pages" in manifest[rel]:
            # a resumed hourly run passes thousands of saved pages: no need to read them
            pages, rows, page = int(manifest[rel]["pages"]), rows + int(manifest[rel]["rows"]), page + 1
            continue
        if path.exists() and not force and rel in manifest:
            doc = check_payload(path.read_bytes())
        else:
            url = req.page_url(page)
            resp = _get(sess, url)
            check_payload(resp.content)
            content = privacy.minimize_payload(resp.content)   # before anything is written
            doc = check_payload(content)
            _save(path, content)
            record(manifest, req, page, path, len(doc["ResultList"]), url, _now(),
                   pages=int(doc.get("PageCount") or 1))
        pages = int(doc.get("PageCount") or 1)
        rows += len(doc["ResultList"])
        page += 1
    return rows


def write_manifest(manifest: dict, path: Path | None = None) -> None:
    path = path or config.MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def read_manifest(path: Path | None = None) -> dict:
    path = path or config.MANIFEST
    return json.loads(path.read_text()) if path.exists() else {}


def fetch_all(requests: list[Request], *, force: bool = False, log=print,
              manifest_path: Path | None = None, record_zero: bool = False) -> dict:
    """Download ``requests`` in order; refresh the manifest and ``fetch_log.json``.

    Returns ``{"rows", "zero", "errors", "skipped", "limit_reached", "stopped_at"}``. A
    403 stops the run (the request it stopped at is ``stopped_at``; the rest are listed
    as ``skipped``); any other failure is logged and the rest continue.
    ``manifest_path`` selects another manifest (the hourly tree's); with
    ``record_zero`` a zero-record request is written to it too, so a resumed run
    does not ask again.
    """
    sess = session()
    manifest = read_manifest(manifest_path)
    result = {"rows": 0, "zero": [], "errors": [], "skipped": [], "limit_reached": False,
              "stopped_at": None}
    log(f"      fetching {len(requests)} request(s)")
    for i, req in enumerate(requests):
        if record_zero and f"{req.endpoint}/{req.name}#zero" in manifest:
            result["zero"].append({"endpoint": req.endpoint, "request": req.name, "url": req.url})
            continue                   # answered "zero records" on an earlier run
        try:
            result["rows"] += fetch_request(sess, req, manifest, force=force)
        except ZeroRecords:
            result["zero"].append({"endpoint": req.endpoint, "request": req.name, "url": req.url})
            if record_zero:
                manifest[f"{req.endpoint}/{req.name}#zero"] = {
                    "endpoint": req.endpoint, "request": req.name, "page": 0, "url": req.url,
                    "rows": 0, "zero": True, "retrieved_at": _now()}
        except LimitReached as err:
            result["limit_reached"] = True
            result["errors"].append({"endpoint": req.endpoint, "request": req.name,
                                     "url": req.url, "error": str(err), "at": _now()})
            result["stopped_at"] = req.name
            result["skipped"] = [f"{r.endpoint}/{r.name}" for r in requests[i + 1:]]
            log(f"  ✗ {req.endpoint}/{req.name}: {err}; stopping")
            break
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            result["errors"].append({"endpoint": req.endpoint, "request": req.name,
                                     "url": req.url, "error": f"{type(err).__name__}: {err}",
                                     "at": _now()})
            log(f"  ✗ {req.endpoint}/{req.name}: {type(err).__name__}: {err}")
        finally:
            write_manifest(manifest, manifest_path)   # keep what was saved if the run stops
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    log_path = config.AUDIT / "fetch_log.json"
    previous = json.loads(log_path.read_text()) if log_path.exists() else []
    previous.append({"at": _now(), **result})
    log_path.write_text(json.dumps(previous, indent=2) + "\n")
    log(f"      {result['rows']:,} row(s) · zero-record batches {len(result['zero'])} · "
        f"errors {len(result['errors'])}" + (" · DAILY LIMIT REACHED" if result["limit_reached"] else ""))
    return result
