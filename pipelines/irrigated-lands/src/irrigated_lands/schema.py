"""The output contract: five processed tables, two of them also kept as snapshots.

- ``irrigated_parcels``: one row per irrigated parcel per mapped year, attributes
  only, with DWR's ``parcel_id`` and ``master_id`` (``MASTER_ID`` follows one field
  across years). No geometry (GOVERNANCE.md, #93; parcel ids published per #103).
- ``irrigated_acres``: acres and parcel counts by archive, year, division, water
  district, crop and irrigation method, with DWR division and district names (#94).
- ``gis_archive``: one row per upstream zip: URL, size, sha256, ``Last-Modified``,
  retrieval time and the layers read. The archive record of the exact bytes.
- ``parcel_uses`` (#161): Divisions 4-7 from DWR REST ``structures/parcelusets`` (also
  in the geodatabases since 2026-12-16), one row per parcel per ditch WDID per mapped
  year, with DWR's ``parcel_id`` (#193; the same number as the geodatabase
  ``PARCEL_ID``); no structure name.
- ``parcel_use_acres`` (#161): prorated acres and rows by division, water district,
  year, crop and irrigation method, with DWR names.

Column names are snake_case renamings of the geodatabase fields
(:data:`PARCEL_RENAME`). ``cal_year`` is the year in the layer's name;
``source_cal_year`` is the layer's own ``CAL_YEAR`` attribute, which disagrees on a
handful of rows (the audit counts them).
"""
from __future__ import annotations

import pandas as pd

_PARCELS = ["region", "layer", "cal_year", "source_cal_year", "division", "water_district",
            "parcel_id", "master_id", "crop_type", "crop_source", "irrig_type", "acres", "sw_wdids", "gw_ids", "run_id"]
_ACRES = ["region", "cal_year", "division", "division_name", "water_district",
          "water_district_name", "crop_type", "irrig_type", "parcels", "acres", "run_id"]
_ARCHIVE = ["archive", "file", "url", "description", "bytes", "sha256", "last_modified",
            "retrieved_at", "layers", "first_year", "last_year", "parcel_rows", "run_id"]

_USES = ["division", "water_district", "wdid", "cal_year", "parcel_id", "crop_type", "irrig_type",
         "acres_prorated", "acres_total", "sw_wdid_count", "gw_wdid_count", "modified",
         "run_id"]
_USE_ACRES = ["division", "division_name", "water_district", "water_district_name",
              "cal_year", "crop_type", "irrig_type", "rows", "acres_prorated", "run_id"]

COLUMNS: dict[str, list[str]] = {
    "irrigated_parcels": _PARCELS,
    "irrigated_acres": _ACRES,
    "gis_archive": _ARCHIVE,
    "parcel_uses": _USES,
    "parcel_use_acres": _USE_ACRES,
}
#: Unique keys (``None`` for parcels: ``PARCEL_ID`` is 0 or repeated on 10 rows upstream).
KEYS: dict[str, list[str] | None] = {
    "irrigated_parcels": None,
    "irrigated_acres": ["region", "cal_year", "division", "water_district", "crop_type",
                        "irrig_type"],
    "gis_archive": ["archive"],
    "parcel_uses": None,
    "parcel_use_acres": ["division", "water_district", "cal_year", "crop_type", "irrig_type"],
}
#: Never null.
REQUIRED: dict[str, list[str]] = {
    "irrigated_parcels": ["region", "layer", "cal_year", "acres"],
    "irrigated_acres": ["region", "cal_year", "parcels", "acres"],
    "gis_archive": ["archive", "file", "url", "bytes", "sha256", "retrieved_at"],
    "parcel_uses": ["division", "water_district", "wdid", "cal_year", "acres_prorated"],
    "parcel_use_acres": ["division", "water_district", "cal_year", "rows", "acres_prorated"],
}
TABLES = list(COLUMNS)

PARCEL_RENAME = {"CAL_YEAR": "source_cal_year", "DIV": "division",
                 "DISTRICT": "water_district", "PARCEL_ID": "parcel_id",
                 "MASTER_ID": "master_id", "CROP_TYPE": "crop_type",
                 "CROP_SRC": "crop_source", "IRRIG_TYPE": "irrig_type", "ACRES": "acres"}
SW_COLUMNS = [f"SW_WDID{i}" for i in range(1, 10)]
GW_COLUMNS = [f"GW_ID{i}" for i in range(1, 21)]
#: DWR REST ``structures/parcelusets`` fields -> ``parcel_uses`` columns (#161).
PARCEL_USE_RENAME = {"calYear": "cal_year", "parcelId": "parcel_id", "landUse": "crop_type",
                     "irrigType": "irrig_type",
                     "acresProrated": "acres_prorated", "acresTotal": "acres_total",
                     "assocSwWdid": "sw_wdid_count", "assocGwWdid": "gw_wdid_count"}
PARCEL_USES_SORT = ["division", "water_district", "wdid", "cal_year", "parcel_id", "crop_type",
                    "irrig_type", "acres_total"]
#: Joins the up-to-9 ditch WDIDs and up-to-20 well ids of one parcel.
LIST_SEP = ";"
INT_COLUMNS = {"cal_year", "source_cal_year", "division", "water_district", "parcel_id",
               "master_id", "parcels",
               "bytes", "first_year", "last_year", "parcel_rows", "rows", "sw_wdid_count",
               "gw_wdid_count"}
FLOAT_COLUMNS = {"acres", "acres_prorated", "acres_total"}
TEXT_COLUMNS = {"crop_type", "crop_source", "irrig_type"}


def coerce(df: pd.DataFrame) -> pd.DataFrame:
    """Stable types: nullable ints, floats, stripped text with blanks as null."""
    out = df.copy()
    for col in out.columns:
        if col in INT_COLUMNS:
            out[col] = pd.to_numeric(out[col], errors="coerce").round().astype("Int64")
        elif col in FLOAT_COLUMNS:
            out[col] = pd.to_numeric(out[col], errors="coerce")
        elif col in TEXT_COLUMNS:
            s = out[col].astype("string").str.strip()
            out[col] = s.mask(s == "")
    return out


def validate(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Fail loudly on an empty table, wrong columns, a null required value, or a
    duplicate key."""
    if df.empty:
        raise ValueError(f"{table}: zero rows")
    if list(df.columns) != COLUMNS[table]:
        raise ValueError(f"{table}: columns {list(df.columns)} != contract {COLUMNS[table]}")
    req = REQUIRED[table]
    if df[req].isna().any().any():
        raise ValueError(f"{table}: null value in {req}")
    for col in FLOAT_COLUMNS & set(df.columns):
        if (df[col] < 0).any():
            raise ValueError(f"{table}: negative {col}")
    key = KEYS[table]
    if key:
        dup = df[df.duplicated(key, keep=False)]
        if len(dup):
            raise ValueError(f"{table}: duplicate key {key}: "
                             f"{dup[key].head(3).to_dict('records')}")
    return df
