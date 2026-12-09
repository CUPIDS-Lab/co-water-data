"""The output contract: one CSV per table, with declared columns, types and key.

Column names are DWR's own (``abbrev``, ``parameter``, ``measDate`` ...), with
``latdecdeg`` / ``longdecdeg`` renamed ``latitude`` / ``longitude`` (the names
``co_pipeline_core.personal_info.generalize_coords`` works on). Added columns:
``scope`` / ``scope_basis`` (from the committed series seed), ``divisionName`` /
``waterDistrictName`` (``co_pipeline_core.reference``, #122), ``coord_precision_deg``
(#93) and ``in_reference`` (the parameter code is in DWR's ``telemetryparams`` list).
"""
from __future__ import annotations

import pandas as pd
from co_pipeline_core import personal_info

TABLES: dict[str, dict] = {
    "stations": {
        "columns": ["abbrev", "stationName", "stationType", "structureType", "dataSourceAbbrev",
                    "wdid", "usgsStationId", "division", "divisionName", "waterDistrict",
                    "waterDistrictName", "county", "waterSource", "gnisId", "streamMile",
                    "latitude", "longitude", "coord_precision_deg", "locationAccuracy",
                    "thirdParty", "modified"],
        "key": ["abbrev"],
    },
    "series": {
        "columns": ["abbrev", "parameter", "parameterUnit", "parameterPorStart", "parameterPorEnd",
                    "stationType", "dataSourceAbbrev", "scope", "scope_basis"],
        "key": ["abbrev", "parameter"],
    },
    "parameters": {
        "columns": ["parameter", "in_reference", "units", "series", "series_in_scope", "stations",
                    "station_types"],
        "key": ["parameter"],
    },
    "telemetry_daily": {
        "columns": ["abbrev", "parameter", "measDate", "measValue", "measUnit", "flagA", "flagB",
                    "measCount", "modified"],
        "key": ["abbrev", "parameter", "measDate"],
    },
    # hourly values (#153): one file per water year under telemetry_hourly/; measDate is
    # "YYYY-MM-DD HH:MM" as DWR publishes it
    "telemetry_hourly": {
        "columns": ["abbrev", "parameter", "measDate", "measValue", "measUnit", "flagA", "flagB",
                    "measCount", "modified"],
        "key": ["abbrev", "parameter", "measDate"],
    },
    # one-time archive snapshots (--archive)
    "discharge_measurements": {
        "columns": ["abbrev", "measNo", "measDateTime", "discharge", "gageHeight", "gageHeightChange",
                    "shiftAdjustment", "percentDifference", "meanVelocity", "sectionArea",
                    "channelWidth", "measDuration", "measMethod", "measSections", "meterNo",
                    "division", "waterDistrict", "county", "modified"],
        "key": None,          # DWR repeats a measNo at a station; kept as published
    },
    "rating_tables": {"columns": ["ratingTableName", "point", "X", "Y"],
                      "key": None},
    "shift_curves": {"columns": ["shiftCurveName", "point", "X", "Y"], "key": None},
}

ENDPOINT_TABLE = {
    "datatypes": "series",          # also builds stations and parameters
    "daily": "telemetry_daily",
    "dischargemeasurements": "discharge_measurements",
    "ratingtables": "rating_tables",
    "shiftcurves": "shift_curves",
}

REQUIRED = ["stations", "series", "parameters", "telemetry_daily"]
#: Tables written as one file per partition by their own mode, not by ``clean.run``
#: (``telemetry_hourly/wy<YYYY>.csv``, ``--hourly``).
PARTITIONED = {"telemetry_hourly"}

INT_COLUMNS = {"division", "waterDistrict", "measCount", "measSections", "series",
               "series_in_scope", "stations", "point"}
FLOAT_COLUMNS = {"streamMile", "latitude", "longitude", "coord_precision_deg", "measValue",
                 "discharge", "gageHeight", "gageHeightChange", "shiftAdjustment",
                 "percentDifference", "meanVelocity", "sectionArea", "channelWidth",
                 "measDuration", "X", "Y"}
TEXT_CODES = {"abbrev", "wdid", "gnisId", "usgsStationId", "measNo"}

for _spec in TABLES.values():
    personal_info.check_fields(_spec["columns"], mixed=True)


def coerce(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Order the declared columns and give them stable types."""
    cols = TABLES[table]["columns"]
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"{table}: column(s) missing: {missing}")
    out = df[cols].copy()
    for c in cols:
        if c in INT_COLUMNS:
            out[c] = pd.to_numeric(out[c], errors="coerce").astype("Int64")
        elif c in FLOAT_COLUMNS:
            out[c] = pd.to_numeric(out[c], errors="coerce").astype("Float64")
        elif c in TEXT_CODES:
            out[c] = out[c].astype("string")
    return out


def validate(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Fail loudly on a missing column, a null key or a duplicate key."""
    key = TABLES[table]["key"]
    df = coerce(table, df)
    if key is None:
        return df.reset_index(drop=True)
    if df[key].isna().any().any():
        raise ValueError(f"{table}: null value in key {key}")
    dup = df[df.duplicated(key, keep=False)]
    if len(dup):
        raise ValueError(f"{table}: duplicate key {key}: {dup[key].head(3).to_dict('records')}")
    return df.sort_values(key).reset_index(drop=True)
