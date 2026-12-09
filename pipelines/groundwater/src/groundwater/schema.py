"""Published columns and pandera contracts for the four tables.

Each table is its fetch list plus ``source``, ``snapshot_date`` (UTC date of the
run) and ``run_id``; the two well tables add ``coord_precision_deg`` (0.01 where the
coordinates were rounded, blank for a monitoring-network well that keeps full
precision), and ``wells`` adds ``monitoring_network``. The two well tables also add
``divisionName`` / ``waterDistrictName`` after ``waterDistrict``, joined from the
shared DWR reference lookups (``co_pipeline_core.reference``, #122).
``tests/test_personal_info.py`` checks these lists against the personal-information
rule.
"""
from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from groundwater.sources import LEVEL_FIELDS, LOG_WELL_FIELDS, PICK_FIELDS, WELL_FIELDS
from groundwater.usgs import CROSSWALK_COLUMNS

STAMPS = ["source", "snapshot_date", "run_id"]
#: Reference names added after ``waterDistrict`` on the two well tables (#122).
NAME_COLUMNS = ["divisionName", "waterDistrictName"]


def _with_names(fields: list[str]) -> list[str]:
    i = fields.index("waterDistrict") + 1
    return [*fields[:i], *NAME_COLUMNS, *fields[i:]]


WELL_COLUMNS = STAMPS + _with_names(WELL_FIELDS) + ["monitoring_network", "coord_precision_deg"]
LEVEL_COLUMNS = STAMPS + LEVEL_FIELDS
LOG_WELL_COLUMNS = STAMPS + _with_names(LOG_WELL_FIELDS) + ["coord_precision_deg"]
PICK_COLUMNS = STAMPS + PICK_FIELDS
COLUMNS = sorted(set(WELL_COLUMNS + LEVEL_COLUMNS + LOG_WELL_COLUMNS + PICK_COLUMNS))
TABLE_COLUMNS = {"wells": WELL_COLUMNS, "levels": LEVEL_COLUMNS,
                 "log_wells": LOG_WELL_COLUMNS, "picks": PICK_COLUMNS}

_stamps = {
    "source": pa.Column(str),
    "snapshot_date": pa.Column(str, pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$")),
    "run_id": pa.Column(str),
}
_well_id = pa.Column("Int64", nullable=False)
_div = pa.Column("Int64", pa.Check.isin(list(range(1, 8))), nullable=True)
_prec = pa.Column("Float64", pa.Check.eq(0.01), nullable=True)

SCHEMAS = {
    "wells": pa.DataFrameSchema(
        {**_stamps, "wellId": pa.Column("Int64", unique=True), "division": _div,
         "monitoring_network": pa.Column(bool), "coord_precision_deg": _prec}, strict=False),
    "levels": pa.DataFrameSchema({**_stamps, "wellId": _well_id}, strict=False),
    "log_wells": pa.DataFrameSchema(
        {**_stamps, "wellId": pa.Column("Int64", unique=True), "division": _div,
         "coord_precision_deg": pa.Column("Float64", pa.Check.eq(0.01))}, strict=False),
    "picks": pa.DataFrameSchema({**_stamps, "wellId": _well_id}, strict=False),
}


def validate(df: pd.DataFrame, table: str) -> pd.DataFrame:
    if list(df.columns) != TABLE_COLUMNS[table]:
        raise ValueError(f"{table}: columns {list(df.columns)} != {TABLE_COLUMNS[table]}")
    return SCHEMAS[table].validate(df)


_date = pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$")

#: ``usgs-crosswalk.csv`` (#155): one row per USGS site id a DWR well carries.
CROSSWALK = pa.DataFrameSchema({
    "usgsSiteId": pa.Column("string", pa.Check.str_matches(r"^\d{8,15}$"), unique=True),
    "dwr_wells": pa.Column("int64", pa.Check.ge(1)),
    "usgs_found": pa.Column(bool),
    "usgs_levels_begin": pa.Column("string", _date, nullable=True),
    "usgs_levels_end": pa.Column("string", _date, nullable=True),
}, strict=False)


def validate_crosswalk(df: pd.DataFrame) -> pd.DataFrame:
    if list(df.columns) != CROSSWALK_COLUMNS:
        raise ValueError(f"usgs_crosswalk: columns {list(df.columns)} != {CROSSWALK_COLUMNS}")
    return CROSSWALK.validate(df)
