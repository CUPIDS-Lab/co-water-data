"""Cross-check: telemetry discharge vs the diversion records of the same structure.

For each conveyance in the seed (a telemetry station of type ``Diversion Structure``
and its WDID), compare per month:

- ``divrec_af``: the structure's monthly **total diversion** record (the water class
  whose identifier is ``<wdid> Total (Diversion)``), in acre-feet; and
- ``telemetry_af``: the station's daily mean discharge (``DISCHRG``, cfs) summed over
  the month and converted at 1 cfs-day = 86,400 / 43,560 = 1.9835 acre-feet.

They should agree closely where the diversion record was computed from that gage
(Moffat Tunnel, water year 2024: within 0.3% every month). Large differences point
at a gage that measures only part of the structure, a record built from another
source, or a gap in the telemetry; ``complete_month`` says whether every day of the
month had a telemetry value. Informational: nothing here gates the pipeline.
"""
from __future__ import annotations

import pandas as pd

from dwr_structures import config, schema

TOTAL_DIVERSION = r"^\d{7} Total \(Diversions?\)$"


def monthly_divrec_totals(monthly: pd.DataFrame) -> pd.DataFrame:
    tot = monthly[monthly["wcIdentifier"].astype("string").str.match(TOTAL_DIVERSION, na=False)]
    return (tot.groupby(["wdid", "dataMeasDate"], as_index=False)["dataValue"].sum()
            .rename(columns={"dataMeasDate": "month", "dataValue": "divrec_af"}))


def monthly_telemetry(daily: pd.DataFrame) -> pd.DataFrame:
    df = daily.dropna(subset=["measValue"]).copy()
    df["month"] = df["measDate"].astype("string").str.slice(0, 7)
    g = (df.groupby(["abbrev", "month"], as_index=False)
         .agg(cfs_days=("measValue", "sum"), telemetry_days=("measDate", "nunique")))
    g["telemetry_af"] = g["cfs_days"].astype(float) * config.CFS_DAY_IN_AF
    return g.drop(columns="cfs_days")


def crosscheck(monthly: pd.DataFrame, telemetry: pd.DataFrame,
               conveyances: pd.DataFrame) -> pd.DataFrame:
    """One row per (WDID, station, month) present in both sources."""
    pairs = conveyances[["wdid", "abbrev"]].dropna().drop_duplicates()
    div = monthly_divrec_totals(monthly).merge(pairs, on="wdid")
    out = div.merge(monthly_telemetry(telemetry), on=["abbrev", "month"])
    out["days_in_month"] = pd.to_datetime(out["month"] + "-01").dt.days_in_month
    out["complete_month"] = out["telemetry_days"] == out["days_in_month"]
    out["diff_af"] = out["telemetry_af"] - out["divrec_af"]
    out["diff_pct"] = (out["diff_af"] / out["divrec_af"].where(out["divrec_af"] != 0)) * 100
    out[["telemetry_af", "diff_af", "diff_pct"]] = out[["telemetry_af", "diff_af",
                                                        "diff_pct"]].round(2)
    return schema.validate("conveyance_crosscheck", out)


def summarize(table: pd.DataFrame, tolerance_pct: float = 5.0) -> pd.DataFrame:
    """Per structure: months compared, complete months, months within ``tolerance_pct``."""
    if table.empty:
        return pd.DataFrame(columns=["wdid", "abbrev", "months", "complete_months",
                                     "within_tolerance", "median_abs_diff_pct"])
    t = table.copy()
    t["abs_pct"] = t["diff_pct"].astype(float).abs()
    t["ok"] = t["abs_pct"] <= tolerance_pct
    return (t.groupby(["wdid", "abbrev"], as_index=False)
            .agg(months=("month", "size"), complete_months=("complete_month", "sum"),
                 within_tolerance=("ok", "sum"), median_abs_diff_pct=("abs_pct", "median"))
            .round({"median_abs_diff_pct": 2}))
