"""Published columns and the pandera contracts for the two tables.

The published column lists are the fetch lists plus four stamps: ``source``,
``snapshot_date`` (the date the snapshot was fetched), ``run_id`` and, on the
permits table, ``coord_precision_deg`` (always 0.01: every coordinate is rounded);
and the DWR division / district names joined from the shared reference lookups
(``co_pipeline_core.reference``, #122), placed after the codes they name.
``tests/test_personal_info.py`` checks these lists against the personal-information
rule.
"""
from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from well_permits.sources import ACTION_FIELDS, FINAL_PERMIT_SELECT, WELLPERMIT_FIELDS

STAMPS = ["source", "snapshot_date", "run_id"]


def _after(cols: list[str], anchor: str, new: list[str]) -> list[str]:
    i = cols.index(anchor) + 1
    return [*cols[:i], *new, *cols[i:]]


#: Reference names added after the codes (#122): (division, district) code columns
#: and the name columns, per table, in each table's own spelling.
NAME_COLUMNS = {
    "permits": ("division", "waterDistrict", ["divisionName", "waterDistrictName"]),
    "final_permits": ("div", "wd", ["division_name", "water_district_name"]),
}
PERMIT_COLUMNS = STAMPS + _after(WELLPERMIT_FIELDS, "waterDistrict",
                                 NAME_COLUMNS["permits"][2]) + ["coord_precision_deg"]
FINAL_PERMIT_COLUMNS = STAMPS + _after(FINAL_PERMIT_SELECT, "wd",
                                       NAME_COLUMNS["final_permits"][2])
#: The action history (#140): the fetch list plus the partition's division.
ACTION_COLUMNS = STAMPS + _after(ACTION_FIELDS, "permit", ["division"])
#: Every published column, for the rule-6 test.
COLUMNS = sorted(set(PERMIT_COLUMNS + FINAL_PERMIT_COLUMNS + ACTION_COLUMNS))

DIVISIONS = list(range(1, 8))

_stamps = {
    "source": pa.Column(str),
    "snapshot_date": pa.Column(str, pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$")),
    "run_id": pa.Column(str),
}

PERMITS = pa.DataFrameSchema(
    {**_stamps,
     "receipt": pa.Column(str, nullable=False),
     "division": pa.Column("Int64", pa.Check.isin(DIVISIONS), nullable=True),
     # Rounded to 0.01 degree; range-checked loosely (bad DWR coordinates are
     # counted in the audit, not rejected here).
     "latitude": pa.Column(float, pa.Check.in_range(-90, 90), nullable=True),
     "longitude": pa.Column(float, pa.Check.in_range(-180, 180), nullable=True),
     "coord_precision_deg": pa.Column("Float64", pa.Check.eq(0.01), nullable=False)},
    strict=False, coerce=False)

FINAL_PERMITS = pa.DataFrameSchema(
    {**_stamps, "permit_no": pa.Column("Int64", nullable=True),
     "div": pa.Column("Int64", pa.Check.isin(DIVISIONS), nullable=True)},
    strict=False)


ACTIONS = pa.DataFrameSchema(
    {**_stamps,
     "receipt": pa.Column(str, nullable=False),
     "division": pa.Column("Int64", pa.Check.isin(DIVISIONS), nullable=False),
     "actionName": pa.Column(str, nullable=False),
     "actionDate": pa.Column(str, pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$"), nullable=True)},
    strict=False, coerce=False)


def validate(df: pd.DataFrame, which: str) -> pd.DataFrame:
    schema = {"permits": PERMITS, "final_permits": FINAL_PERMITS, "actions": ACTIONS}[which]
    cols = {"permits": PERMIT_COLUMNS, "final_permits": FINAL_PERMIT_COLUMNS,
            "actions": ACTION_COLUMNS}[which]
    if list(df.columns) != cols:
        raise ValueError(f"{which}: columns {list(df.columns)} != published list {cols}")
    return schema.validate(df)
