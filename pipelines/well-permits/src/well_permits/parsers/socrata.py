"""Socrata ``4rcf-bncv`` (Ground Water Commission final permits) → DataFrame."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

NUM_COLS = ["permit_no", "div", "wd", "appropriation", "pump_rate", "acres",
            "commingled_approp", "commingled_acres", "expacres_acres", "expacres_approp"]
DATE_COLS = ["date_issued", "date_amended", "priority_date", "expacres_priority"]


def parse(path: Path, columns: list[str]) -> pd.DataFrame:
    rows = json.loads(Path(path).read_text())
    df = pd.DataFrame(rows).reindex(columns=columns)
    df = personal_info.drop_personal(df, socrata=True)
    if "more_information" in df:      # Socrata url type: {"url": "..."}
        df["more_information"] = df["more_information"].map(
            lambda v: v.get("url") if isinstance(v, dict) else v)
    for col in NUM_COLS:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ("permit_no", "div", "wd"):
        if col in df:
            df[col] = df[col].astype("Int64")
    for col in DATE_COLS:
        if col in df:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df
