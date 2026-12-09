"""Dated, append-only snapshots of basin percent of normal (issue #78).

NRCS revises provisional SNOTEL values, and the monthly refresh rebuilds
``data/processed/snowpack.csv`` from the current API. So the basin % of normal a
story quoted on its publication date cannot be recomputed later: the inputs have
changed. A snapshot freezes what the pipeline computed on a refresh date.

Each snapshot is two CSVs under ``data/processed/snapshots/``, named for the UTC
date of the refresh:

- ``basin_pct_normal_<YYYY-MM-DD>.csv`` — one row per basin plus ``STATEWIDE``
  (the ``audit.basin_percent_normal`` frame);
- ``station_swe_<YYYY-MM-DD>.csv`` — one row per SNOTEL station with a current
  value: its current SWE, NRCS's median for that date, and the percent. A station
  with an empty median has no NRCS median and is left out of the basin sums.

Every row carries ``snapshot_date``, ``as_of_date`` (the data date the numbers
describe), ``normals_period`` (``1991-2020``), ``normal_basis`` and ``run_id``.
``normal_basis`` is ``nrcs_median`` from the first snapshot after 2026-12-09
(issue #223): the median is NRCS's published one, from AWDB. Snapshots up to and
including 2026-12-09 carry ``baseline`` or ``full_record``: the median was
recomputed from the pipeline's own record.

**Append-only.** Files are created with exclusive-create mode and never rewritten.
If a snapshot for the date already exists, ``write_snapshot`` raises
``SnapshotExistsError`` and writes nothing: the first refresh of a day is the record
for that day. Unlike the rest of ``data/processed/``, the snapshot directory is
committed to git (the monthly workflow commits each new pair).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
from pathlib import Path

import pandas as pd

from snowpack import audit, config

BASIN_PREFIX = "basin_pct_normal_"
STATION_PREFIX = "station_swe_"
STAMP_COLUMNS = ["normals_period", "normal_basis", "run_id"]
BASIN_COLUMNS = (["snapshot_date", "as_of_date", "basin", "stations", "current_swe_in",
                  "normal_swe_in", "pct_of_normal"] + STAMP_COLUMNS)
STATION_COLUMNS = (["snapshot_date", "as_of_date"] + audit.STATION_COLUMNS + STAMP_COLUMNS)


class SnapshotExistsError(FileExistsError):
    """A snapshot for this date already exists; snapshots are never overwritten."""


def new_run_id(now: _dt.datetime | None = None) -> str:
    """Mint a run id: the UTC start time, plus the GitHub Actions run id and attempt
    when running in CI (``20261201T090012Z-gh123456789-1``)."""
    now = now or _dt.datetime.now(_dt.UTC)
    rid = now.strftime("%Y%m%dT%H%M%SZ")
    gh = os.environ.get("GITHUB_RUN_ID")
    if gh:
        rid += f"-gh{gh}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    return rid


def snapshot_paths(snapshot_date: str, out_dir: Path | None = None) -> tuple[Path, Path]:
    """The ``(basin, station)`` file paths for a snapshot date (``YYYY-MM-DD``)."""
    out_dir = Path(out_dir or config.SNAPSHOTS)
    return (out_dir / f"{BASIN_PREFIX}{snapshot_date}.csv",
            out_dir / f"{STATION_PREFIX}{snapshot_date}.csv")


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Round sums to 0.01 in and store percents as whole numbers, so a snapshot reads
    like the figure a story would quote (no float noise such as 12.600000000000001)."""
    df = df.copy()
    for c in ("current_swe_in", "normal_swe_in"):
        df[c] = pd.to_numeric(df[c], errors="coerce").round(2)
    df["pct_of_normal"] = pd.to_numeric(df["pct_of_normal"], errors="coerce").round(0).astype("Int64")
    return df


def _write_new(df: pd.DataFrame, path: Path) -> None:
    with open(path, "x", newline="", encoding="utf-8") as fh:  # "x": never overwrite
        df.to_csv(fh, index=False, lineterminator="\n")


def write_snapshot(*, run_id: str, snapshot_date: str | None = None,
                   csv: Path | None = None, sites_csv: Path | None = None,
                   out_dir: Path | None = None,
                   medians_frame: pd.DataFrame | None = None) -> list[Path]:
    """Freeze today's basin and station % of normal into a dated snapshot pair.

    ``snapshot_date`` defaults to today's UTC date. The medians are NRCS's
    (``medians_frame``, default: the saved AWDB median response for the as-of date;
    ``medians.MediansUnavailable`` if there is none, writing nothing). Returns the
    paths written, or an empty list when there is no SNOTEL SWE to snapshot. Raises
    ``SnapshotExistsError`` (writing nothing) if either file for the date exists.
    """
    snapshot_date = snapshot_date or _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d")
    out_dir = Path(out_dir or config.SNAPSHOTS)
    basin_path, station_path = snapshot_paths(snapshot_date, out_dir)
    existing = [p.name for p in (basin_path, station_path) if p.exists()]
    if existing:
        raise SnapshotExistsError(
            f"snapshot for {snapshot_date} already exists ({', '.join(existing)}); "
            "snapshots are append-only and are never overwritten")

    stations, target, basis = audit.station_percent_normal(csv=csv, sites_csv=sites_csv,
                                                           medians_frame=medians_frame)
    if target is None:
        return []
    basins = audit.basin_percent_normal(csv=csv, sites_csv=sites_csv,
                                        medians_frame=medians_frame)

    lo, hi = audit.NORMAL_BASELINE
    stamp = {"snapshot_date": snapshot_date, "as_of_date": f"{target:%Y-%m-%d}",
             "normals_period": f"{lo}-{hi}", "normal_basis": basis,
             "run_id": run_id}
    basins = _tidy(basins.assign(**stamp)[BASIN_COLUMNS])
    stations = _tidy(stations.assign(**stamp)[STATION_COLUMNS])

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_new(basins, basin_path)
    try:
        _write_new(stations, station_path)
    except BaseException:  # keep the pair atomic: no basin file without its station file
        basin_path.unlink(missing_ok=True)
        raise
    return [basin_path, station_path]


def list_snapshots(out_dir: Path | None = None) -> list[str]:
    """Snapshot dates on disk, oldest first."""
    out_dir = Path(out_dir or config.SNAPSHOTS)
    return sorted(p.stem[len(BASIN_PREFIX):] for p in out_dir.glob(f"{BASIN_PREFIX}*.csv"))


def read_snapshot(snapshot_date: str, out_dir: Path | None = None,
                  level: str = "basin") -> pd.DataFrame:
    """Read the basin (default) or station table of a snapshot, as it was written."""
    basin_path, station_path = snapshot_paths(snapshot_date, out_dir)
    path = {"basin": basin_path, "station": station_path}[level]
    return pd.read_csv(path, dtype={"snapshot_date": str, "as_of_date": str,
                                    "current_date": str, "run_id": str})


def checksums(out_dir: Path | None = None) -> dict[str, str]:
    """sha256 of every snapshot CSV, keyed by file name — to verify that a refresh
    added files without changing earlier ones."""
    out_dir = Path(out_dir or config.SNAPSHOTS)
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out_dir.glob("*.csv"))}
