"""Downloader: save each response byte-for-byte and record its sha256.

Writes are the only path into ``data/original/``. DWR answers HTTP 403 (or a 200
whose body is ``"Error: Exceeded Daily Data Limit"``) when the anonymous daily limit
is hit; that is not retried (it clears tomorrow). HTTP 404 is DWR's "zero records",
which for these inventories means something is wrong, so it is logged as an error.
The Socrata rows are paged with ``co_pipeline_core.socrata`` and saved as one JSON
list; the dataset's ``rowsUpdatedAt`` goes into the manifest. Failures are logged
to ``data/audit/fetch_errors.json`` and never abort the run.

The USACE National Inventory of Dams (#146) is fetched last, through a plain
``requests`` session (no disk cache: the national CSV carries owner names), and
only its Colorado rows and person-free columns are written (``dam_safety.nid``).
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core import socrata
from co_pipeline_core.provenance import sha256_file

from dam_safety import config, nid, sources
from dam_safety.sources import Artifact


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,))


def check_rest_payload(name: str, content: bytes) -> dict:
    """Parse a DWR REST body; raise ``ValueError`` if it is not a ``ResultList`` document."""
    try:
        doc = json.loads(content)
    except ValueError as err:
        raise ValueError(f"{name}: not JSON ({content[:80]!r})") from err
    if isinstance(doc, str) and "limit" in doc.lower():
        raise RuntimeError(f"{name}: DWR anonymous daily limit reached ({doc!r}); retry tomorrow")
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"{name}: unexpected body ({content[:120]!r})")
    return doc


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def fetch_rest(sess, art: Artifact) -> dict:
    resp = _corefetch.get_with_retry(sess, art.url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT, retry_codes=(429, 502, 503))
    if resp.status_code == 403:
        raise RuntimeError("HTTP 403: DWR anonymous daily limit reached; retry tomorrow")
    if resp.status_code == 404:
        raise RuntimeError("HTTP 404: zero records for a dam inventory")
    resp.raise_for_status()
    check_rest_payload(art.name, resp.content)
    _write(art.local_path, resp.content)
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    return {}


def fetch_socrata(sess, art: Artifact) -> dict:
    meta = art.metadata
    rows, urls = socrata.fetch_rows(sess, meta["dataset_id"], meta["select"],
                                    domain=meta["domain"], mixed=True,
                                    max_retries=config.MAX_RETRIES, timeout=config.REQUEST_TIMEOUT)
    info = socrata.dataset_metadata(sess, meta["dataset_id"], domain=meta["domain"],
                                    max_retries=config.MAX_RETRIES)
    _write(art.local_path, (json.dumps(rows, indent=1, sort_keys=True) + "\n").encode())
    return {"pages": len(urls), "rows_updated_at": info["rows_updated_at"],
            "dataset_license": info["license"]}


def record(manifest: dict, art: Artifact, retrieved_at: str, extra: dict | None = None) -> None:
    """Add one saved artifact to the raw manifest (sha256, size, URL, time)."""
    rel = str(art.local_path.relative_to(config.ORIGINAL))
    manifest[rel] = {"name": art.name, "source": art.source, "url": art.url,
                     "retrieved_at": retrieved_at, "bytes": art.local_path.stat().st_size,
                     "sha256": sha256_file(art.local_path), **(extra or {})}


def write_manifest(manifest: dict) -> None:
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def read_manifest() -> dict:
    return json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}


def fetch_nid(manifest: dict) -> None:
    """Stream the NID national CSV and save the Colorado extract (#146)."""
    import requests

    with requests.Session() as sess:
        sess.headers["User-Agent"] = config.USER_AGENT
        info = nid.fetch(sess)
    path = nid.raw_path()
    manifest[str(path.relative_to(config.ORIGINAL))] = {
        "name": "nid_colorado", "source": "usace_nid", "url": nid.NID_URL,
        "retrieved_at": _now(), "bytes": path.stat().st_size, "sha256": sha256_file(path),
        "note": "Colorado rows and person-free columns of the national CSV; "
                "national_sha256 / national_bytes describe the file as served", **info}


def fetch_all(*, tables: set[str] | None = None, force: bool = False, log=print,
              with_nid: bool = True) -> list[Artifact]:
    """Download every artifact; refresh ``manifest.json`` and ``fetch_errors.json``."""
    sess = _session()
    manifest = read_manifest()
    fetched, errors = [], []
    arts = list(sources.discover(tables))
    log(f"fetching {len(arts)} artifact(s)")
    for art in arts:
        if art.local_path.exists() and not force:
            fetched.append(art)
            continue
        try:
            extra = (fetch_socrata if art.source == sources.SOCRATA else fetch_rest)(sess, art)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name, "url": art.url,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ {art.name}: {type(err).__name__}: {err}")
            continue
        record(manifest, art, _now(), extra)
        fetched.append(art)
    if with_nid and (force or not nid.raw_path().exists()):
        try:
            fetch_nid(manifest)
            log(f"  → usace_nid: {nid.raw_path().name}")
        except Exception as err:  # noqa: BLE001  (durable, not fatal; the audit skips it)
            errors.append({"source": "usace_nid", "name": "nid_colorado", "url": nid.NID_URL,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ usace_nid: {type(err).__name__}: {err}")
    write_manifest(manifest)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    log(f"fetched {len(fetched)} · errors {len(errors)}")
    return fetched
