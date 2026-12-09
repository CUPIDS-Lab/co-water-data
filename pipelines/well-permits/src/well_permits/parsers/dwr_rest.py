"""DWR REST ``wellpermits/wellpermit`` pages → DataFrame.

A page is ``{"PageNumber", "PageCount", "ResultCount", "ResultDateTime",
"ResultList": [...]}``. Only the requested ``fields=`` come back, but the parser
still keeps exactly the expected columns and drops anything else, so a change on
DWR's side can't slip a new column into the published table.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

INT_COLS = ["division", "waterDistrict"]
FLOAT_COLS = ["latitude", "longitude", "elevation", "depthTotal", "topPerforatedCasing",
              "bottomPerforatedCasing", "pumpTestYield", "staticWaterLevel"]
DATE_COLS = ["dateApplicationReceived", "datePermitIssued", "datePermitExpires",
             "dateWellCompleted", "datePumpInstalled", "date1stBeneficialUse",
             "dateWellPlugged", "staticWaterLevelDate"]


def read_page(path: Path) -> list[dict]:
    payload = json.loads(Path(path).read_text())
    if isinstance(payload, str):           # DWR error string saved by mistake
        raise ValueError(f"not a result page: {payload[:80]}")  # noqa: TRY004
    return payload.get("ResultList", [])


def parse(path: Path, columns: list[str]) -> pd.DataFrame:
    """Parse one page into ``columns`` (the source's fetch list)."""
    rows = read_page(path)
    df = pd.DataFrame(rows).reindex(columns=columns)
    df = personal_info.drop_personal(df)   # safety net; the fetch list is already clean
    for col in df.columns:
        if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
            df[col] = df[col].replace("", pd.NA)
    for col in INT_COLS:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    for col in FLOAT_COLS:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in DATE_COLS:
        if col in df:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    if "modified" in df:
        df["modified"] = pd.to_datetime(df["modified"], errors="coerce")
    return df
