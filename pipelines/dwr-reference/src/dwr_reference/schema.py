"""The output contract: one CSV per reference table, with a declared key.

REST tables keep the API's field names verbatim (``division``, ``waterDistrict``,
``gnisId`` ...) so a lookup joins to any other DWR response on the same column
name. Boundary attribute tables are renamed to the same vocabulary (the DBF's
``DISTRICT`` becomes ``waterDistrict``) and drop the geometry-derived measures
(perimeter, area, length), which depend on the projection and live in the
shapefile itself.
"""
from __future__ import annotations

import pandas as pd

#: Primary key of each REST table. ``divrecobservationcodes`` reuses a code across
#: eras (``U`` = "User Supplied" through 2010, then "Unknown Reliability"), so its
#: key includes ``startIyr``. A stream crosses districts, so the network keys on both.
REST_KEYS: dict[str, list[str]] = {
    "climatestationmeastype": ["measType"],
    "county": ["county"],
    "currentinusecodes": ["ciuCode"],
    "designatedbasin": ["designatedBasinName"],
    "diversionnotusedcodes": ["notUsedCode"],
    "divrecobservationcodes": ["obsCode", "startIyr"],
    "divrectypes": ["divRecType"],
    "groundwaterpublication": ["publicationName"],
    "managementdistrict": ["managementDistrictName"],
    "meterreadingsubmissiontypes": ["submissionType"],
    "permitactionname": ["actionName"],
    "stationflags": ["dataSource", "flagColumn", "flag"],
    "telemetryparams": ["parameter"],
    "waterdistrict": ["waterDistrict"],
    "waterdivision": ["division"],
    "stream_network": ["gnisId", "waterDistrict"],
}

#: Boundary layers: output table name, DBF field -> output column, and the key.
BOUNDARY_TABLES: dict[str, dict] = {
    "water_divisions": {
        "table": "boundary_water_divisions",
        "columns": {"DIV": "division", "BASIN": "divisionName"},
        "key": ["division"],
    },
    "water_districts": {
        "table": "boundary_water_districts",
        "columns": {"DISTRICT": "waterDistrict", "DIVISION": "division",
                    "BASIN": "basin", "NAME": "waterDistrictName"},
        "key": ["waterDistrict"],
    },
    "designated_basins": {
        "table": "boundary_designated_basins",
        "columns": {"DB": "designatedBasinId", "DB_NAME": "designatedBasinName",
                    "FORMATION_": "formationDate", "AMENDED_DA": "amendedDate"},
        "key": ["designatedBasinId"],
    },
    "management_districts": {
        "table": "boundary_management_districts",
        "columns": {"MDID": "managementDistrictId", "MD_NAME": "managementDistrictName",
                    "BMNDS_NO": "basinDistrictNo",
                    "FORMATION_": "formationDate", "AMENDED_DA": "amendedDate"},
        "key": ["managementDistrictId"],
    },
}

#: Every output table name (REST + boundary attributes), in a stable order.
ALL_TABLES: list[str] = list(REST_KEYS) + [b["table"] for b in BOUNDARY_TABLES.values()]

#: Columns that hold codes with leading zeros: always text, never numbers.
TEXT_CODES = {"gnisId", "TributaryToGnisId"}


def key_of(table: str) -> list[str]:
    if table in REST_KEYS:
        return REST_KEYS[table]
    for spec in BOUNDARY_TABLES.values():
        if spec["table"] == table:
            return spec["key"]
    raise KeyError(table)


def validate(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Fail loudly on an empty table, a missing key column, a null key or a duplicate key."""
    if df.empty:
        raise ValueError(f"{table}: zero rows")
    key = key_of(table)
    missing = [k for k in key if k not in df.columns]
    if missing:
        raise ValueError(f"{table}: key column(s) missing: {missing}")
    if df[key].isna().any().any():
        raise ValueError(f"{table}: null value in key {key}")
    dup = df[df.duplicated(key, keep=False)]
    if len(dup):
        raise ValueError(f"{table}: duplicate key {key}: {dup[key].head(3).to_dict('records')}")
    return df
