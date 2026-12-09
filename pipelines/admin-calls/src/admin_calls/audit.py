"""Audit: profile the retrieval, profile the call table, check the two endpoints agree.

- ``profile_raw``        — what the fetch left in ``data/original/`` (shared core).
- ``audit_processed``    — calls per type × division, active count, date coverage,
  null rates on the key fields, names blanked by the #93 rule, WDIDs missing from
  the structure-type seed → Markdown.
- ``calls_per_year``     — calls set per year per division (the coverage check: the
  history starts 1950-04-03 and is densest in Division 1).
- ``active_consistency`` — the active list vs. the history's unreleased calls. They
  should name the same call numbers; a difference is either a call set or released
  between the two requests, or a DWR inconsistency worth reporting.
- ``archive_report``     — the daily snapshots on disk: first/last date and gaps.
- ``variables_report``   — the mechanical column profile (``docs/variables.csv``).
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import audit as _coreaudit

from admin_calls import archive, config, schema

_DTYPES = {"location_wdid": str, "priority_wdid": str, "bounding_wdid": str,
           "priority_number": str}


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def _read(csv: Path | None) -> pd.DataFrame:
    return pd.read_csv(csv or config.CANONICAL_CSV, dtype=_DTYPES)


def profile_raw(original_dir: Path | None = None) -> str:
    """Summarize what's on disk in ``data/original/`` → Markdown (shared)."""
    return _coreaudit.profile_raw(original_dir or config.ORIGINAL, config.AUDIT)


def audit_processed(csv: Path | None = None) -> str:
    """Profile the call table → ``data/audit/summary-<ts>.md`` (returns the text)."""
    df = _read(csv)
    L = [f"# Processed audit — {_ts()}", "",
         f"Calls: **{len(df):,}** · in effect now: **{int(df['is_active'].sum()):,}**", ""]

    L += ["## Calls per type × division", ""]
    if len(df):
        tab = pd.crosstab(df["call_type"], df["division"], margins=True, margins_name="all")
        L += [tab.to_markdown(), ""]

    L += ["## Coverage", "", "| first set | last set | rows from history | rows from active |",
          "|---|---|--:|--:|"]
    if len(df):
        L.append(f"| {df['set_date'].min()} | {df['set_date'].max()} "
                 f"| {(df['source'] == 'dwr_calls_historical').sum():,} "
                 f"| {(df['source'] == 'dwr_calls_active').sum():,} |")

    L += ["", "## Missing values in key fields", "", "| column | missing |", "|---|--:|"]
    for col in ("water_source", "location_stream_mile", "location_latitude",
                "priority_admin_number", "priority_date", "priority_number"):
        L.append(f"| {col} | {int(df[col].isna().sum()):,} |")

    blanked = {c: int(df[c].isna().sum()) for c in schema.STRUCTURE_NAME_COLUMNS}
    L += ["", "## Structure names blanked (#93 well rule) or absent", "",
          "| column | blank |", "|---|--:|"]
    L += [f"| {c} | {n:,} |" for c, n in blanked.items()]

    from co_pipeline_core import personal_info

    wells = df[df["coord_precision_deg"].notna()].drop_duplicates("location_wdid")
    cells = personal_info.single_well_cells(wells, lat="location_latitude",
                                            lon="location_longitude", id_column="location_wdid")
    L += ["", (f"Calling structures treated as wells: **{len(wells)}** (coordinates rounded "
               f"to 0.01°); 0.01° cells holding exactly one of them: **{cells}**.")]

    from admin_calls import structure_types

    unseeded = structure_types.unseeded_wdids(df)
    L += ["", (f"WDIDs not in the structure-type seed (decided by the name test instead): "
               f"**{len(unseeded)}**"
               + (f" ({', '.join(unseeded[:20])}{' …' if len(unseeded) > 20 else ''}); "
                  "regenerate it with `scripts/build_structure_type_seed.py`."
                  if unseeded else "."))]

    report = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(report)
    return report


def calls_per_year(csv: Path | None = None) -> pd.DataFrame:
    """Calls set per year per division → ``data/audit/calls-per-year.csv``."""
    df = _read(csv)
    df["year"] = df["set_date"].str[:4].astype(int)
    out = (df.pivot_table(index="year", columns="division", values="call_number",
                          aggfunc="count", fill_value=0)
             .rename(columns=lambda d: f"division_{d}"))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.AUDIT / "calls-per-year.csv")
    return out


def active_consistency(original_dir: Path | None = None, csv: Path | None = None) -> dict:
    """Compare the active list with the history's unreleased calls (same run).

    Returns ``{"active": n, "unreleased_in_history": m, "only_active": [...],
    "only_history": [...]}`` and writes ``data/audit/active-consistency.json``."""
    from admin_calls.parsers import dwr_calls

    original_dir = Path(original_dir or config.ORIGINAL)
    act_path = original_dir / "dwr_calls_active" / "current" / "dwr_calls_active.json"
    hist_path = original_dir / "dwr_calls_historical" / "current" / "dwr_calls_historical.json"
    if not (act_path.exists() and hist_path.exists()):
        return {}
    active = set(dwr_calls.frame_from_records(
        dwr_calls.load_payload(act_path)["ResultList"])["call_number"])
    hist = pd.concat([dwr_calls.frame_from_records(dwr_calls.load_payload(p)["ResultList"])
                      for p in dwr_calls.page_paths(hist_path)])
    open_hist = set(hist.loc[hist["is_active"], "call_number"])
    res = {"active": len(active), "unreleased_in_history": len(open_hist),
           "only_active": sorted(int(n) for n in active - open_hist),
           "only_history": sorted(int(n) for n in open_hist - active)}
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "active-consistency.json").write_text(json.dumps(res, indent=2))
    return res


def archive_report(snapshot_dir: Path | None = None) -> dict:
    """Snapshots on disk: count, first/last date, and missing days in between."""
    idx = archive.archive_index(snapshot_dir)
    if idx.empty:
        return {"snapshots": 0, "first": None, "last": None, "missing_days": []}
    days = pd.to_datetime(idx["snapshot_date"])
    full = pd.date_range(days.min(), days.max(), freq="D")
    missing = sorted(d.date().isoformat() for d in set(full) - set(days))
    return {"snapshots": len(idx), "first": idx["snapshot_date"].min(),
            "last": idx["snapshot_date"].max(), "missing_days": missing}


def variables_report(csv: Path | None = None) -> pd.DataFrame:
    """Auto-generated per-column profile → ``docs/variables.csv``."""
    df = _read(csv)
    rows = [{"column": c, "dtype": str(df[c].dtype), "distinct": df[c].nunique(dropna=True),
             "null_rate": round(df[c].isna().mean(), 4) if len(df) else 0.0,
             "sample": "; ".join(map(str, df[c].dropna().unique()[:5]))}
            for c in df.columns]
    out = pd.DataFrame(rows)
    (config.PROJECT_DIR / "docs").mkdir(exist_ok=True)
    out.to_csv(config.PROJECT_DIR / "docs" / "variables.csv", index=False)
    return out
