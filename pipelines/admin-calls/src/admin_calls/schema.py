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
is derived from the missing release time, and well structure names are blanked
under the repository's personal-information rule (#93, ``redact_well_names``).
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
    "modified",                 # last edit in DWR's database (ISO-8601)
    "more_information",         # DWR call-detail page
]

#: A parsed call frame: one row per call, as each endpoint returns it.
LONG_COLUMNS = ["source", "vintage", *CALL_COLUMNS]

#: Reference labels the processed table adds (#122), from the shared DWR lookups
#: (``co_pipeline_core.reference``): the division's name, and the calling
#: structure's water district (the first two digits of ``location_wdid``) and its
#: name. Not in the archive: committed snapshots keep their columns.
REFERENCE_COLUMNS = ["division_name", "location_water_district", "location_water_district_name"]


def _with_reference_columns(cols: list[str]) -> list[str]:
    out: list[str] = []
    for c in cols:
        out.append(c)
        if c == "division":
            out.append("division_name")
        elif c == "location_wdid":
            out += ["location_water_district", "location_water_district_name"]
    return out


#: The processed call table (``admin-calls.csv``): one row per call.
TABLE_COLUMNS = _with_reference_columns(LONG_COLUMNS)

#: The daily archive: one row per (snapshot_date, call_number).
ARCHIVE_COLUMNS = ["snapshot_date", "retrieved_at", "run_id", "response_sha256", *CALL_COLUMNS]

#: The archive columns before the free-text comments were dropped (#142). Snapshots
#: committed under that contract keep it (they are never rewritten under a newer
#: rule); their comments were checked on 2026-12-09 and name districts and pools,
#: not people. New snapshots use :data:`ARCHIVE_COLUMNS`.
ARCHIVE_COLUMNS_BEFORE_142 = [*ARCHIVE_COLUMNS[:ARCHIVE_COLUMNS.index("modified")],
                              "set_comments", "release_comment",
                              *ARCHIVE_COLUMNS[ARCHIVE_COLUMNS.index("modified"):]]

CALL_TYPES = ("CALL", "FUTILE CALL", "NONCONSUMPTIVE CALL", "AUTHORIZED DIVERSION")
SOURCE_SLUGS = ("dwr_calls_historical", "dwr_calls_active")

STRUCTURE_NAME_COLUMNS = ("location_structure_name", "priority_structure_name",
                          "bounding_structure_name")
#: Each structure-name column and the WDID column that identifies the same structure.
NAME_WDID_COLUMNS = {"location_structure_name": "location_wdid",
                     "priority_structure_name": "priority_wdid",
                     "bounding_structure_name": "bounding_wdid"}

#: Personal-information rule (#93, GOVERNANCE.md rules 2–3): a well's structure name
#: is often its owner's name, while ditch, canal and reservoir names are public
#: landmarks. The call record carries no ``structureType``, so the WDID is looked up
#: in the committed seed ``data/lookups/structure_types.csv`` (#157,
#: ``admin_calls.structure_types``), and DWR's type decides
#: (``co_pipeline_core.personal_info.is_well_type``: WELL, or blank). Only a WDID the
#: seed does not hold falls back to this name test: a name containing the word WELL.
#: "WELLS NORTH D" or "BAGWELL D" do not match; "SMITH WELL" does.
WELL_NAME = re.compile(r"\bWELL\b", re.IGNORECASE)

_DATE = r"^\d{4}-\d{2}-\d{2}$"
_WDID = r"^\d{7}$"


def is_well_name(names: pd.Series) -> pd.Series:
    """True where a structure name contains the word WELL (the fallback test)."""
    return names.astype("string").str.contains(WELL_NAME, na=False).astype(bool)


