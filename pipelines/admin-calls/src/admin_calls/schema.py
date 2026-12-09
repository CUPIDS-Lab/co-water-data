"""Canonical schema for Colorado administrative calls.

A call is an **event with a duration** (set → released), not a measurement on a
date, so the tidy unit of observation is **one call**: ``call_number`` is DWR's
unique call identifier and the key of the processed table. The daily archive of the
active list is tidy-long over time: one row per ``(snapshot_date, call_number)``.

``CALL_COLUMNS`` + ``CanonicalCalls`` are the **contract** the processed CSV obeys;
``docs/data-dictionary.md`` is the human-readable side of the same contract. A parser
that emits something the schema rejects is a contract violation (fix the parser);
changing a column list is a contract change (a migration — record it in the
changelog).

Field names are DWR's camelCase renamed to snake_case (``RAW_TO_COLUMN``). Values
are passed through as DWR publishes them, with three documented exceptions: the
timestamps keep DWR's ISO-8601 text *and* gain a local calendar date, ``is_active``
is derived from the missing release time, and well-like structure names are blanked
under the repository's personal-information rule (#93, ``WELL_NAME``).
"""
from __future__ import annotations

import re

import pandas as pd

try:  # pandera is an install-time dep; keep import survivable for `py_compile`
    import pandera.pandas as pa
    from pandera.typing.pandas import Series
    _HAVE_PANDERA = True
except Exception:  # noqa: BLE001  # pragma: no cover - only without the extra installed
    _HAVE_PANDERA = False


# DWR field → our column. Every field the help page documents for both endpoints.
RAW_TO_COLUMN: dict[str, str] = {
    "callNumber": "call_number",
    "callType": "call_type",
    "division": "division",
    "waterSourceName": "water_source",
    "locationWdid": "location_wdid",
    "locationStructureName": "location_structure_name",
    "locationWdidStreammile": "location_stream_mile",
    "locationStructureLatitude": "location_latitude",
    "locationStructureLongitude": "location_longitude",
    "priorityWdid": "priority_wdid",
    "priorityStructureName": "priority_structure_name",
    "priorityAdminNumber": "priority_admin_number",
    "priorityOrderNumber": "priority_order_number",
    "priorityDate": "priority_date",
    "priorityNumber": "priority_number",
    "boundingWdid": "bounding_wdid",
    "boundingStructureName": "bounding_structure_name",
    "boundingStructureLatitude": "bounding_latitude",
    "boundingStructureLongitude": "bounding_longitude",
    "dateTimeSet": "set_at",
    "dateTimeReleased": "released_at",
    "setComments": "set_comments",
    "releaseComment": "release_comment",
    "modified": "modified",
    "moreInformation": "more_information",
}

# One call's columns, in published order (shared by the processed table and the archive).
CALL_COLUMNS = [
    "call_number",              # DWR unique call id (int)
    "call_type",                # CALL | FUTILE CALL | NONCONSUMPTIVE CALL | AUTHORIZED DIVERSION
    "division",                 # DWR water division 1–7
    "water_source",             # stream the call is on
    "location_wdid",            # WDID of the calling structure (where the call is placed)
    "location_structure_name",
    "location_stream_mile",
    "location_latitude",
    "location_longitude",
    "coord_precision_deg",      # 0.01 when the calling structure is a well (rounded, #93 rule 3)
    "priority_wdid",            # WDID of the structure holding the calling right
    "priority_structure_name",
    "priority_admin_number",    # DWR administration number of the calling right (seniority)
    "priority_order_number",
    "priority_date",            # YYYY-MM-DD
    "priority_number",
    "bounding_wdid",            # upper terminus of the call (blank = headwaters)
    "bounding_structure_name",
    "bounding_latitude",
    "bounding_longitude",
    "set_at",                   # ISO-8601 with DWR's UTC offset, as published
    "released_at",              # ISO-8601, blank while the call is still on
    "set_date",                 # local calendar date of set_at (YYYY-MM-DD)
    "released_date",            # local calendar date of released_at
    "is_active",                # True when released_at is blank
    "set_comments",
    "release_comment",
    "modified",                 # last edit in DWR's database (ISO-8601)
    "more_information",         # DWR call-detail page
]

#: The processed call table: one row per call.
LONG_COLUMNS = ["source", "vintage", *CALL_COLUMNS]

#: The daily archive: one row per (snapshot_date, call_number).
ARCHIVE_COLUMNS = ["snapshot_date", "retrieved_at", "run_id", "response_sha256", *CALL_COLUMNS]

CALL_TYPES = ("CALL", "FUTILE CALL", "NONCONSUMPTIVE CALL", "AUTHORIZED DIVERSION")
SOURCE_SLUGS = ("dwr_calls_historical", "dwr_calls_active")

STRUCTURE_NAME_COLUMNS = ("location_structure_name", "priority_structure_name",
                          "bounding_structure_name")

