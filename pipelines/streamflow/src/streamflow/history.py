"""The monthly refresh as a recent window merged onto a history base (#128).

The keyed DWR daily limit cannot carry the full DWR period of record (about 10.7
million rows) in one run, so the full history is pulled once, over several keyed
days, and deposited. After that, each monthly run pulls only a recent window
(``--recent``: from the start of the previous water year) for both sources and
merges it onto that deposit (``--base``), the same pattern as groundwater's
``--levels-base`` (#155).

How rows are deduplicated
-------------------------
The key is the schema's composite key ``(source, site_id, datetime, variable)``.
Where the window and the base both hold a key, the window's row wins: it is the
most recently retrieved value, so a provisional value the agency has since
revised or approved is replaced. Base rows the window does not cover are kept as
they are. A value the agency deleted upstream therefore stays in the merged file
until the next full-history pull.

The merge streams the base in chunks. Only the base rows on or after the
window's first date are held in memory with the window, so it adds little to the
memory the audits already need for the full CSV. The output keeps the base's
order (by date) and appends the merged tail sorted by date.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
from pathlib import Path

import pandas as pd

KEY = ["source", "site_id", "datetime", "variable"]
CHUNK_ROWS = 1_000_000


def water_year_start(day: _dt.date) -> _dt.date:
    """October 1 that opens ``day``'s water year."""
    return _dt.date(day.year if day.month >= 10 else day.year - 1, 10, 1)


def recent_start(today: _dt.date) -> _dt.date:
    """Start of the monthly window: October 1 of the previous water year.

    The window then always covers at least the twelve months before the run, so
    the agencies' approval of last water year's provisional values is picked up,
    and a history base up to a year old still meets the window without a gap."""
    current = water_year_start(today)
    return _dt.date(current.year - 1, 10, 1)


def _read(path: Path, **kw) -> pd.DataFrame | pd.io.parsers.TextFileReader:
    # Strings throughout: rows are copied, not re-typed, so a base value is written
    # back exactly as it was published.
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kw)


def _dates(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col, utc=True, format="ISO8601")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def merge_onto_base(current_csv: Path, base_csv: Path, *, out_csv: Path | None = None,
                    chunk_rows: int = CHUNK_ROWS) -> dict:
    """Merge this run's CSV onto a history base; the run's rows win on the key.

    Writes ``out_csv`` (default: replaces ``current_csv``) and returns counts:
    ``base_rows``, ``current_rows``, ``replaced`` (base rows superseded by the
    run), ``rows`` (the merged total), ``base_sha256`` and ``base_last``, the last
    date per source in the base (for the gap check)."""
    current_csv, base_csv = Path(current_csv), Path(base_csv)
    out_csv = Path(out_csv or current_csv)
    current = _read(current_csv)
    cols = list(current.columns)
    cutoff = _dates(current["datetime"]).min() if len(current) else None
    tmp = out_csv.with_name(out_csv.name + ".merging")
    stats = {"base_rows": 0, "current_rows": len(current), "replaced": 0, "rows": 0,
             "base_sha256": sha256(base_csv), "base_last": {}}
    tail: list[pd.DataFrame] = []
    with open(tmp, "w", newline="") as out:
        out.write(",".join(cols) + "\n")
        for chunk in _read(base_csv, chunksize=chunk_rows):
            if list(chunk.columns) != cols:
                raise ValueError(f"base columns {list(chunk.columns)} differ from {cols}")
            stats["base_rows"] += len(chunk)
            when = _dates(chunk["datetime"])
            for src, last in when.groupby(chunk["source"].values).max().items():
                prev = stats["base_last"].get(src)
                stats["base_last"][src] = last if prev is None or last > prev else prev
            late = when >= cutoff if cutoff is not None else pd.Series(False, index=chunk.index)
            chunk[~late].to_csv(out, header=False, index=False)
            stats["rows"] += int((~late).sum())
            if late.any():
                tail.append(chunk[late])
        if len(current):
            base_tail = pd.concat(tail, ignore_index=True) if tail else current.iloc[:0]
            both = pd.concat([base_tail, current], ignore_index=True)
            merged = both.drop_duplicates(KEY, keep="last")         # the run's row wins
            stats["replaced"] = len(both) - len(merged)
            order = _dates(merged["datetime"]).argsort(kind="stable")
            merged.iloc[order].to_csv(out, header=False, index=False)
            stats["rows"] += len(merged)
    os.replace(tmp, out_csv)
    stats["base_last"] = {k: v.date().isoformat() for k, v in sorted(stats["base_last"].items())}
    return stats


def merge_provenance(current_csv: Path, base_csv: Path) -> int:
    """Prepend the base's provenance rows (the retrievals behind the base rows) to
    this run's provenance; exact duplicates are dropped. Returns the row count."""
    merged = pd.concat([_read(base_csv), _read(current_csv)], ignore_index=True)
    merged = merged.drop_duplicates()
    merged.to_csv(current_csv, index=False)
    return len(merged)


def gaps(base_last: dict, since: _dt.date, sources: list[str]) -> dict[str, str | None]:
    """Sources whose base ends before the window starts, so the merge would leave
    days missing: ``{source: last base date or None}``."""
    floor = since - _dt.timedelta(days=1)
    out = {}
    for src in sources:
        last = base_last.get(src)
        if last is None or _dt.date.fromisoformat(last) < floor:
            out[src] = last
    return out


def section(stats: dict, base_csv: Path, since: _dt.date | None, gap: dict) -> str:
    """The summary's account of the merge."""
    what = f"window from {since.isoformat()}" if since else "pull"
    intro = (f"This run's {what} was merged onto `{Path(base_csv).name}` "
             f"(sha256 `{stats['base_sha256'][:12]}…`). On the key (source, site_id, "
             "datetime, variable) the run's row wins.")
    row = (f"| {stats['base_rows']:,} | {stats['current_rows']:,} | {stats['replaced']:,} "
           f"| {stats['rows']:,} |")
    L = ["", "## History base (#128)", "", intro, "",
         "| base rows | run rows | base rows replaced | merged rows |", "|--:|--:|--:|--:|",
         row, ""]
    L += [f"- base ends {d} for `{s}`" for s, d in stats["base_last"].items()]
    if gap:
        warn = ("The base ends before the window starts, so days are missing; the run "
                "exits 5. Pull a wider window (`--since`) or deposit a newer base.")
        L += ["", "### ⚠️ Gap between the base and the window", "", warn, ""]
        L += [f"- `{s}`: base ends {d or 'nowhere (no rows)'}" for s, d in gap.items()]
    return "\n".join(L) + "\n"