def is_well(wdids: pd.Series, names: pd.Series,
            types: dict[str, str | None] | None = None) -> pd.Series:
    """True where a structure is a well.

    A WDID found in ``types`` (default: the committed seed) is a well when DWR's
    ``structureType`` is WELL or blank; any other WDID (missing, or not in the seed)
    is a well when its name contains the word WELL."""
    from co_pipeline_core import personal_info

    from admin_calls import structure_types

    types = structure_types.load() if types is None else types
    w = wdids.astype("string").str.strip()
    found = w.isin(list(types)).fillna(False).astype(bool)
    by_type = personal_info.is_well_type(w.map(types).astype("string")).astype(bool)
    by_name = is_well_name(names)
    return (found & by_type) | (~found & by_name)


def redact_well_names(df: pd.DataFrame,
                      types: dict[str, str | None] | None = None) -> pd.DataFrame:
    """Apply the #93 rule to call rows; returns a copy.

    The calling structure's coordinates are rounded to 0.01 degree on rows where it is
    a well (``is_well`` on ``location_wdid``), with ``coord_precision_deg`` = 0.01
    there and blank elsewhere (``co_pipeline_core.personal_info.generalize_coords``);
    then each location / priority / bounding name is blanked where that structure is
    a well. WDIDs are kept. ``types`` defaults to the committed seed."""
    from co_pipeline_core import personal_info

    from admin_calls import structure_types

    types = structure_types.load() if types is None else types
    out = df.copy()
    wells = {name: is_well(out[wdid] if wdid in out.columns else pd.Series(pd.NA, index=out.index),
                           out[name], types)
             for name, wdid in NAME_WDID_COLUMNS.items() if name in out.columns}
    if {"location_latitude", "location_longitude"} <= set(out.columns):
        out = personal_info.generalize_coords(out, lat="location_latitude",
                                              lon="location_longitude",
                                              exempt=~wells["location_structure_name"])
    for col, mask in wells.items():
        out.loc[mask, col] = pd.NA
    return out


if _HAVE_PANDERA:

    class CanonicalCalls(pa.DataFrameModel):
        """Pandera contract for the processed call table (``TABLE_COLUMNS``)."""

        source: Series[str] = pa.Field(isin=list(SOURCE_SLUGS))
        vintage: Series[str]
        call_number: Series[int] = pa.Field(gt=0, unique=True)
        call_type: Series[str] = pa.Field(isin=list(CALL_TYPES))
        division: Series[pd.Int64Dtype] = pa.Field(ge=1, le=7, nullable=True)
        division_name: Series[str] = pa.Field(nullable=True)
        water_source: Series[str] = pa.Field(nullable=True)
        location_wdid: Series[str] = pa.Field(str_matches=_WDID)
        location_water_district: Series[pd.Int64Dtype] = pa.Field(ge=1, nullable=True)
        location_water_district_name: Series[str] = pa.Field(nullable=True)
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


def with_reference_names(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``REFERENCE_COLUMNS`` from the shared DWR reference lookups (#122) and
    return the frame in ``TABLE_COLUMNS`` order.

    ``division_name`` joins ``division`` to the ``waterdivision`` table; the calling
    structure's district comes from its WDID
    (``co_pipeline_core.reference.water_district_of_wdid``) and is named from the
    ``waterdistrict`` table. A blank, ``0`` or unknown code gets a blank name."""
    from co_pipeline_core import reference

    div = reference.load("waterdivision")
    wd = reference.load("waterdistrict")
    out = df.copy()
    division = pd.to_numeric(out["division"], errors="coerce").astype("Int64")
    out["division_name"] = division.map(
        dict(zip(div["division"], div["divisionName"], strict=True))).astype("string")
    district = pd.Series(
        [reference.water_district_of_wdid(w) if isinstance(w, str) else None
         for w in out["location_wdid"]], index=out.index, dtype="Int64")
    out["location_water_district"] = district.mask(district == 0)
    out["location_water_district_name"] = out["location_water_district"].map(
        dict(zip(wd["waterDistrict"], wd["waterDistrictName"], strict=True))).astype("string")
    return out[TABLE_COLUMNS]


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
