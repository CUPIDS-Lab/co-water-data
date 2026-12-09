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
- ``storage_above_capacity`` (#134) — ``storage_af`` more than
  :data:`CAPACITY_TOLERANCE` above the reservoir's capacity in
  ``data/lookups/reservoir_capacities.csv``: the National Inventory of Dams
  maximum storage, i.e. the water below the highest attainable pool **including
  flood surcharge**, so real flood-pool storage passes. The margin allows for
  capacity tables that differ from the dam register's figure (resurveys,
  sediment). Reservoirs without a capacity are not checked by this rule.
- ``storage_from_screened_elevation`` (#134) — ``storage_af`` on a day whose
  ``elevation_ft`` from the same source and reservoir was screened as
  ``elevation_spike`` or ``elevation_off_series``, or as out of range **above**
  the range. The agencies compute storage from the pool elevation through a
  capacity table, so a garbage elevation gives a garbage storage for that day
  (Dillon: 70,235 ft and 20.3 million acre-ft on the same days). Elevations
  *below* the range are gage heights, not errors, so their days keep their
  storage.

Missing values (NA) are never screened: absence is already recorded as NA.

**Flat-lined storage is reported, not removed** (#134). A gauge that stops
updating repeats one value for days (DWR Bear Creek reads exactly 41,932 acre-ft
from 2005-04-15 to 2005-05-12, against a normal pool of 2,000), but real
reservoirs also hold one value for days: a full reservoir at its spillway crest,
an empty one, or a small one reported in whole acre-feet (Boss Lake). No rule
separates the two without removing real data, so :func:`flat_storage_runs`
lists every run of at least :data:`FLAT_RUN_DAYS` identical daily storage values
above the reservoir's normal-pool storage (+10%) in
``data/audit/flat_storage_runs.csv`` for review; the values stay published.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

ELEVATION_RANGE_FT = (3_000.0, 12_500.0)
ELEVATION_SPIKE_FT = 200.0
ELEVATION_SERIES_FT = 1_000.0
SPIKE_WINDOW_DAYS = 31
CAPACITY_TOLERANCE = 0.10
FLAT_RUN_DAYS = 7
# Elevation rules whose rows mark a bad reading (not a gage height); storage on
# the same day is screened too.
_BAD_ELEVATION_RULES = ("elevation_spike", "elevation_off_series")

RULES = {
    "negative_storage": "storage_af < 0",
    "negative_release": "release_cfs < 0",
    "elevation_out_of_range": (f"elevation_ft outside {ELEVATION_RANGE_FT[0]:,.0f}"
                               f"-{ELEVATION_RANGE_FT[1]:,.0f} ft"),
    "elevation_spike": (f"elevation_ft more than {ELEVATION_SPIKE_FT:,.0f} ft from its "
                        f"{SPIKE_WINDOW_DAYS}-day centered rolling median"),
    "elevation_off_series": (f"elevation_ft more than {ELEVATION_SERIES_FT:,.0f} ft from "
                             "the median of its whole series"),
    "storage_above_capacity": (f"storage_af more than {CAPACITY_TOLERANCE:.0%} above the "
                               "reservoir's capacity (NID maximum storage, "
                               "data/lookups/reservoir_capacities.csv)"),
    "storage_from_screened_elevation": ("storage_af on a day whose elevation_ft (same source "
                                        "and reservoir) was screened as a spike, off its "
                                        f"series, or above {ELEVATION_RANGE_FT[1]:,.0f} ft"),
}

Capacities = dict[tuple[str, str], float]


def load_capacities(path: Path) -> Capacities:
    """``(source, reservoir_id) -> capacity_af`` from ``reservoir_capacities.csv``
    (rows with a blank capacity are left out; a missing file gives ``{}``)."""
    return _load_column(path, ("capacity_af",))


def load_normal_storage(path: Path) -> Capacities:
    """``(source, reservoir_id) -> normal-pool storage`` (the larger of the DWR and
    NID figures) from ``reservoir_capacities.csv``; used by :func:`flat_storage_runs`."""
    return _load_column(path, ("dwr_normal_storage_af", "nid_normal_storage_af"))


def _load_column(path: Path, columns: tuple[str, ...]) -> Capacities:
    path = Path(path)
    if not path.exists():
        return {}
    out: Capacities = {}
    with path.open(newline="") as fh:
        for r in csv.DictReader(fh):
            vals = [float(r[c]) for c in columns if (r.get(c) or "").strip()]
            if vals and max(vals) > 0:
                out[(r["source"], r["reservoir_id"])] = max(vals)
    return out

SCREENED_CSV = "screened_out.csv"
SUMMARY_JSON = "screen_summary.json"
FLAT_RUNS_CSV = "flat_storage_runs.csv"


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


def screen(df: pd.DataFrame, capacities: Capacities | None = None
           ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split ``df`` into ``(kept, screened_out)``. ``screened_out`` carries the
    canonical columns plus ``rule``; ``kept`` keeps the input's columns and order.
    ``capacities`` (``load_capacities``) enables ``storage_above_capacity``."""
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

    is_storage = (var == "storage_af") & value.notna()
    if capacities:
        cap = pd.Series([capacities.get(k) for k in zip(df["source"], df["reservoir_id"])],
                        index=df.index, dtype="float64")
        above = is_storage & rule.isna() & (value > cap * (1 + CAPACITY_TOLERANCE))
        rule[above] = "storage_above_capacity"

    bad_elev = (var == "elevation_ft") & (rule.isin(_BAD_ELEVATION_RULES)
                                          | ((rule == "elevation_out_of_range") & (value > hi)))
    if bad_elev.any():
        day = pd.to_datetime(df["datetime"]).dt.normalize()
        key = pd.MultiIndex.from_arrays([df["source"], df["reservoir_id"], day])
        bad_days = set(key[bad_elev.to_numpy()])
        same_day = pd.Series(key.isin(bad_days), index=df.index)
        rule[is_storage & rule.isna() & same_day] = "storage_from_screened_elevation"

    bad = rule.notna()
    return df[~bad], df[bad].assign(rule=rule[bad])


FLAT_RUN_COLUMNS = ["source", "reservoir_id", "reservoir_name", "start", "end", "days",
                    "storage_af", "normal_storage_af"]


def flat_storage_runs(df: pd.DataFrame, normal_storage: Capacities) -> pd.DataFrame:
    """Runs of at least :data:`FLAT_RUN_DAYS` consecutive identical daily
    ``storage_af`` values above the reservoir's normal-pool storage (+10%).
    Consecutive means adjacent rows of the series (a missing day does not break
    a run). Reported for review; nothing is removed."""
    st = df[(df["variable"] == "storage_af") & df["value"].notna()]
    rows = []
    for (src, rid), g in st.groupby(["source", "reservoir_id"], sort=True):
        normal = normal_storage.get((src, rid))
        if normal is None:
            continue
        g = g.sort_values("datetime")
        v = pd.to_numeric(g["value"])
        run = (v != v.shift()).cumsum()
        for _, r in g.assign(value=v).groupby(run, sort=False):
            val = float(r["value"].iloc[0])
            if len(r) >= FLAT_RUN_DAYS and val > normal * (1 + CAPACITY_TOLERANCE):
                rows.append({"source": src, "reservoir_id": rid,
                             "reservoir_name": r["reservoir_name"].iloc[0],
                             "start": pd.Timestamp(r["datetime"].iloc[0]).date().isoformat(),
                             "end": pd.Timestamp(r["datetime"].iloc[-1]).date().isoformat(),
                             "days": len(r), "storage_af": val, "normal_storage_af": normal})
    return pd.DataFrame(rows, columns=FLAT_RUN_COLUMNS)


def write_flat_runs(runs: pd.DataFrame, audit_dir: Path) -> None:
    """Write ``flat_storage_runs.csv`` and add its count to ``screen_summary.json``."""
    audit_dir = Path(audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    runs.to_csv(audit_dir / FLAT_RUNS_CSV, index=False)
    path = audit_dir / SUMMARY_JSON
    if path.exists():
        summary = json.loads(path.read_text())
        summary["flat_storage_runs"] = len(runs)
        path.write_text(json.dumps(summary, indent=2))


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
    lines = ["", "## Plausibility screen (#40, #134)", "",
             (f"Rows removed from the deliverable: **{s['screened_rows']:,}** "
              f"(listed in `data/audit/{SCREENED_CSV}`)."), "",
             "| rule | test | rows |", "|---|---|--:|"]
    for rule, test in s["rules"].items():
        lines.append(f"| `{rule}` | {test} | {s['by_rule'].get(rule, 0):,} |")
    if "flat_storage_runs" in s:
        lines += ["", (f"Flat-lined storage runs ({FLAT_RUN_DAYS}+ identical days above the "
                       f"normal pool), kept but listed for review in "
                       f"`data/audit/{FLAT_RUNS_CSV}`: **{s['flat_storage_runs']:,}**.")]
    return "\n".join(lines) + "\n"
