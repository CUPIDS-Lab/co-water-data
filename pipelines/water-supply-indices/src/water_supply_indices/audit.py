"""Audit: is the SWSI current, complete and in range; what do the plans show.

All checks are informational; key and column failures stop a table earlier, in
``schema.validate``.

- **Currency:** the latest report month of each SWSI table and how many months it
  lags the run. (On 2026-12-09 the published SWSI ends at 2025-06.)
- **Completeness:** basin-months and HUC-months missing between the first and the
  latest report month.
- **Range:** SWSI outside -4.17..4.17, NEP outside 0..100.
- **Crosswalk:** every SWSI basin maps to a DWR division and to snowpack basins.
- **Plans:** counts by status and type, plans expiring within 30 days of the
  snapshot, plans with no WDID, and WDIDs whose district disagrees with
  ``water_district``.
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import reference

from water_supply_indices import clean, config, schema


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def _months(df: pd.DataFrame) -> pd.Series:
    return df["report_year"].astype(int) * 12 + df["report_month"].astype(int) - 1


def currency(df: pd.DataFrame, today: _dt.date) -> dict:
    m = _months(df)
    last = int(m.max())
    return {"first": f"{int(m.min()) // 12}-{int(m.min()) % 12 + 1:02d}",
            "latest": f"{last // 12}-{last % 12 + 1:02d}",
            "months_behind": today.year * 12 + today.month - 1 - last}


def missing_months(df: pd.DataFrame, unit: str) -> dict:
    """Units (basins or HUCs) with report months missing inside the published span."""
    m = _months(df)
    span = set(range(int(m.min()), int(m.max()) + 1))
    out = {}
    for u, months in m.groupby(df[unit]):
        gap = sorted(span - set(months))
        if gap:
            out[str(u)] = [f"{g // 12}-{g % 12 + 1:02d}" for g in gap[:12]] + (
                ["..."] if len(gap) > 12 else [])
    return out


def out_of_range(df: pd.DataFrame) -> dict:
    lo, hi = schema.SWSI_RANGE
    res = {}
    if "swsi" in df:
        res["swsi"] = int(((df["swsi"] < lo - 1e-9) | (df["swsi"] > hi + 1e-9)).sum())
    for col in [c for c in df.columns if c.endswith("nep")]:
        res[col] = int(((df[col] < 0) | (df[col] > 100)).sum())
    return res


def crosswalk() -> dict:
    b = clean.basins()
    return {"swsi_basins": len(b), "divisions": sorted(b["division"].tolist()),
            "without_snowpack_basin": b.loc[b["snowpack_basins"] == "", "basin"].tolist()}


def plans(df: pd.DataFrame) -> dict:
    snap = pd.to_datetime(df["snapshot_date"]).iloc[0]
    exp = pd.to_datetime(df["expiration_date"], errors="coerce")
    soon = df[(exp >= snap) & (exp <= snap + pd.Timedelta(days=30))]
    wdid = df["wdid"].astype("string").fillna("")
    has = wdid != ""
    district = pd.to_numeric(wdid.map(lambda w: reference.water_district_of_wdid(w) if w else None),
                             errors="coerce").astype("Int64")
    mismatch = has & district.notna() & (district != df["water_district"])
    return {"plans": len(df), "plan_ids": int(df["plan_id"].nunique()),
            "by_status": {str(k): int(v) for k, v in df["plan_status"].value_counts().items()},
            "by_type": {str(k): int(v) for k, v in df["plan_type"].value_counts().items()},
            "expiring_within_30_days": len(soon),
            "without_wdid": int((~has).sum()),
            "wdid_district_mismatch": int(mismatch.fillna(False).sum())}


def summary(frames: dict[str, pd.DataFrame], today: _dt.date | None = None,
            snapshot_note: str = "") -> str:
    """Markdown report -> ``data/audit/summary-<ts>.md`` (also returned); JSON beside it."""
    today = today or _dt.datetime.now(_dt.UTC).date()
    report: dict = {"crosswalk": crosswalk()}
    L = [f"# water-supply-indices audit — {_ts()}", "", "## Tables", "",
         ("| table | rows | latest report month | months behind | missing unit-months "
          "| SWSI blank (no index that month) |"),
         "|---|--:|---|--:|--:|--:|"]
    for name, unit in (("swsi_basin", "basin"), ("swsi_huc", "huc8"),
                       ("swsi_components", None)):
        if name not in frames:
            continue
        df = frames[name]
        cur = currency(df, today)
        # components come and go with the season, so gaps are checked on basins and HUCs only
        gaps = missing_months(df, unit) if unit else {}
        blank = int(df["swsi"].isna().sum()) if "swsi" in df else 0
        report[name] = {"currency": cur, "missing_months": gaps, "out_of_range": out_of_range(df),
                        "swsi_blank": blank}
        n_gaps = sum(len(v) for v in gaps.values()) if unit else "n/a"
        L.append(f"| `{name}` | {len(df):,} | {cur['latest']} | {cur['months_behind']} "
                 f"| {n_gaps} | {blank if 'swsi' in df else ''} |")
    if "swsp_plans" in frames:
        L.append(f"| `swsp_plans` | {len(frames['swsp_plans']):,} | | | | |")
    rng = {k: v["out_of_range"] for k, v in report.items() if isinstance(v, dict)
           and "out_of_range" in v}
    L += ["", "## Range checks", "", f"Rows out of range: `{json.dumps(rng)}`"]
    if "swsi_basin" in report and report["swsi_basin"]["currency"]["months_behind"] > 2:
        c = report["swsi_basin"]["currency"]
        L += ["", (f"> The published SWSI ends at **{c['latest']}**, {c['months_behind']} "
                   "months before this run. The dataset's `rowsUpdatedAt` can be newer than "
                   "its data.")]
    if "swsp_plans" in frames:
        report["swsp_plans"] = p = plans(frames["swsp_plans"])
        L += ["", "## Substitute water supply plans", "",
              f"- Active plan rows: **{p['plans']}** ({p['plan_ids']} plan ids)",
              "- By status: " + ", ".join(f"{k} {v}" for k, v in p["by_status"].items()),
              f"- Expiring within 30 days of the snapshot: **{p['expiring_within_30_days']}**",
              (f"- Without a WDID: {p['without_wdid']}; WDID district disagrees with "
               f"`water_district`: {p['wdid_district_mismatch']}")]
    if snapshot_note:
        L += ["", f"- Snapshot: {snapshot_note}"]
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    (config.AUDIT / "audit.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    return text
