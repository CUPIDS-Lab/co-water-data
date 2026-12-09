"""Run manifest + per-extract provenance (architecture section 10).

Built on ``co_pipeline_core.provenance`` (the hashing the liberation pipelines share).
The corpus sidecar is keyed on ``(article_id, retrieval_run)`` rather than the
pipelines' ``(source, vintage)``, so it is a separate record type stored in the
``provenance`` table, but the hashing is the same code.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

from co_pipeline_core.provenance import sha256_file

from . import __version__, storage

__all__ = [
    "ProvenanceRecord",
    "hash_originals",
    "manifest",
    "record",
    "sha256_bytes",
    "sha256_file",
]


@dataclass(frozen=True)
class ProvenanceRecord:
    article_id: str
    retrieval_run: str
    source_method: str
    tool: str
    tool_version: str
    fetched_at: str            # ISO-8601 UTC
    content_sha256: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def record(db, records: Iterable[ProvenanceRecord], run_id: str) -> int:
    """Upsert provenance rows into the ``provenance`` table, stamped with ``run_id``."""
    return storage.upsert(db, "provenance", (asdict(r) for r in records), run_id)


def _version(dist: str) -> str | None:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def manifest(run_id: str, stages: list[str], path: Path | None = None,
             *, extra: dict | None = None) -> dict:
    """Build (and optionally write) a run manifest: who ran what, with which versions."""
    doc = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "stages": stages,
        "cejcorpus_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": {d: _version(d) for d in
                     ("co-pipeline-core", "pandas", "pandera", "pyyaml")},
    }
    if extra:
        doc.update(extra)
    if path is not None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return doc


def hash_originals(paths: Iterable[Path], root: Path) -> dict[str, str]:
    """``{relative path: sha256}`` for ``data/original/manifest.json`` drift checks."""
    root = Path(root)
    return {str(Path(p).relative_to(root)): sha256_file(Path(p)) for p in sorted(paths)}
