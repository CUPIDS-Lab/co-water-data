"""Dated, append-only snapshots: the archive record and the acreage summary (#103).

DWR revises a division's geodatabase in place (Division 1's was replaced on
2026-01-22) and keeps no public history, so a refresh that finds new upstream bytes
freezes what it read:

- ``data/processed/snapshots/gis_archive_<YYYY-MM-DD>.csv``: each zip's URL, size,
  sha256 and ``Last-Modified``;
- ``data/processed/snapshots/irrigated_acres_<YYYY-MM-DD>.csv``: the acreage summary
  built from those bytes.

A pair is written only when some zip's sha256 differs from the latest committed
``gis_archive`` snapshot, so an unchanged month adds nothing. Files are opened in
exclusive-create mode and never rewritten; the monthly workflow's
``persist-snapshots`` job commits new files and refuses to change committed ones.
"""
from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path

import pandas as pd

from irrigated_lands import config

ARCHIVE, ACRES = "gis_archive_", "irrigated_acres_"


class SnapshotExistsError(FileExistsError):
    """A snapshot for this date already exists; snapshots are never overwritten."""


def new_run_id(now: _dt.datetime | None = None) -> str:
    """The UTC start time, plus the GitHub Actions run id and attempt in CI."""
    now = now or _dt.datetime.now(_dt.UTC)
    rid = now.strftime("%Y%m%dT%H%M%SZ")
    gh = os.environ.get("GITHUB_RUN_ID")
    if gh:
        rid += f"-gh{gh}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    return rid


def snapshot_path(prefix: str, snapshot_date: str, out_dir: Path | None = None) -> Path:
    return Path(out_dir or config.SNAPSHOTS) / f"{prefix}{snapshot_date}.csv"


def _write(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", newline="", encoding="utf-8") as fh:   # "x": never overwrite
            df.to_csv(fh, index=False, lineterminator="\n")
    except FileExistsError as err:
        raise SnapshotExistsError(f"{path.name} already exists; snapshots are append-only") from err
    return path


def list_snapshots(prefix: str = ARCHIVE, out_dir: Path | None = None) -> list[Path]:
    d = Path(out_dir or config.SNAPSHOTS)
    return sorted(d.glob(f"{prefix}*.csv")) if d.exists() else []


def latest_checksums(out_dir: Path | None = None) -> dict[str, str]:
    """``{archive: sha256}`` from the latest committed archive snapshot ({} if none)."""
    files = list_snapshots(ARCHIVE, out_dir)
    if not files:
        return {}
    df = pd.read_csv(files[-1], dtype=str, keep_default_na=False)
    return dict(zip(df["archive"], df["sha256"], strict=True))


def changed(archive: pd.DataFrame, out_dir: Path | None = None) -> list[str]:
    """Archives whose sha256 is new since the latest snapshot (all of them if none)."""
    before = latest_checksums(out_dir)
    return [a for a, s in zip(archive["archive"], archive["sha256"], strict=True)
            if before.get(a) != s]


def write_pair(archive: pd.DataFrame, acres: pd.DataFrame, snapshot_date: str,
               out_dir: Path | None = None) -> list[Path]:
    """Write both snapshots for ``snapshot_date``; raise if either exists."""
    paths = [snapshot_path(p, snapshot_date, out_dir) for p in (ARCHIVE, ACRES)]
    for p in paths:
        if p.exists():
            raise SnapshotExistsError(f"{p.name} already exists; snapshots are append-only")
    _write(archive, paths[0])
    _write(acres, paths[1])
    return paths
