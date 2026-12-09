"""Dated, append-only snapshots of the Active Design Review (issue #101).

The data.colorado.gov list ``m6vb-k9fw`` holds projects under review plus those
approved or rejected in the last 45 days, so a project drops out of it 45 days after
its decision. A snapshot freezes what one refresh saw:
``data/processed/snapshots/design_review_<YYYY-MM-DD>.csv``. The monthly refresh
(at most 31 days apart) is inside the 45-day window, so consecutive snapshots
overlap and no decided project is missed.

Files are opened in exclusive-create mode and never rewritten: the first refresh
of a day is that day's record. The monthly workflow's ``persist-snapshots`` job
commits new files and refuses to change committed ones.
"""
from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path

import pandas as pd

from dam_safety import config

PREFIX = "design_review_"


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


def snapshot_path(snapshot_date: str, out_dir: Path | None = None) -> Path:
    return Path(out_dir or config.SNAPSHOTS) / f"{PREFIX}{snapshot_date}.csv"


def write_snapshot(df: pd.DataFrame, snapshot_date: str, out_dir: Path | None = None) -> Path:
    """Write ``df`` as the snapshot for ``snapshot_date``; raise if one exists."""
    path = snapshot_path(snapshot_date, out_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", newline="", encoding="utf-8") as fh:   # "x": never overwrite
            df.to_csv(fh, index=False, lineterminator="\n")
    except FileExistsError as err:
        raise SnapshotExistsError(f"{path.name} already exists; snapshots are append-only") from err
    return path


def list_snapshots(out_dir: Path | None = None) -> list[Path]:
    d = Path(out_dir or config.SNAPSHOTS)
    return sorted(d.glob(f"{PREFIX}*.csv")) if d.exists() else []


def history(out_dir: Path | None = None) -> pd.DataFrame:
    """Every committed snapshot stacked: the design-review history we have kept."""
    files = list_snapshots(out_dir)
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in files],
                     ignore_index=True)
