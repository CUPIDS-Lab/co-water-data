"""Plausibility screen: quarantine physically impossible values before publishing (#40).

The sources publish a few values no reservoir can have: an elevation of 70,235 ft
at Dillon, "elevations" of -107 ft, negative storage or releases. ``screen`` runs on
the combined frame inside ``clean.run``, before the deliverable CSV is written.
Rows that fail a rule are **removed from** ``data/processed/`` and written, with
the rule that caught them, to ``data/audit/screened_out.csv``; per-rule counts go
to ``data/audit/screen_summary.json``. Nothing is corrected or imputed: the
deliverable carries only values that pass, and the audit file keeps the evidence.

Rules (each is a pure function of the data, so a re-run is reproducible):

- ``negative_storage``  — ``storage_af < 0``. Contents cannot be negative.
- ``negative_release``  — ``release_cfs < 0``. A release is an outflow.
- ``elevation_out_of_range`` — ``elevation_ft`` outside
  :data:`ELEVATION_RANGE_FT`. Every reservoir in the seed sits between Lake
  Powell (dead pool 3,370 ft) and the highest Colorado reservoirs (under
  12,000 ft); Colorado's lowest point is 3,317 ft. Values outside the range are
  either garbage (70,235 ft) or a **gage height** on a local datum that CDSS
  reports under ``ELEV`` (values of -107 to ~200 ft). A gage height is not a
  pool elevation, so it is not published as ``elevation_ft``.
- ``elevation_spike`` — an in-range ``elevation_ft`` more than
  :data:`ELEVATION_SPIKE_FT` from the centered rolling median of the same
  series (:data:`SPIKE_WINDOW_DAYS` days). Pools rise and fall slowly; a
  one-day jump of hundreds of feet (Dillon at 14,326 ft, Bear Creek above its
  dam crest) is a sensor or keying error. Real fills and flood pools change by
  well under this within a month.
- ``elevation_off_series`` — an in-range ``elevation_ft`` more than
  :data:`ELEVATION_SERIES_FT` from the median of its whole series. This catches
  a sustained offset the rolling median follows (DWR Horsetooth reads about
  3,000-3,700 ft for ten months in 1998-99, against a pool near 5,400 ft). The
  largest real range in the seed is under 500 ft (reservoirs filling for the
  first time, Lake Powell's drawdown), so 1,000 ft leaves a wide margin.

Missing values (NA) are never screened: absence is already recorded as NA.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ELEVATION_RANGE_FT = (3_000.0, 12_500.0)
ELEVATION_SPIKE_FT = 200.0
ELEVATION_SERIES_FT = 1_000.0
SPIKE_WINDOW_DAYS = 31

RULES = {
    "negative_storage": "storage_af < 0",
    "negative_release": "release_cfs < 0",
    "elevation_out_of_range": (f"elevation_ft outside {ELEVATION_RANGE_FT[0]:,.0f}"
                               f"-{ELEVATION_RANGE_FT[1]:,.0f} ft"),
    "elevation_spike": (f"elevation_ft more than {ELEVATION_SPIKE_FT:,.0f} ft from its "
                        f"{SPIKE_WINDOW_DAYS}-day centered rolling median"),
    "elevation_off_series": (f"elevation_ft more than {ELEVATION_SERIES_FT:,.0f} ft from "
                             "the median of its whole series"),
}

SCREENED_CSV = "screened_out.csv"
SUMMARY_JSON = "screen_summary.json"


def _elevation_rules(elev: pd.DataFrame) -> pd.Series:
    """Rule name (or NA) per row of ``elev`` (in-range elevation rows), judged
    against the other rows of the same ``(source, reservoir_id)`` series."""
    out = pd.Series(pd.NA, index=elev.index, dtype="object")
    for _, sub in elev.groupby(["source", "reservoir_id"], sort=False):
        sub = sub.sort_values("datetime")
        s = sub.set_index("datetime")["value"]
        med = s.rolling(f"{SPIKE_WINDOW_DAYS}D", center=True, min_periods=1).median()
        spike = ((s - med).abs() > ELEVATION_SPIKE_FT).to_numpy()
        off = ((s - s.median()).abs() > ELEVATION_SERIES_FT).to_numpy()
        out.loc[sub.index[spike]] = "elevation_spike"
        out.loc[sub.index[off]] = "elevation_off_series"
    return out


def screen(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split ``df`` into ``(kept, screened_out)``. ``screened_out`` carries the
    canonical columns plus ``rule``; ``kept`` keeps the input's columns and order."""
    if df.empty:
        return df, df.assign(rule=pd.Series(dtype="string"))
    value = pd.to_numeric(df["value"], errors="coerce")
    var = df["variable"]
    rule = pd.Series(pd.NA, index=df.index, dtype="object")

    rule[(var == "storage_af") & (value < 0)] = "negative_storage"
    rule[(var == "release_cfs") & (value < 0)] = "negative_release"
    lo, hi = ELEVATION_RANGE_FT
    is_elev = (var == "elevation_ft") & value.notna()
    rule[is_elev & ((value < lo) | (value > hi))] = "elevation_out_of_range"

    in_range = is_elev & rule.isna()
    if in_range.any():
        elev = df.loc[in_range, ["source", "reservoir_id", "datetime"]].assign(
            value=value[in_range], datetime=pd.to_datetime(df.loc[in_range, "datetime"]))
        found = _elevation_rules(elev).dropna()
        rule[found.index] = found

    bad = rule.notna()
    return df[~bad], df[bad].assign(rule=rule[bad])


def write_report(screened: pd.DataFrame, audit_dir: Path) -> dict:
    """Write ``screened_out.csv`` + ``screen_summary.json``; return the summary
    (per-rule and per-reservoir counts)."""
    audit_dir = Path(audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    screened.to_csv(audit_dir / SCREENED_CSV, index=False)
    by_rule = screened["rule"].value_counts().to_dict() if len(screened) else {}
    by_res = (screened.groupby(["rule", "source", "reservoir_id"]).size()
              .reset_index(name="rows").to_dict(orient="records") if len(screened) else [])
    summary = {"rules": RULES, "screened_rows": len(screened),
               "by_rule": {k: int(v) for k, v in by_rule.items()},
               "by_reservoir": [{**r, "rows": int(r["rows"])} for r in by_res]}
    (audit_dir / SUMMARY_JSON).write_text(json.dumps(summary, indent=2))
    return summary


def summary_markdown(audit_dir: Path) -> str:
    """The screen summary as a Markdown section for ``summary-latest.md``
    (empty string when no screen ran)."""
    path = Path(audit_dir) / SUMMARY_JSON
    if not path.exists():
        return ""
    s = json.loads(path.read_text())
    lines = ["", "## Plausibility screen (#40)", "",
             (f"Rows removed from the deliverable: **{s['screened_rows']:,}** "
              f"(listed in `data/audit/{SCREENED_CSV}`)."), "",
             "| rule | test | rows |", "|---|---|--:|"]
    for rule, test in s["rules"].items():
        lines.append(f"| `{rule}` | {test} | {s['by_rule'].get(rule, 0):,} |")
    return "\n".join(lines) + "\n"
