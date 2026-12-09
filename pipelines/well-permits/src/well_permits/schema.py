"""Published columns and the pandera contracts for the two tables.

The published column lists are the fetch lists plus four stamps: ``source``,
``snapshot_date`` (the date the snapshot was fetched), ``run_id`` and, on the
permits table, ``coord_precision_deg`` (always 0.01: every coordinate is rounded).
``tests/test_personal_info.py`` checks these lists against the personal-information
rule.
"""
from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from well_permits.sources import FINAL_PERMIT_SELECT, WELLPERMIT_FIELDS

STAMPS = ["source", "snapshot_date", "run_id"]
PERMIT_COLUMNS = STAMPS + WELLPERMIT_FIELDS + ["coord_precision_deg"]
FINAL_PERMIT_COLUMNS = STAMPS + FINAL_PERMIT_SELECT
#: Every published column, for the rule-6 test.
COLUMNS = sorted(set(PERMIT_COLUMNS + FINAL_PERMIT_COLUMNS))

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


def validate(df: pd.DataFrame, which: str) -> pd.DataFrame:
    schema = {"permits": PERMITS, "final_permits": FINAL_PERMITS}[which]
    cols = {"permits": PERMIT_COLUMNS, "final_permits": FINAL_PERMIT_COLUMNS}[which]
    if list(df.columns) != cols:
        raise ValueError(f"{which}: columns {list(df.columns)} != published list {cols}")
    return schema.validate(df)
