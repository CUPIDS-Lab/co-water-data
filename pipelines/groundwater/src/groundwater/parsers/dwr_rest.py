"""DWR REST groundwater pages → DataFrame.

A page is ``{"PageNumber", "PageCount", "ResultCount", "ResultDateTime",
"ResultList": [...]}``. The parser keeps exactly the table's fetch columns and drops
anything else (``drop_personal`` as a safety net), so a change on DWR's side can't
slip a new column into the published table.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

INT_COLS = ["wellId", "division", "waterDistrict", "porCount"]
FLOAT_COLS = ["latitude", "longitude", "elevation", "wellDepth", "topPerforatedCasing",
              "bottomPerforatedCasing", "baseOfGrout", "waterLevelDepth", "waterLevelElevation",
              "depthToWater", "measuringPointAboveLandSurface", "depthWaterBelowLandSurface",
              "elevationOfWater", "delta", "logTop", "logBottom", "logSwl",
              "gLogTopDepth", "gLogBaseDepth", "gLogTopElev", "gLogBaseElev", "gLogThickness"]
# Day-grain dates. DWR stamps measurements at local midnight with an offset
# (``1983-05-26T00:00:00-06:00``); the first ten characters are the local date.
DATE_COLS = ["measurementDate", "porStart", "porEnd", "logDate"]


def read_page(path: Path) -> list[dict]:
    payload = json.loads(Path(path).read_text())
    if isinstance(payload, str):
        raise ValueError(f"not a result page: {payload[:80]}")  # noqa: TRY004
    return payload.get("ResultList", [])


def parse(path: Path, columns: list[str]) -> pd.DataFrame:
    return _typed(pd.DataFrame(read_page(path)).reindex(columns=columns))


def parse_empty(columns: list[str]) -> pd.DataFrame:
    """A zero-row frame with the same columns and types as :func:`parse`."""
    return _typed(pd.DataFrame(columns=columns))


def retype(df: pd.DataFrame) -> pd.DataFrame:
    """Apply :func:`parse`'s types to columns read back from a published CSV."""
    return _typed(df.copy())


def _typed(df: pd.DataFrame) -> pd.DataFrame:
    df = personal_info.drop_personal(df)
    for col in df.columns:
        if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
            df[col] = df[col].replace("", pd.NA)
    for col in INT_COLS:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    for col in FLOAT_COLS:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    for col in DATE_COLS:
        if col in df:
            df[col] = pd.to_datetime(df[col].astype("string").str[:10], errors="coerce").dt.date
    if "modified" in df:
        df["modified"] = pd.to_datetime(df["modified"].astype("string").str[:19], errors="coerce")
    return df
