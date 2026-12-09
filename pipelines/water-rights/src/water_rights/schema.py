"""Canonical tidy schema for Colorado water rights.

This is **not** a time series, so it does not use the long
``(source, site_id, datetime, variable)`` shape of the sibling pipelines. The
water-rights tabulation is relational, and is stored as three tables:

- ``net-amounts.csv`` — one row per **net-amount right** (``right_id`` = DWR
  ``waterRightNetAmtNum``). The natural key is ``(wdid, admin_number,
  order_number, unit)``: a right decreed both as a rate and as a volume appears as
  two rows, one in cfs and one in acre-feet.
- ``transactions.csv`` — one row per **decree transaction** (``transaction_id`` =
  DWR ``WaterRightNum``): each court action (original or supplemental
  adjudication, transfer, change, alternate point, abandonment, ...) that built up
  the net amounts. Joins to net amounts on ``(wdid, admin_number, order_number)``.
- ``structures.csv`` — the structure dimension, one row per ``wdid``: name (null
  for wells, GOVERNANCE.md personal-information rule), type, water source,
  location (wells generalized to 0.01°, recorded in ``coord_precision_deg``).

Both fact tables carry ``division`` / ``water_district`` (priority is compared
within a division) and ``source`` + ``vintage`` (the snapshot date), which join
to ``provenance.csv``. ``docs/data-dictionary.md`` is the human-readable side of
this contract.
"""
from __future__ import annotations

import pandas as pd
from co_pipeline_core import personal_info

try:  # pandera is an install-time dep; keep import survivable for `py_compile`
    import pandera.pandas as pa
    _HAVE_PANDERA = True
except Exception:  # noqa: BLE001  # pragma: no cover
    _HAVE_PANDERA = False

#: DWR ``decreedUnits`` code → canonical unit.
UNITS = {"C": "cfs", "A": "af"}

#: DWR ``decreedUses`` codes (one character each; a right's value concatenates
#: them, e.g. ``"01A"`` = storage + irrigation + augmentation). From the
#: ``waterrights/netamount`` API help page, retrieved 2026-12-09.
DECREED_USES = {
    "0": "storage", "1": "irrigation", "2": "municipal", "3": "commercial",
    "4": "industrial", "5": "recreation", "6": "fishery", "7": "fire",
    "8": "domestic", "9": "stock", "A": "augmentation", "B": "sub-basin export",
    "C": "change of use return flow", "E": "evaporative", "F": "federal reserved",
    "G": "geothermal", "H": "household use only", "K": "snow making",
    "M": "minimum streamflow", "P": "power generation", "Q": "other",
    "R": "recharge", "S": "export from state", "T": "transmountain export",
    "W": "wildlife", "X": "all beneficial uses",
}

STRUCTURE_COLUMNS = [
    "wdid", "structure_name", "structure_type", "privacy_redacted", "water_source",
    "gnis_id", "stream_mile", "division", "water_district",
    "division_name", "water_district_name",     # from co_pipeline_core.reference (#122)
    "county", "latitude", "longitude", "coord_precision_deg", "location_accuracy",
]

NET_AMOUNT_COLUMNS = [
    "right_id", "wdid", "permit", "division", "water_district",
    "admin_number", "order_number", "priority_number",
    "appropriation_date", "adjudication_date", "prior_adjudication_date",
    "unit", "net_absolute", "net_conditional", "net_apex_absolute", "net_apex_conditional",
    "decreed_uses", "seasonal_limitation", "associated_case_numbers", "last_modified",
    "source", "vintage",
]

TRANSACTION_COLUMNS = [
    "transaction_id", "wdid", "permit", "division", "water_district",
    "case_number", "case_number_url", "adjudication_type", "adjudication_type_decoded",
    "adjudication_date", "prior_adjudication_date", "appropriation_date", "signature_date",
    "admin_number", "order_number", "priority_number",
    "rate_cfs", "volume_af", "decreed_uses", "seasonal_limitation",
    "associated_wdid", "plan_type", "plan_type_decoded", "plan_wdid", "last_modified",
    "source", "vintage",
]

