"""Parse a DWR administrative-calls response (active or historical) into call rows.

Both endpoints return the same envelope — ``{PageNumber, PageCount, ResultCount,
ResultDateTime, ResultList: [...]}`` — and the same 25 fields per call, so one parser
serves both sources. A response split over several pages is saved as
``<name>.json`` plus ``<name>_p2.json``, ``<name>_p3.json``, …; ``parse`` reads them
all.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from admin_calls import schema

_INT = ("call_number",)
_NULLABLE_INT = ("division", "priority_order_number")
_FLOAT = ("location_stream_mile", "location_latitude", "location_longitude",
          "priority_admin_number", "bounding_latitude", "bounding_longitude")


def load_payload(path: Path) -> dict:
    """Read one saved response; a non-envelope body (DWR answers some errors with a
    bare string) is a parse failure, recorded by the clean step."""
    payload = json.loads(Path(path).read_text())
    if not isinstance(payload, dict) or "ResultList" not in payload:
        raise ValueError(f"not a DWR result envelope: {str(payload)[:200]!r}")
    return payload


def frame_from_records(records: list[dict]) -> pd.DataFrame:
    """DWR call records → a frame with exactly ``schema.CALL_COLUMNS``."""
    raw = pd.DataFrame.from_records(records or [])
    for col in schema.RAW_TO_COLUMN:
        if col not in raw.columns:
            raw[col] = None
    df = raw[list(schema.RAW_TO_COLUMN)].rename(columns=schema.RAW_TO_COLUMN)

    # Text: strip, and treat an empty string as missing.
    for col in df.columns:
        if col in _INT or col in _NULLABLE_INT or col in _FLOAT:
            continue
        s = df[col].astype("string").str.strip()
        df[col] = s.mask(s == "")
    df["call_number"] = pd.to_numeric(df["call_number"], errors="raise").astype("int64")
    for col in _NULLABLE_INT:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    for col in _FLOAT:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    # Dates. DWR timestamps carry a local UTC offset (-06:00 / -07:00); the first 10
    # characters are the local calendar date, which is the day a call was set in the
    # basin (converting to UTC first would roll an evening release into the next day).
    df["priority_date"] = df["priority_date"].str[:10]
    df["set_date"] = df["set_at"].str[:10]
    df["released_date"] = df["released_at"].str[:10]
    df["is_active"] = df["released_at"].isna().astype(bool)

    df = schema.redact_well_names(df)
    return df[schema.CALL_COLUMNS].sort_values("call_number").reset_index(drop=True)


def page_paths(path: Path) -> list[Path]:
    """Page 1 plus any further pages saved beside it, in page order."""
    path = Path(path)
    extra = sorted(path.parent.glob(f"{path.stem}_p*.json"),
                   key=lambda p: int(p.stem.rsplit("_p", 1)[1]))
    return [path, *extra]


def parse(path: Path, artifact) -> pd.DataFrame:
    """Saved response (all pages) → canonical frame with ``schema.LONG_COLUMNS``."""
    records: list[dict] = []
    for p in page_paths(path):
        records.extend(load_payload(p)["ResultList"] or [])
    df = frame_from_records(records)
    df.insert(0, "vintage", artifact.vintage)
    df.insert(0, "source", artifact.source)
    return df[schema.LONG_COLUMNS]
