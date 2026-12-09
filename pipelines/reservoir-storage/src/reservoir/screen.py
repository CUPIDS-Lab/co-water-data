"""Plausibility screen: quarantine physically impossible values before publishing (#40),
and reclassify CDSS gage heights reported under ``ELEV`` (#133).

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
  :data:`ELEVATION_RANGE_FT` that is not reclassified as a gage height (below).
  Every reservoir in the seed sits between Lake Powell (dead pool 3,370 ft) and
  the highest Colorado reservoirs (under 12,000 ft); Colorado's lowest point is
  3,317 ft. Values above the range are garbage (70,235 ft); values below it that
  do not pass the gage-height tests are isolated zeros, placeholder runs, or
  daily means of a day that mixes stage and elevation readings (1,000-3,000 ft).
- ``gage_height_spike`` (#133) — a reclassified gage height more than
  :data:`GAGE_HEIGHT_SPIKE_FT` from the centered rolling median of the other
  gage heights of its series (:data:`SPIKE_WINDOW_DAYS` days).
- ``gage_height_off_series`` (#133) — a reclassified gage height more than
  :data:`GAGE_HEIGHT_SERIES_FT` from the median of all the gage heights of its
  series. A stage cannot move further than the reservoir is deep, and a
  station's median stage lies inside its own pool's range. This catches sustained offsets the rolling median follows
  (Upper Blue reads 356-998 ft for weeks at a time in 1990-2002 against a
  median stage of about 50 ft; Lake Minnequa reads -385 ft for 37 days in 2024).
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

**Gage heights are reclassified, not removed** (#133). Many CDSS stations report
the reservoir's **stage** (water level on a local gage datum, about -100 to
+350 ft) under the same ``ELEV`` parameter as true pool elevations, some for
their whole record and some for part of it (Cheesman until 2012). A DWR
``elevation_ft`` value below :data:`ELEVATION_RANGE_FT` is published as
``gage_height_ft`` (concept ``reservoir.gage_height_ft``) when it lies in
:data:`GAGE_HEIGHT_RANGE_FT` and belongs to a run of at least
:data:`GAGE_HEIGHT_MIN_RUN` consecutive below-range values of its series that
are not all identical. The run test classifies each **period** of a mixed series
(Upper Blue, Cheesman) and leaves isolated zeros inside an elevation series
screened; the not-all-identical test leaves stuck placeholder runs (DWR
Horsetooth reads exactly 0 for 44 days in 1997) screened. Gage heights are on
each station's own datum and are not comparable across reservoirs.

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
GAGE_HEIGHT_RANGE_FT = (-500.0, 1_000.0)
GAGE_HEIGHT_MIN_RUN = 30
GAGE_HEIGHT_SPIKE_FT = 100.0
GAGE_HEIGHT_SERIES_FT = 300.0
GAGE_HEIGHT = {"variable": "gage_height_ft", "unit": "ft", "concept": "reservoir.gage_height_ft"}
# Elevation rules whose rows mark a bad reading (not a gage height); storage on
# the same day is screened too.
_BAD_ELEVATION_RULES = ("elevation_spike", "elevation_off_series")

RULES = {
    "negative_storage": "storage_af < 0",
    "negative_release": "release_cfs < 0",
    "elevation_out_of_range": (f"elevation_ft outside {ELEVATION_RANGE_FT[0]:,.0f}"
                               f"-{ELEVATION_RANGE_FT[1]:,.0f} ft and not a gage height"),
    "gage_height_spike": (f"gage height more than {GAGE_HEIGHT_SPIKE_FT:,.0f} ft from its "
                          f"{SPIKE_WINDOW_DAYS}-day centered rolling median"),
    "gage_height_off_series": (f"gage height more than {GAGE_HEIGHT_SERIES_FT:,.0f} ft from "
                               "the median of its series' gage heights"),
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


def _gage_heights(low: pd.DataFrame) -> pd.Series:
    """Per row of ``low`` (DWR elevation rows below the range, with every other
    non-null elevation row of the same series marked ``below=False``): ``"gage"``
    (publish as gage height), ``"gage_height_spike"``, or NA (stays out of range)."""
    out = pd.Series(pd.NA, index=low.index, dtype="object")
    glo, ghi = GAGE_HEIGHT_RANGE_FT
    for _, sub in low.groupby(["source", "reservoir_id"], sort=False):
        sub = sub.sort_values("datetime")
        run = (sub["below"] != sub["below"].shift()).cumsum()
        size = sub.groupby(run)["value"].transform("size")
        varied = sub.groupby(run)["value"].transform("nunique") > 1
        cand = sub["below"] & (size >= GAGE_HEIGHT_MIN_RUN) & varied \
            & sub["value"].between(glo, ghi)
        if not cand.any():
            continue
        s = sub.loc[cand].set_index("datetime")["value"]
        med = s.rolling(f"{SPIKE_WINDOW_DAYS}D", center=True, min_periods=1).median()
        spike = ((s - med).abs() > GAGE_HEIGHT_SPIKE_FT).to_numpy()
        off = ((s - s.median()).abs() > GAGE_HEIGHT_SERIES_FT).to_numpy()
        idx = sub.index[cand.to_numpy()]
        out.loc[idx] = "gage"
        out.loc[idx[spike]] = "gage_height_spike"
        out.loc[idx[off]] = "gage_height_off_series"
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

    gage = pd.Series(False, index=df.index)
    dwr_elev = is_elev & (df["source"] == "dwr_cdss")
    if (dwr_elev & (value < lo)).any():
        low = df.loc[dwr_elev, ["source", "reservoir_id"]].assign(
            datetime=pd.to_datetime(df.loc[dwr_elev, "datetime"]),
            value=value[dwr_elev], below=(value[dwr_elev] < lo))
        found = _gage_heights(low).dropna()
        gage[found.index[found == "gage"]] = True
        rule[gage] = pd.NA
        for name in ("gage_height_spike", "gage_height_off_series"):
            rule[found.index[found == name]] = name

    in_range = is_elev & rule.isna() & ~gage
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
    kept = df[~bad]
    if gage.any():
        kept = kept.copy()
        for col, val in GAGE_HEIGHT.items():
            kept.loc[gage[~bad], col] = val
    return kept, df[bad].assign(rule=rule[bad])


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


def write_report(screened: pd.DataFrame, audit_dir: Path,
                 kept: pd.DataFrame | None = None) -> dict:
    """Write ``screened_out.csv`` + ``screen_summary.json``; return the summary
    (per-rule and per-reservoir counts, and, given ``kept``, the gage heights
    reclassified from ``ELEV`` per reservoir)."""
    audit_dir = Path(audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    screened.to_csv(audit_dir / SCREENED_CSV, index=False)
    by_rule = screened["rule"].value_counts().to_dict() if len(screened) else {}
    by_res = (screened.groupby(["rule", "source", "reservoir_id"]).size()
              .reset_index(name="rows").to_dict(orient="records") if len(screened) else [])
    summary = {"rules": RULES, "screened_rows": len(screened),
               "by_rule": {k: int(v) for k, v in by_rule.items()},
               "by_reservoir": [{**r, "rows": int(r["rows"])} for r in by_res]}
    if kept is not None:
        gh = kept[kept["variable"] == GAGE_HEIGHT["variable"]]
        summary["gage_height_rows"] = len(gh)
        summary["gage_height_by_reservoir"] = {
            str(k): int(v) for k, v in gh.groupby("reservoir_id").size().items()}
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
    if "gage_height_rows" in s:
        lines += ["", (f"Gage heights reported under CDSS `ELEV`, published as `gage_height_ft` "
                       f"(#133): **{s['gage_height_rows']:,}** rows at "
                       f"{len(s['gage_height_by_reservoir'])} reservoirs.")]
    if "flat_storage_runs" in s:
        lines += ["", (f"Flat-lined storage runs ({FLAT_RUN_DAYS}+ identical days above the "
                       f"normal pool), kept but listed for review in "
                       f"`data/audit/{FLAT_RUNS_CSV}`: **{s['flat_storage_runs']:,}**.")]
    return "\n".join(lines) + "\n"
