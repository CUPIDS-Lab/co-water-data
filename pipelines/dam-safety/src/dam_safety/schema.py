"""The output contract: three processed tables plus the design-review snapshot.

Column names are DWR's own REST spellings (``damId``, ``waterDistrict``), so a table
joins to any DWR response and to the shared reference lookups on the same name. The
Socrata design-review columns are renamed into that vocabulary
(``DESIGN_REVIEW_RENAME``). Derived columns are listed separately.
"""
from __future__ import annotations

import pandas as pd

from dam_safety import config

#: Identifiers with leading zeros: always text.
TEXT_CODES = {"damId", "nidId", "wdid", "titleNo", "pm"}
#: Date-only columns (DWR sends ``YYYY-MM-DDT00:00:00``; we publish ``YYYY-MM-DD``).
DATE_COLUMNS = {"eapDate", "inundationMapDate", "lastInspectionDate", "applicationDate",
                "completionDate", "receivedDate", "rejectedDate", "approvedDate"}
#: Integer measures and codes (nullable ``Int64``).
INT_COLUMNS = {"division", "waterDistrict", "section", "yearCompleted", "receipt",
               "daysUnderSeoReview"}
#: Decimal measures.
FLOAT_COLUMNS = {"utmX", "utmY", "latitude", "longitude", "townDistance", "damLength",
                 "damHeight", "crestElevation", "normalStorage", "surfaceArea", "drainageArea",
                 "spillwayCapacity", "outletCapacity", "tankCapacity", "spillwayHeight",
                 "spillwayWidth"}

#: Socrata ``m6vb-k9fw`` column -> REST-vocabulary column.
DESIGN_REVIEW_RENAME: dict[str, str] = {
    "damid": "damId", "dam_name": "damName", "div": "division", "wd": "waterDistrict",
    "county": "county", "pm": "pm", "township": "township", "range": "range",
    "section": "section", "q160": "q160", "q40": "q40", "utm_x": "utmX",
    "umt_y": "utmY",            # sic: the source spells it "umt_y"
    "location_accuracy": "locationAccuracy", "latdecdeg": "latitude",
    "longdecdeg": "longitude", "project_type": "projectType", "received": "receivedDate",
    "rejected": "rejectedDate", "approved": "approvedDate",
    "company": "designFirm",    # the engineering firm of record, acting professionally
    "status": "status", "days_under_seo_review": "daysUnderSeoReview",
    "more_information": "moreInformation",
}

#: Added to every row of the dam tables from the shared DWR reference lookups (#94).
REFERENCE_COLUMNS = ["divisionName", "waterDistrictName"]


def _rest_fields(table: str) -> list[str]:
    return list(config.load_sources_config()["dwr_rest"]["tables"][table]["fields"])


def dams_columns() -> list[str]:
    """``dams.csv``: jurisdictional + non-jurisdictional dams, one row per ``damId``."""
    return (["jurisdiction"] + _rest_fields("jurisdictional")
            + ["nidFederalId"] + REFERENCE_COLUMNS + ["run_id"])


def livestock_columns() -> list[str]:
    """``livestock_erosion_dams.csv``: one row per filing ``receipt``."""
    return _rest_fields("livestock_erosion") + REFERENCE_COLUMNS + ["run_id"]


def design_review_columns() -> list[str]:
    """``design_review.csv`` and each ``snapshots/design_review_<date>.csv``."""
    return (["snapshot_date"] + list(DESIGN_REVIEW_RENAME.values())
            + ["source_rows_updated_at", "run_id"])


#: Output tables and their keys. The design review has no project id and the same
#: dam can have two projects received the same day, so it has no unique key.
KEYS: dict[str, list[str]] = {
    "dams": ["damId"],
    "livestock_erosion_dams": ["receipt"],
    "design_review": [],
}
TABLES = list(KEYS)


def columns_of(table: str) -> list[str]:
    return {"dams": dams_columns, "livestock_erosion_dams": livestock_columns,
            "design_review": design_review_columns}[table]()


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
        elif col in TEXT_CODES:
            out[col] = out[col].astype("string")
    return out


def validate(table: str, df: pd.DataFrame) -> pd.DataFrame:
    """Fail loudly on an empty table, wrong columns, or a null / duplicate key."""
    if df.empty:
        raise ValueError(f"{table}: zero rows")
    expected = columns_of(table)
    if list(df.columns) != expected:
        raise ValueError(f"{table}: columns {list(df.columns)} != contract {expected}")
    key = KEYS[table] or ["damId"]
    if df[key].isna().any().any():
        raise ValueError(f"{table}: null value in {key}")
    if KEYS[table]:
        dup = df[df.duplicated(key, keep=False)]
        if len(dup):
            raise ValueError(f"{table}: duplicate key {key}: "
                             f"{dup[key].head(3).to_dict('records')}")
    return df
