"""The output contract: one CSV per table, with declared columns, types and key.

Column names are DWR's own (``wdid``, ``waterClassNum``, ``dataMeasDate`` ...), so a
table joins to any DWR REST response on the same name. Three renames, all to make
names agree across endpoints or with the shared helpers:

- ``latdecdeg`` / ``longdecdeg`` (structures) -> ``latitude`` / ``longitude``
  (the names ``co_pipeline_core.personal_info.generalize_coords`` works on);
- ``waterclassNum`` (waterclasses) -> ``waterClassNum`` (the spelling of the
  diversion-record endpoints, so water classes and records join on one name).

Columns this pipeline adds: ``divisionName``, ``waterDistrictName`` and
``ciuCodeLong`` (joined from the shared DWR reference lookups, issue #122),
``coord_precision_deg`` (issue #93), ``is_conveyance`` (the WDID is in the committed
conveyance seed) and ``obsCodeLong`` (the observation code's meaning in the
record's year).
"""
from __future__ import annotations

import pandas as pd
from co_pipeline_core import personal_info

DIVREC_COLUMNS = ["wdid", "waterClassNum", "wcIdentifier", "measInterval", "measCount",
                  "dataMeasDate", "dataValue", "measUnits", "obsCode", "obsCodeLong",
                  "approvalStatus", "modified"]

TABLES: dict[str, dict] = {
    "structures": {
        "columns": ["wdid", "structureName", "associatedAkas", "structureType", "ciuCode",
                    "ciuCodeLong", "is_conveyance", "waterSource", "gnisId", "streamMile",
                    "division", "divisionName", "waterDistrict", "waterDistrictName",
                    "subdistrict", "county", "designatedBasinName", "managementDistrictName",
                    "latitude", "longitude", "coord_precision_deg", "utmX", "utmY",
                    "locationAccuracy", "associatedCaseNumbers", "associatedPermits",
                    "associatedMeters", "porStart", "porEnd", "modified"],
        "key": ["wdid"],
    },
    "water_classes": {
        "columns": ["wdid", "wdidAcctId", "waterClassNum", "wcIdentifier", "divrectype", "sourceCode",
                    "sourceDescr", "fromWdid", "fromWdidAcctId", "useCode", "useDescr",
                    "typeCode", "typeDescr", "groupWdid", "toWdid", "toWdidAcctId",
                    "availableTimesteps", "porStart", "porEnd", "ciuCode", "structureType",
                    "division", "waterDistrict", "modified"],
        "key": ["wdid", "waterClassNum"],
    },
    "water_class_codes": {
        "columns": ["part", "code", "description", "water_classes"],
        "key": ["part", "code"],
    },
    # An annual or monthly value is split by how it was recorded: the same class and
    # period can have one row summed from daily records (measInterval Daily) and one
    # from monthly records (Monthly). The period's total is their sum.
    "diversions_annual": {"columns": DIVREC_COLUMNS,
                          "key": ["wdid", "waterClassNum", "dataMeasDate", "measInterval"]},
    "diversions_monthly": {"columns": DIVREC_COLUMNS,
                           "key": ["wdid", "waterClassNum", "dataMeasDate", "measInterval"]},
    "diversions_daily": {"columns": [c for c in DIVREC_COLUMNS if c != "measCount"],
                         "key": ["wdid", "waterClassNum", "dataMeasDate"]},
    "telemetry_discharge_daily": {
        "columns": ["abbrev", "wdid", "parameter", "measDate", "measValue", "measUnit",
                    "flagA", "flagB", "measCount", "modified"],
        "key": ["abbrev", "measDate"],
    },
    "conveyance_crosscheck": {
        "columns": ["wdid", "abbrev", "month", "divrec_af", "telemetry_af", "telemetry_days",
                    "days_in_month", "complete_month", "diff_af", "diff_pct"],
        "key": ["wdid", "abbrev", "month"],
    },
}

#: The endpoint (sources.yaml) each fetched table comes from.
ENDPOINT_TABLE = {
    "structures": "structures",
    "waterclasses": "water_classes",
    "divrecyear": "diversions_annual",
    "divrecmonth": "diversions_monthly",
    "divrecday": "diversions_daily",
    "telemetryday": "telemetry_discharge_daily",
}

#: Tables every complete run must produce (the rest depend on options).
REQUIRED = ["structures", "water_classes", "water_class_codes", "diversions_annual",
            "diversions_monthly"]

INT_COLUMNS = {"division", "waterDistrict", "waterClassNum", "wdidAcctId", "fromWdidAcctId",
               "toWdidAcctId", "measCount", "water_classes", "telemetry_days", "days_in_month"}
FLOAT_COLUMNS = {"streamMile", "latitude", "longitude", "coord_precision_deg", "utmX", "utmY",
                 "dataValue", "measValue", "divrec_af", "telemetry_af", "diff_af", "diff_pct"}
#: Codes that carry leading zeros: always text.
TEXT_CODES = {"wdid", "gnisId", "fromWdid", "groupWdid", "toWdid", "abbrev"}

# The published columns must themselves pass the personal-information rule (mixed
# dataset: structureName / utmX / utmY are blanked on well rows by clean.py).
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
    if df[key].isna().any().any():
        raise ValueError(f"{table}: null value in key {key}")
    dup = df[df.duplicated(key, keep=False)]
    if len(dup):
        raise ValueError(f"{table}: duplicate key {key}: {dup[key].head(3).to_dict('records')}")
    return df.sort_values(key).reset_index(drop=True)
