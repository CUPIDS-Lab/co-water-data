"""SQLite (system of record for labels) + R2 (system of record for evidence).

SQLite uses the standard library ``sqlite3`` so the scaffold runs with no extra
dependency; ``sqlite-utils`` / Datasette arrive with the publish stage (nb-09). The R2
functions are stubs: they need credentials (register M1) and would store raw article
HTML, which the governance gate blocks.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from . import config as _config
from . import schema, stub


def connect_sqlite(cfg: _config.Config | None = None, path: str | Path | None = None
                   ) -> sqlite3.Connection:
    """Open the corpus database (``:memory:`` for tests) with foreign keys on."""
    if path is None:
        rel = (cfg.get("paths.sqlite") if cfg else None) or "data/processed/corpus.db"
        path = _config.PROJECT_DIR / rel
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def ensure_schema(db: sqlite3.Connection) -> None:
    """Create every table in ``schema.TABLES`` if absent (idempotent)."""
    schema.ensure(db)


def upsert(db: sqlite3.Connection, table: str, rows: Iterable[Mapping[str, Any]],
           run_id: str) -> int:
    """Insert-or-update rows keyed on the table's primary key; stamp ``run_id``.

    Unknown columns raise ``KeyError`` (a schema contract, not a silent drop). Returns
    the number of rows written.
    """
    spec = schema.TABLES[table]
    allowed = set(spec.column_names())
    key = spec.key
    n = 0
    for row in rows:
        data = dict(row)
        unknown = set(data) - allowed
        if unknown:
            raise KeyError(f"{table}: unknown column(s) {sorted(unknown)}")
        data["run_id"] = run_id
        cols = list(data)
        updates = [c for c in cols if c not in key]
        sql = (f"INSERT INTO {table} ({', '.join(cols)}) "
               f"VALUES ({', '.join('?' for _ in cols)})")
        sql += (f" ON CONFLICT ({', '.join(key)}) DO UPDATE SET "
                + ", ".join(f"{c} = excluded.{c}" for c in updates)) if updates else \
            f" ON CONFLICT ({', '.join(key)}) DO NOTHING"
        db.execute(sql, [data[c] for c in cols])
        n += 1
    db.commit()
    return n


# === STUB:MANUAL-CONFIG ===  R2 credentials (register M1); raw HTML is restricted-tier.

def connect_r2(cfg: _config.Config):
    """Return a boto3 S3 client for Cloudflare R2. Stub (M1; ingest gate)."""
    _config.ingest_gate(cfg, "storage.connect_r2")
    _config.require_stage(cfg, "storage")
    raise stub("M1", "R2 client not built (needs the `retrieve` extra and R2 credentials)")


def put_raw_html(r2, url: str, html: bytes, *, cfg: _config.Config | None = None) -> str:
    """Write raw HTML once to R2 and return its object key. Stub (ingest gate)."""
    _config.ingest_gate(cfg, "storage.put_raw_html")
    raise stub(None, "raw-HTML writer not built")


def get_raw_html(r2, key: str, *, cfg: _config.Config | None = None) -> bytes:
    """Read raw HTML back from R2 by object key. Stub (ingest gate)."""
    _config.ingest_gate(cfg, "storage.get_raw_html")
    raise stub(None, "raw-HTML reader not built")
