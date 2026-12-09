"""Downloader: page each dataset through ``co_pipeline_core.socrata`` and save it.

Writes are the only path into ``data/original/``. Each dataset is saved as one JSON
row list with its sha256, retrieval time and the dataset's ``rowsUpdatedAt`` in
``manifest.json``. A failure is logged to ``data/audit/fetch_errors.json`` and the
rest continue.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

from co_pipeline_core import fetch as _corefetch
from co_pipeline_core import socrata
from co_pipeline_core.provenance import sha256_file

from water_supply_indices import config, sources
from water_supply_indices.sources import Artifact


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _session():
    return _corefetch.make_session(config.PROJECT_DIR, config.USER_AGENT, allowable_codes=(200,))


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def fetch_dataset(sess, art: Artifact) -> dict:
    meta = art.metadata
    rows, urls = socrata.fetch_rows(sess, meta["dataset_id"], meta["select"],
                                    domain=meta["domain"], mixed=True,
                                    max_retries=config.MAX_RETRIES, timeout=config.REQUEST_TIMEOUT)
    if not rows:
        raise ValueError(f"{art.name}: zero rows")
    info = socrata.dataset_metadata(sess, meta["dataset_id"], domain=meta["domain"],
                                    max_retries=config.MAX_RETRIES)
    _write(art.local_path, (json.dumps(rows, indent=1, sort_keys=True) + "\n").encode())
    return {"pages": len(urls), "rows": len(rows), "rows_updated_at": info["rows_updated_at"],
            "dataset_license": info["license"]}


def record(manifest: dict, art: Artifact, retrieved_at: str, extra: dict | None = None) -> None:
    """Add one saved artifact to the raw manifest (sha256, size, URL, time)."""
    rel = str(art.local_path.relative_to(config.ORIGINAL))
    manifest[rel] = {"name": art.name, "source": art.source, "url": art.url,
                     "dataset_id": art.metadata["dataset_id"], "retrieved_at": retrieved_at,
                     "bytes": art.local_path.stat().st_size,
                     "sha256": sha256_file(art.local_path), **(extra or {})}


def write_manifest(manifest: dict) -> None:
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def read_manifest() -> dict:
    return json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}


def fetch_all(*, tables: set[str] | None = None, force: bool = False, log=print) -> list[Artifact]:
    """Download every dataset; refresh ``manifest.json`` and ``fetch_errors.json``."""
    sess = _session()
    manifest = read_manifest()
    fetched, errors = [], []
    arts = list(sources.discover(tables))
    log(f"fetching {len(arts)} dataset(s)")
    for art in arts:
        if art.local_path.exists() and not force:
            fetched.append(art)
            continue
        try:
            extra = fetch_dataset(sess, art)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name, "url": art.url,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ {art.name}: {type(err).__name__}: {err}")
            continue
        record(manifest, art, _now(), extra)
        fetched.append(art)
    write_manifest(manifest)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    log(f"fetched {len(fetched)} · errors {len(errors)}")
    return fetched
