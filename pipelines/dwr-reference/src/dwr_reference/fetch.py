"""Downloader: GET each artifact, save it byte-for-byte, record its sha256.

Writes are the only path into ``data/original/``. Unlike the time-series
pipelines, an empty answer is an error here: a reference table always has rows,
so HTTP 404 (DWR's "zero records") or a file server login page instead of a zip
is logged to ``data/audit/fetch_errors.json`` rather than skipped. HTTP 403 means
the anonymous daily limit was hit; it is not retried (it will not clear until
tomorrow). Network I/O happens only when a notebook or the CLI calls this.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
import zipfile
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core.provenance import sha256_file

from dwr_reference import config, sources
from dwr_reference.sources import Artifact


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,))


def check_payload(art: Artifact, content: bytes) -> None:
    """Reject a response that cannot be the artifact (raises ``ValueError``)."""
    if art.source == sources.GIS:
        if not content.startswith(b"PK"):
            raise ValueError(f"{art.name}: not a zip (got {content[:40]!r})")
    else:
        try:
            doc = json.loads(content)
        except ValueError as err:
            raise ValueError(f"{art.name}: not JSON ({content[:80]!r})") from err
        if not isinstance(doc, dict) or "ResultList" not in doc:
            raise ValueError(f"{art.name}: unexpected body ({content[:120]!r})")


def fetch_artifact(sess, art: Artifact, *, force: bool = False) -> Path:
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    if art.local_path.exists() and not force:
        return art.local_path
    resp = _corefetch.get_with_retry(sess, art.url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT, retry_codes=(429, 502, 503))
    if resp.status_code == 403:
        raise RuntimeError("HTTP 403: DWR anonymous daily limit reached; retry tomorrow")
    if resp.status_code == 404:
        raise RuntimeError("HTTP 404: zero records for a reference table")
    resp.raise_for_status()
    check_payload(art, resp.content)
    tmp = art.local_path.with_suffix(art.local_path.suffix + ".part")
    tmp.write_bytes(resp.content)
    tmp.replace(art.local_path)
    if art.source == sources.GIS and not zipfile.is_zipfile(art.local_path):
        art.local_path.unlink()
        raise ValueError(f"{art.name}: downloaded file is not a readable zip")
    if not getattr(resp, "from_cache", False):
        time.sleep(config.RATE_LIMIT_SECONDS)
    return art.local_path


def record(manifest: dict, art: Artifact, retrieved_at: str) -> None:
    """Add one saved artifact to the raw manifest (sha256, size, URL, time)."""
    rel = str(art.local_path.relative_to(config.ORIGINAL))
    manifest[rel] = {"name": art.name, "source": art.source, "url": art.url,
                     "retrieved_at": retrieved_at, "bytes": art.local_path.stat().st_size,
                     "sha256": sha256_file(art.local_path)}


def write_manifest(manifest: dict) -> None:
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def read_manifest() -> dict:
    return json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}


def fetch_all(*, tables: set[str] | None = None, force: bool = False, log=print) -> list[Artifact]:
    """Download every artifact; refresh ``manifest.json`` and ``fetch_errors.json``.

    One failure never aborts the run: it is logged and the rest continue. Returns
    the artifacts that produced a file.
    """
    sess = _session()
    manifest = read_manifest()
    fetched, errors = [], []
    arts = list(sources.discover(tables))
    log(f"fetching {len(arts)} artifact(s)")
    for art in arts:
        cached = art.local_path.exists() and not force
        try:
            fetch_artifact(sess, art, force=force)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name, "url": art.url,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ {art.name}: {type(err).__name__}: {err}")
            continue
        rel = str(art.local_path.relative_to(config.ORIGINAL))
        if not (cached and rel in manifest):   # keep the original retrieval time of a cached file
            record(manifest, art, _now())
        fetched.append(art)
    write_manifest(manifest)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    log(f"fetched {len(fetched)} · errors {len(errors)}")
    return fetched
