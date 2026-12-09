"""Helpers shared by the two water-rights parsers."""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from water_rights import privacy

#: DWR's "no date" sentinel (seen on priorAdjudicationDate when there is none).
NO_DATE = "0001-01-01"


def load_rows(paths: Iterable[Path]) -> list[dict]:
    """Read the ``ResultList`` rows of every saved page, applying the privacy rule
    again (idempotent) so a raw file from any origin is safe to parse."""
    rows: list[dict] = []
    for p in paths:
        payload = json.loads(Path(p).read_text())
        if not isinstance(payload, dict) or "ResultList" not in payload:
            raise ValueError(f"{p}: not a CDSS response envelope (no ResultList)")
        rows.extend(privacy.minimize_record(r) for r in payload["ResultList"])
    return rows


def to_date(s: pd.Series) -> pd.Series:
    """ISO timestamp with offset → local calendar date ``YYYY-MM-DD`` (string).

    DWR dates are local midnight with a -06:00/-07:00 offset; the first ten
    characters are the decreed date. Converting to UTC would shift none of them,
    but keeping the string avoids pandas' 1677 lower bound and the sentinel."""
    out = s.astype("string").str.slice(0, 10)
    return out.where(out.notna() & (out != NO_DATE) & (out != ""), pd.NA).astype(object)


def to_bool_yes_no(s: pd.Series) -> pd.Series:
    m = s.astype("string").str.strip().str.lower().map({"yes": True, "no": False})
    return m.astype("boolean")


def blank_to_na(s: pd.Series) -> pd.Series:
    out = s.astype("string").str.strip()
    return out.where(out.notna() & (out != ""), pd.NA).astype(object)


def structure_frame(raw: pd.DataFrame, name_field: str) -> pd.DataFrame:
    """The structure attributes carried on each row (one row per input row)."""
    return pd.DataFrame({
        "wdid": raw["wdid"].astype(str),
        "structure_name": blank_to_na(raw[name_field]),
        "structure_type": blank_to_na(raw["structureType"]),
        "privacy_redacted": raw["structureType"].map(privacy.is_well).astype(bool),
        "water_source": blank_to_na(raw["waterSource"]),
        "gnis_id": blank_to_na(raw["gnisId"]),
        "stream_mile": pd.to_numeric(raw["streamMile"], errors="coerce"),
        "division": pd.to_numeric(raw["division"], errors="coerce").astype("Int64"),
        "water_district": pd.to_numeric(raw["waterDistrict"], errors="coerce").astype("Int64"),
        "county": blank_to_na(raw["county"]),
        "latitude": pd.to_numeric(raw["latitude"], errors="coerce"),
        "longitude": pd.to_numeric(raw["longitude"], errors="coerce"),
        "coord_precision_deg": raw["structureType"].map(
            lambda t: privacy.COORD_PRECISION_DEG if privacy.is_well(t) else None).astype(float),
        "location_accuracy": blank_to_na(raw["locationAccuracy"]),
        "last_modified": raw["lastModified"].astype("string").astype(object),
    })
