"""Daily, append-only archive of DWR's active-calls list.

DWR overwrites ``administrativecalls/active`` in place. A call's record in the
history can also be edited after the fact (``modified``). So the only way to answer
"which calls were in effect on 2027-07-15, as DWR published them that day?" is to
keep what the active list said on that day. This module takes that snapshot.

Rules (tested in ``tests/test_archive.py``):

- **One file per retrieval date**, named for the Mountain-time date of retrieval:
  ``data/processed/snapshots/active_calls_<YYYY-MM-DD>.csv`` (the repository's
  snapshot convention, #78: the one committed path under ``data/processed/``).
- **Append-only.** A snapshot is written with exclusive-create; if the day's file
  already exists, nothing is written and the existing file is left byte-for-byte
  unchanged. No code path edits or deletes a past snapshot.
- **Person-free.** The same columns and the same well-name rule (#93) as the
  processed call table, plus ``snapshot_date``, ``retrieved_at`` (DWR's own
  ``ResultDateTime``), ``run_id`` and ``response_sha256`` (the hash of the raw
  response bytes) on every row.
- **An empty list is still a snapshot.** If DWR returns no active calls (HTTP 404 or
  an empty list), a header-only file records that no call was in effect.

Run it with ``python -m admin_calls.archive`` (the daily GitHub Actions job does).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
from pathlib import Path

import pandas as pd

from admin_calls import config, schema
from admin_calls.parsers import dwr_calls

try:
    from zoneinfo import ZoneInfo
    _MOUNTAIN = ZoneInfo("America/Denver")
except Exception:  # noqa: BLE001  # pragma: no cover - tz database missing
    _MOUNTAIN = _dt.timezone(_dt.timedelta(hours=-7))


def run_id() -> str:
    """A run identifier: the GitHub Actions run when there is one, else a UTC stamp."""
    gh = os.environ.get("GITHUB_RUN_ID")
    if gh:
        return f"gh-{gh}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    return "local-" + _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def snapshot_date(now: _dt.datetime | None = None) -> str:
    """The Mountain-time calendar date of a retrieval (DWR administers on local days)."""
    now = now or _dt.datetime.now(_dt.UTC)
    return now.astimezone(_MOUNTAIN).date().isoformat()


def snapshot_path(date: str, snapshot_dir: Path | None = None) -> Path:
    return Path(snapshot_dir or config.SNAPSHOTS) / f"active_calls_{date}.csv"


def build_snapshot(payload: dict | None, *, raw: bytes, date: str, run: str,
                   retrieved_at: str) -> pd.DataFrame:
    """One day's active list → archive rows (``schema.ARCHIVE_COLUMNS``)."""
    records = (payload or {}).get("ResultList") or []
    calls = dwr_calls.frame_from_records(records)
    meta = {
        "snapshot_date": date,
        "retrieved_at": (payload or {}).get("ResultDateTime") or retrieved_at,
        "run_id": run,
        "response_sha256": hashlib.sha256(raw).hexdigest(),
    }
    for i, (col, val) in enumerate(meta.items()):
        calls.insert(i, col, val)
    return calls[schema.ARCHIVE_COLUMNS]


def write_snapshot(df: pd.DataFrame, path: Path) -> Path:
    """Write a snapshot with exclusive-create: raises ``FileExistsError`` rather than
    ever overwriting an archived day."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="") as fh:
        df.to_csv(fh, index=False)
    return path


def archive_active(*, snapshot_dir: Path | None = None, out_dir: Path | None = None,
                   sess=None, anon_sess=None, now: _dt.datetime | None = None,
                   log=print) -> Path | None:
    """Fetch the active list live and archive today's snapshot.

    ``snapshot_dir`` is where the archive lives (default: the committed
    ``data/processed/snapshots/``); ``out_dir`` is where to write the new file
    (default: the same place). The daily job writes to a staging ``out_dir`` and lets
    ``.github/scripts/persist-snapshots.sh`` commit it.

    Returns the new file, or ``None`` when today's snapshot already exists in
    ``snapshot_dir`` (it is left untouched and nothing is fetched). Raises on an HTTP
    error other than 404, so the daily job fails loudly instead of archiving a bad
    answer.

    DWR answers 403 once a day's call limit is spent. The key's limit is shared with
    every other pull that uses the key, and a day's list can't be fetched later, so a
    403 on the keyed request is retried once without the key (``anon_sess``), which
    DWR counts against the caller's address instead."""
    from admin_calls import fetch
    from admin_calls.sources import DwrCallsActive

    now = now or _dt.datetime.now(_dt.UTC)
    date = snapshot_date(now)
    existing = snapshot_path(date, snapshot_dir)
    if existing.exists():
        log(f"snapshot for {date} already archived at {existing}; left unchanged")
        return None
    path = snapshot_path(date, out_dir or snapshot_dir)

    art = next(DwrCallsActive().discover())
    sess = sess or fetch.session()
    resp = fetch.live_get(sess, art.url)
    if resp.status_code == 403 and config.CDSS_API_KEY:
        log("DWR refused the keyed request (403, its daily call limit): trying without the key")
        resp = fetch.live_get(anon_sess or fetch.session(api_key=""), art.url)
    if resp.status_code == 404:          # DWR: zero records → no call in effect
        raw, payload = b"", None
    else:
        resp.raise_for_status()
        raw = resp.content
        payload = json.loads(raw)
        if not isinstance(payload, dict) or "ResultList" not in payload:
            raise ValueError(f"not a DWR result envelope: {raw[:200]!r}")
    df = build_snapshot(payload, raw=raw, date=date, run=run_id(), retrieved_at=now.isoformat())
    out = write_snapshot(df, path)
    log(f"archived {len(df)} active call(s) for {date} → {out}")
    return out


def archive_index(snapshot_dir: Path | None = None) -> pd.DataFrame:
    """List the archived snapshots: date, path, row count (built by globbing, so no
    shared index file is ever edited)."""
    snapshot_dir = Path(snapshot_dir or config.SNAPSHOTS)
    rows = []
    for p in sorted(snapshot_dir.glob("active_calls_*.csv")):
        n = len(pd.read_csv(p, usecols=["call_number"]))   # quoted comments may hold newlines
        rows.append({"snapshot_date": p.stem.rsplit("_", 1)[1], "path": str(p), "calls": n})
    return pd.DataFrame(rows, columns=["snapshot_date", "path", "calls"])


def load_archive(snapshot_dir: Path | None = None) -> pd.DataFrame:
    """Concatenate every archived snapshot into one long frame, in the current
    :data:`schema.ARCHIVE_COLUMNS` (snapshots written before #142 also hold the
    free-text comment columns; they are left out here)."""
    idx = archive_index(snapshot_dir)
    if idx.empty:
        return pd.DataFrame(columns=schema.ARCHIVE_COLUMNS)
    frames = [pd.read_csv(p, dtype={"location_wdid": str, "priority_wdid": str,
                                    "bounding_wdid": str, "priority_number": str})
              for p in idx["path"]]
    return pd.concat(frames, ignore_index=True).reindex(columns=schema.ARCHIVE_COLUMNS)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m admin_calls.archive",
        description="Archive today's DWR active-calls list (append-only, one file per day).")
    p.add_argument("--snapshot-dir", default=None,
                   help=f"the archive to check and extend (default {config.SNAPSHOTS})")
    p.add_argument("--out-dir", default=None,
                   help="write the new snapshot here instead (a staging directory)")
    args = p.parse_args(argv)
    archive_active(snapshot_dir=Path(args.snapshot_dir) if args.snapshot_dir else None,
                   out_dir=Path(args.out_dir) if args.out_dir else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
