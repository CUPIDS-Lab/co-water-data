"""The output contract: four processed tables plus the plan snapshot.

Column names are the Socrata field names (snake_case), except the plans' ``div`` /
``wd``, which become ``division`` / ``water_district``. Derived columns:
``division`` on the SWSI tables (from ``data/lookups/swsi_basins.csv``),
``report_date`` (the first of the report month), ``division_name`` /
``water_district_name`` on the plans (DWR reference lookups, #94), ``snapshot_date``,
``source_rows_updated_at`` and ``run_id``.
"""
from __future__ import annotations

import pandas as pd

_SWSI_BASIN = ["basin", "division", "report_year", "report_month", "report_date", "swsi", "nep",
               "swsi_previous_month", "change_from_previous_month", "swsi_previous_year",
               "change_from_previous_year", "run_id"]
_SWSI_HUC = ["basin", "division", "huc8", "huc8_name", "report_year", "report_month",
             "report_date", "swsi", "nep", "swsi_previous_year", "change_from_previous_year",
             "reservoir_storage_nep", "stream_flow_nep", "forecasted_runoff_nep", "run_id"]
_SWSI_COMPONENTS = ["basin", "division", "huc8", "huc8_name", "report_year", "report_month",
                    "report_date", "component_type", "component_id", "component_name",
                    "component_volume", "component_nep", "run_id"]
_SWSP = ["snapshot_date", "plan_id", "plan_type", "plan_status", "wdid", "division",
         "division_name", "water_district", "water_district_name", "county", "pm", "township",
         "range", "submitted_date", "date_notice_sent", "start_date", "expiration_date",
         "case_number", "drms_permit_no", "more_information", "source_rows_updated_at", "run_id"]

COLUMNS: dict[str, list[str]] = {
    "swsi_basin": _SWSI_BASIN,
    "swsi_huc": _SWSI_HUC,
    "swsi_components": _SWSI_COMPONENTS,
    "swsp_plans": _SWSP,
}
#: Keys. A component id was reused for two components in one month (2016-07, USGS
#: 07099400 as both "ARKANSAS RIVER ABOVE PUEBLO" and "PUEBLO RESERVOIR INFLOW"), so
#: the component name is part of the key. A plan can be listed under two statutes
#: (plan 9344: 37-92-308(5) and 308(4)), so the plan type is part of its key.
KEYS: dict[str, list[str]] = {
    "swsi_basin": ["basin", "report_year", "report_month"],
    "swsi_huc": ["huc8", "report_year", "report_month"],
    "swsi_components": ["huc8", "report_year", "report_month", "component_type",
                        "component_id", "component_name"],
    "swsp_plans": ["plan_id", "plan_type"],
}
TABLES = list(COLUMNS)

PLAN_RENAME = {"div": "division", "wd": "water_district"}
TEXT_CODES = {"huc8", "component_id", "wdid", "case_number", "drms_permit_no", "pm"}
INT_COLUMNS = {"division", "water_district", "report_year", "report_month", "plan_id"}
FLOAT_COLUMNS = {"swsi", "nep", "swsi_previous_month", "change_from_previous_month",
                 "swsi_previous_year", "change_from_previous_year", "reservoir_storage_nep",
                 "stream_flow_nep", "forecasted_runoff_nep", "component_volume", "component_nep"}
DATE_COLUMNS = {"submitted_date", "date_notice_sent", "start_date", "expiration_date"}

#: The SWSI scale runs from -4.17 (extremely dry) to +4.17 (extremely wet).
SWSI_RANGE = (-4.17, 4.17)
#: The source writes -99.99 (sometimes -99) when a sub-basin has no SWSI for the month
#: (some HUCs have no components from October to December). Values at or below this
#: are blanked in the SWSI and NEP columns.
SENTINEL_MAX = -99.0
SENTINEL_COLUMNS = {"swsi", "nep", "swsi_previous_month", "change_from_previous_month",
                    "swsi_previous_year", "change_from_previous_year", "reservoir_storage_nep",
                    "stream_flow_nep", "forecasted_runoff_nep", "component_nep"}


def coerce(df: pd.DataFrame) -> pd.DataFrame:
    """Stable types: dates as ``YYYY-MM-DD`` text, nullable ints, floats, text codes."""
    out = df.copy()
    for col in out.columns:
        if col in DATE_COLUMNS:
            out[col] = pd.to_datetime(out[col], errors="coerce").dt.strftime("%Y-%m-%d")
        elif col in INT_COLUMNS:
            out[col] = pd.to_numeric(out[col], errors="coerce").round().astype("Int64")
        elif col in FLOAT_COLUMNS:
            out[col] = pd.to_numeric(out[col], errors="coerce")
            if col in SENTINEL_COLUMNS:
                out[col] = out[col].mask(out[col] <= SENTINEL_MAX)
        elif col in TEXT_CODES:
            out[col] = out[col].astype("string").str.strip()
    return out


def validate(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Fail loudly on an empty table, wrong columns, or a null / duplicate key."""
    if df.empty:
        raise ValueError(f"{table}: zero rows")
    if list(df.columns) != COLUMNS[table]:
        raise ValueError(f"{table}: columns {list(df.columns)} != contract {COLUMNS[table]}")
    key = KEYS[table]
    if df[key].isna().any().any():
        raise ValueError(f"{table}: null value in key {key}")
    dup = df[df.duplicated(key, keep=False)]
    if len(dup):
        raise ValueError(f"{table}: duplicate key {key}: {dup[key].head(3).to_dict('records')}")
    return df