#: Personal-information rule (#93, GOVERNANCE.md rules 2–3): a well's structure name
#: is often its owner's name, while ditch, canal and reservoir names are public
#: landmarks. The call record carries no ``structureType``, so a structure whose name
#: contains the word WELL is treated as a well: its name is blanked (the WDID stays)
#: and, for the calling structure, its coordinates are rounded to 0.01 degree.
#: "WELLS NORTH D" or "BAGWELL D" do not match; "SMITH WELL" does.
WELL_NAME = re.compile(r"\bWELL\b", re.IGNORECASE)

_DATE = r"^\d{4}-\d{2}-\d{2}$"
_WDID = r"^\d{7}$"


def is_well_name(names: pd.Series) -> pd.Series:
    """True where a structure name contains the word WELL."""
    return names.astype("string").str.contains(WELL_NAME, na=False).astype(bool)


def redact_well_names(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the #93 rule to call rows; returns a copy.

    The calling structure's coordinates are rounded to 0.01 degree on well rows, with
    ``coord_precision_deg`` = 0.01 there and blank elsewhere
    (``co_pipeline_core.personal_info.generalize_coords``); then every well-like
    structure name is blanked. WDIDs are kept."""
    from co_pipeline_core import personal_info

    out = df.copy()
    if {"location_latitude", "location_longitude"} <= set(out.columns):
        well = is_well_name(out["location_structure_name"])
        out = personal_info.generalize_coords(out, lat="location_latitude",
                                              lon="location_longitude", exempt=~well)
    for col in STRUCTURE_NAME_COLUMNS:
        if col in out.columns:
            out.loc[is_well_name(out[col]), col] = pd.NA
    return out


if _HAVE_PANDERA:

    class CanonicalCalls(pa.DataFrameModel):
        """Pandera contract for the processed call table."""

        source: Series[str] = pa.Field(isin=list(SOURCE_SLUGS))
        vintage: Series[str]
        call_number: Series[int] = pa.Field(gt=0, unique=True)
        call_type: Series[str] = pa.Field(isin=list(CALL_TYPES))
        division: Series[pd.Int64Dtype] = pa.Field(ge=1, le=7, nullable=True)
        water_source: Series[str] = pa.Field(nullable=True)
        location_wdid: Series[str] = pa.Field(str_matches=_WDID)
        location_structure_name: Series[str] = pa.Field(nullable=True)
        location_stream_mile: Series[float] = pa.Field(nullable=True)
        location_latitude: Series[float] = pa.Field(ge=36.5, le=41.5, nullable=True)
        location_longitude: Series[float] = pa.Field(ge=-109.5, le=-101.5, nullable=True)
        coord_precision_deg: Series[float] = pa.Field(isin=[0.01], nullable=True)
        priority_wdid: Series[str] = pa.Field(str_matches=_WDID, nullable=True)
        priority_structure_name: Series[str] = pa.Field(nullable=True)
        priority_admin_number: Series[float] = pa.Field(gt=0, nullable=True)
        priority_order_number: Series[pd.Int64Dtype] = pa.Field(nullable=True)
        priority_date: Series[str] = pa.Field(str_matches=_DATE, nullable=True)
        priority_number: Series[str] = pa.Field(nullable=True)
        bounding_wdid: Series[str] = pa.Field(str_matches=_WDID, nullable=True)
        bounding_structure_name: Series[str] = pa.Field(nullable=True)
        bounding_latitude: Series[float] = pa.Field(nullable=True)
        bounding_longitude: Series[float] = pa.Field(nullable=True)
        set_at: Series[str]
        released_at: Series[str] = pa.Field(nullable=True)
        set_date: Series[str] = pa.Field(str_matches=_DATE)
        released_date: Series[str] = pa.Field(str_matches=_DATE, nullable=True)
        is_active: Series[bool]
        set_comments: Series[str] = pa.Field(nullable=True)
        release_comment: Series[str] = pa.Field(nullable=True)
        modified: Series[str] = pa.Field(nullable=True)
        more_information: Series[str] = pa.Field(nullable=True)

        class Config:
            strict = True
            coerce = True

    def validate(df: pd.DataFrame) -> pd.DataFrame:
        return CanonicalCalls.validate(df)

else:  # pragma: no cover

    def validate(df: pd.DataFrame) -> pd.DataFrame:
        raise RuntimeError("pandera not installed; run `uv sync` (or `pip install -e .`)")


def admin_number_dates(pan: float) -> tuple[str, str | None]:
    """Decode a priority administration number into its two dates.

    DWR: the integer part is days after 1849-12-31 to the appropriation date, or to
    the previous adjudication date when the right is subordinated by the Doctrine; a
    non-zero fractional part (five digits) is then the appropriation date in the same
    day count. Returns ``(integer_part_date, fractional_part_date_or_None)``. In the
    call history the published ``priorityDate`` equals the integer-part date on
    every row (checked 2026-12-09 on all 36,094 calls).
    """
    base = pd.Timestamp("1849-12-31")
    whole = int(pan)
    frac = round((pan - whole) * 100000)
    first = (base + pd.Timedelta(days=whole)).strftime("%Y-%m-%d")
    second = (base + pd.Timedelta(days=frac)).strftime("%Y-%m-%d") if frac else None
    return first, second