_DATE = r"^\d{4}-\d{2}-\d{2}$"


def decode_uses(codes) -> str | None:
    """``"01A"`` → ``"storage; irrigation; augmentation"`` (unknown codes kept as-is)."""
    if not isinstance(codes, str) or not codes:
        return None
    return "; ".join(DECREED_USES.get(c, c) for c in codes)


if _HAVE_PANDERA:
    def _date_col():
        return pa.Column(object, pa.Check.str_matches(_DATE), nullable=True)

    _common = {
        "wdid": pa.Column(str, nullable=False),
        "division": pa.Column("Int64", pa.Check.in_range(1, 7), nullable=True),
        "water_district": pa.Column("Int64", pa.Check.ge(0), nullable=True),
        "admin_number": pa.Column(float, pa.Check.ge(0), nullable=True),
        "order_number": pa.Column("Int64", nullable=True),
        "appropriation_date": _date_col(),
        "adjudication_date": _date_col(),
        "prior_adjudication_date": _date_col(),
        "seasonal_limitation": pa.Column("boolean", nullable=True),
        "source": pa.Column(str, nullable=False),
        "vintage": pa.Column(str, pa.Check.str_matches(_DATE), nullable=False),
    }

    NetAmounts = pa.DataFrameSchema(
        {"right_id": pa.Column("Int64", nullable=False, unique=True),
         **_common,
         "unit": pa.Column(object, pa.Check.isin(list(UNITS.values())), nullable=True),
         "net_absolute": pa.Column(float, nullable=True),
         "net_conditional": pa.Column(float, nullable=True),
         "net_apex_absolute": pa.Column(float, nullable=True),
         "net_apex_conditional": pa.Column(float, nullable=True)},
        strict=False, coerce=True)

    Transactions = pa.DataFrameSchema(
        {"transaction_id": pa.Column("Int64", nullable=False, unique=True),
         **_common,
         "signature_date": _date_col(),
         "rate_cfs": pa.Column(float, nullable=True),
         "volume_af": pa.Column(float, nullable=True)},
        strict=False, coerce=True)

    Structures = pa.DataFrameSchema(
        {"wdid": pa.Column(str, nullable=False, unique=True),
         "privacy_redacted": pa.Column("boolean", nullable=False),
         # Out-of-state coordinates are reported by the audit, not rejected here.
         "latitude": pa.Column(float, nullable=True),
         "longitude": pa.Column(float, nullable=True)},
        strict=False, coerce=True)


def _validate(df: pd.DataFrame, columns: list[str], schema_name: str) -> pd.DataFrame:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{schema_name}: missing columns {missing}")
    df = df[columns].copy()
    if _HAVE_PANDERA and len(df):
        df = globals()[schema_name].validate(df)
    return df


def validate_net_amounts(df: pd.DataFrame) -> pd.DataFrame:
    return _validate(df, NET_AMOUNT_COLUMNS, "NetAmounts")


def validate_transactions(df: pd.DataFrame) -> pd.DataFrame:
    return _validate(df, TRANSACTION_COLUMNS, "Transactions")


def validate_structures(df: pd.DataFrame) -> pd.DataFrame:
    """Also enforces the personal-information rule: no name and no coordinate finer
    than 0.01° on a well (redacted) row."""
    df = _validate(df, STRUCTURE_COLUMNS, "Structures")
    red = df["privacy_redacted"].astype(bool)
    leaked = red & df["structure_name"].notna()
    if leaked.any():
        raise ValueError(f"structures: {int(leaked.sum())} redacted row(s) still carry a name")
    if len(personal_info.over_precise_rows(df, exempt=~red)):
        raise ValueError("structures: a redacted (well) row has a coordinate finer than 0.01°")
    personal_info.check_fields(df.columns, mixed=True)
    return df
