"""Personal information in public DWR records (issue #93; helper #115).

The rule lives in ``docs/governance/GOVERNANCE.md`` §Personal information in public
agency records. This module is its code form, shared by every pipeline that ingests
Colorado DWR / CDSS / data.colorado.gov records:

- :func:`check_fields` raises if a fetch column list (``fields=`` on DWR REST,
  ``$select=`` on Socrata) or a processed schema names a column that rule 2 drops.
- :func:`drop_personal` is the safety net for sources that cannot select columns:
  it removes the dropped columns before the raw file is written.
- :func:`blank_well_rows` handles mixed datasets (structures, water rights), where
  ``structureName`` / ``waterRightName`` and the precise-location columns are kept
  for ditches, canals and reservoirs but blanked on well rows.
- :func:`generalize_coords` rounds well coordinates to 0.01 degree and adds the
  ``coord_precision_deg`` column (rule 3); :func:`over_precise_rows` is the test
  that it held.
- :func:`single_well_cells` counts the 0.01-degree cells that hold exactly one well,
  for the audit (rule 3, residual risk).

Column names are matched on their *meaning*, not their spelling: a name is compared
case-insensitively with underscores and other punctuation removed, so the Socrata
mirror's ``contact_name`` and ``parcel_name`` match the REST ``contactName`` and
``parcelName``.

Authoritative ID numbers (WDIDs, permit and receipt numbers, ``wellId``, ``parcelId``
/ ``PARCEL_ID`` / ``MASTER_ID``, case numbers, USGS site numbers, NID and dam ids) are
**not** on these lists: they are published as-is, never dropped or hashed
(GOVERNANCE.md "Authoritative ID numbers are published"; maintainer decision
2026-12-09, #103). :data:`AUTHORITATIVE_IDS` names examples so a test can hold that.

Keep :data:`ALWAYS_DROP`, :data:`WELL_ROW_DROP`, :data:`PREFIXES` and
:data:`GENERALIZE` in step with the GOVERNANCE.md table: ``tests/test_personal_info.py``
parses that table and fails if the two disagree. Change both in the same PR.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

import pandas as pd

#: Rule 3: published well coordinates are rounded to this many degrees.
PRECISION_DEG = 0.01
#: Decimal places that :data:`PRECISION_DEG` corresponds to.
DECIMALS = 2
#: The column :func:`generalize_coords` adds.
PRECISION_COLUMN = "coord_precision_deg"

#: Any column whose name starts with one of these is dropped (``contact``,
#: ``contactName``, ``contactAddress`` ...; ``physicalAddress``, ``physicalCity`` ...).
PREFIXES: tuple[str, ...] = ("contact", "physical")

#: Columns that match a :data:`PREFIXES` entry but hold no personal information.
#: ``physicalStatus`` is a dam's condition (Active, Breached ...), not an address
#: (dam-safety pipeline, #101; noted in the GOVERNANCE.md table).
NOT_PERSONAL: frozenset[str] = frozenset({"physicalStatus"})

#: Dropped from every dataset that carries them (rule 2, GOVERNANCE.md table).
ALWAYS_DROP: frozenset[str] = frozenset({
    # well permits: contact* and physical* columns (also caught by PREFIXES)
    "contactName", "contactType", "contactAddress", "contactCity",
    "contactStateOrProvince", "contactPostalCode",
    "physicalAddress", "physicalCity", "physicalStateOrProvince", "physicalPostalCode",
    # any dataset: the owner's name for the parcel (the parcel's ID number is kept)
    "parcelName",
    # wells, water levels, geophysical logs: wellName is often the owner's surname
    "wellName", "contact",
    # structures
    "associatedContacts",
    # dam safety: owners and State staff
    "primaryName", "primaryContact", "applicantName", "inspector", "assignedTo",
    # dam safety, livestock tanks and erosion-control dams: the application title is
    # usually the applicant's name (dam-safety pipeline, #101)
    "title",
    # substitute water supply plans (Socrata izbn-diak): the plan's title is sometimes
    # the applicant's own name (water-supply-indices pipeline, #102)
    "plan_name",
    # final permits
    "claimant",
    # discharge measurements: staff initials
    "measMadeBy",
    # any dataset: free-text comments and remarks, not reviewed row by row and able to
    # name people ("TFR TO ... FOR <NAME>"); maintainer decision 2026-12-09 (#142).
    # Water rights and meter readings `comments`; divrec comments, geophysical-log
    # picks and Socrata final permits `comment`; well-permit action history
    # `actionComment`; discharge measurements `measRemarks`; administrative calls
    # `setComments` / `releaseComment`.
    "comments", "comment", "actionComment", "measRemarks", "setComments", "releaseComment",
})

#: Examples of authoritative agency ID numbers. They are published as-is (not dropped,
#: blanked or hashed): public data with no names attached, and the keys that join one
#: dataset to another. Nothing in this module drops them; the test holds that.
AUTHORITATIVE_IDS: frozenset[str] = frozenset({
    "wdid", "receipt", "permit", "wellId", "parcelId", "PARCEL_ID", "MASTER_ID",
    "associatedCaseNumbers", "caseNumber", "usgsSiteId", "usgsStationId", "nidId", "damId",
    "titleNo", "ecmcId", "abbrev", "stationNum",
})

#: Dropped wherever a row is a well. On well-only datasets (well permits, wells)
#: they are dropped outright; on mixed datasets (structures, water rights) they are
#: kept for non-well rows and blanked on well rows with :func:`blank_well_rows`.
WELL_ROW_DROP: frozenset[str] = frozenset({
    "structureName", "waterRightName",
    "utmX", "utmY", "coordsNs", "coordsNsDir", "coordsEw", "coordsEwDir",
    "coordinatesNs", "coordinatesNsDir", "coordinatesEw", "coordinatesEwDir",
    "section", "q160", "q40", "q10", "locationNumber", "locnum",
})

#: Kept but generalized to :data:`PRECISION_DEG` on well rows (rule 3).
GENERALIZE: frozenset[str] = frozenset({"latitude", "longitude"})

#: Socrata mirrors whose column names don't carry the REST spelling's meaning, mapped
#: to the REST column (or rule) they stand for. Checked only with ``socrata=True``,
#: because the words are generic. ``wumm-7awb`` (well permits, checked 2026-12-09)
#: names the well's street address ``address`` / ``city`` / ``stateorprovince`` /
#: ``postal_code``, and ``location`` is a point that repeats latitude/longitude at
#: full precision. Add a dataset's aliases here when a pipeline first reads it.
SOCRATA_ALIASES: dict[str, str] = {
    "address": "physicalAddress",
    "city": "physicalCity",
    "stateorprovince": "physicalStateOrProvince",
    "postal_code": "physicalPostalCode",
    "location": "latitude/longitude at full precision",
}


class PersonalInfoError(ValueError):
    """A column list or a table carries a column the personal-information rule drops."""


def _key(name: str) -> str:
    """Spelling-insensitive key: lowercase, letters and digits only."""
    return re.sub(r"[^0-9a-z]", "", str(name).lower())


_ALWAYS = {_key(c) for c in ALWAYS_DROP}
_WELL_ROW = {_key(c) for c in WELL_ROW_DROP}
_PREFIXES = tuple(_key(p) for p in PREFIXES)
_SOCRATA = {_key(c) for c in SOCRATA_ALIASES}
_NOT_PERSONAL = {_key(c) for c in NOT_PERSONAL}


def is_personal(column: str, *, mixed: bool = False, socrata: bool = False) -> bool:
    """True if rule 2 drops ``column``.

    ``mixed=True`` is for datasets whose rows are not all wells (structures, water
    rights): there the :data:`WELL_ROW_DROP` columns are allowed, because
    :func:`blank_well_rows` blanks them on the well rows. ``socrata=True`` also
    checks the :data:`SOCRATA_ALIASES` of a data.colorado.gov mirror.
    """
    k = _key(column)
    if k in _NOT_PERSONAL:
        return False
    if k in _ALWAYS or k.startswith(_PREFIXES):
        return True
    if socrata and k in _SOCRATA:
        return True
    return (not mixed) and k in _WELL_ROW


def personal_columns(columns: Iterable[str], *, mixed: bool = False,
                     socrata: bool = False) -> list[str]:
    """The members of ``columns`` that rule 2 drops, in their original order."""
    return [c for c in columns if is_personal(c, mixed=mixed, socrata=socrata)]


def check_fields(fields: Iterable[str] | str, *, mixed: bool = False,
                 socrata: bool = False) -> list[str]:
    """Raise :class:`PersonalInfoError` if ``fields`` names a dropped column.

    ``fields`` is a column list or the comma-separated string sent as ``fields=`` /
    ``$select=``. Returns the list unchanged so it can wrap a constant::

        FIELDS = personal_info.check_fields(["receipt", "permit", "latitude", ...])
    """
    cols = [f.strip() for f in fields.split(",")] if isinstance(fields, str) else list(fields)
    bad = personal_columns(cols, mixed=mixed, socrata=socrata)
    if bad:
        raise PersonalInfoError(
            f"personal columns {bad} must not be fetched or published "
            "(GOVERNANCE.md §Personal information in public agency records)")
    return cols


def drop_personal(df: pd.DataFrame, *, mixed: bool = False,
                  socrata: bool = False) -> pd.DataFrame:
    """Return ``df`` without the columns rule 2 drops (for sources that can't select)."""
    return df.drop(columns=personal_columns(df.columns, mixed=mixed, socrata=socrata))


def is_well_type(structure_type: pd.Series) -> pd.Series:
    """True where a DWR ``structureType`` is a well, or blank (the rule treats blank
    as a well, because an unlabeled structure may be someone's domestic well)."""
    s = structure_type.astype("string").str.strip().str.upper()
    return s.isna() | (s == "") | s.str.contains("WELL", na=True)


def blank_well_rows(df: pd.DataFrame, is_well: pd.Series | None = None, *,
                    type_column: str = "structureType") -> pd.DataFrame:
    """Blank the :data:`WELL_ROW_DROP` columns on well rows of a mixed dataset.

    ``is_well`` defaults to :func:`is_well_type` on ``df[type_column]``. Columns not
    present are skipped. Returns a copy.
    """
    out = df.copy()
    mask = is_well_type(out[type_column]) if is_well is None else is_well.astype(bool)
    for col in out.columns:
        if _key(col) in _WELL_ROW:
            out[col] = out[col].astype("object")
            out.loc[mask, col] = pd.NA
    return out


def generalize_coords(df: pd.DataFrame, *, lat: str = "latitude", lon: str = "longitude",
                      exempt: pd.Series | None = None) -> pd.DataFrame:
    """Round well coordinates to 0.01 degree and add ``coord_precision_deg`` (rule 3).

    ``exempt`` is an optional boolean mask of rows that keep full precision: wells on
    a public agency's monitoring network (identified by data source, never inferred
    from a name) or non-well rows of a mixed dataset. Those rows get a blank
    ``coord_precision_deg`` ("as published by the source"); every other row gets
    :data:`PRECISION_DEG`. Returns a copy.
    """
    out = df.copy()
    keep = (pd.Series(False, index=out.index) if exempt is None
            else exempt.reindex(out.index).fillna(False).astype(bool))
    for col in (lat, lon):
        vals = pd.to_numeric(out[col], errors="coerce")
        out[col] = vals.where(keep, vals.round(DECIMALS))
    prec = pd.Series(PRECISION_DEG, index=out.index, dtype="Float64")
    prec[keep] = pd.NA
    out[PRECISION_COLUMN] = prec
    return out


def over_precise_rows(df: pd.DataFrame, *, lat: str = "latitude", lon: str = "longitude",
                      exempt: pd.Series | None = None) -> pd.DataFrame:
    """Rows outside ``exempt`` whose coordinate has more than two decimal places."""
    keep = (pd.Series(False, index=df.index) if exempt is None
            else exempt.reindex(df.index).fillna(False).astype(bool))
    bad = pd.Series(False, index=df.index)
    for col in (lat, lon):
        vals = pd.to_numeric(df[col], errors="coerce")
        bad |= vals.notna() & ((vals - vals.round(DECIMALS)).abs() > 1e-9)
    return df[bad & ~keep]


def single_well_cells(df: pd.DataFrame, *, lat: str = "latitude", lon: str = "longitude",
                      id_column: str | None = None) -> int:
    """How many 0.01-degree cells hold exactly one well (rule 3, residual risk).

    Counts distinct ``id_column`` values per cell when given (so a well with several
    rows counts once), otherwise rows. Rows without both coordinates are ignored.
    """
    pts = pd.DataFrame({
        "lat": pd.to_numeric(df[lat], errors="coerce").round(DECIMALS),
        "lon": pd.to_numeric(df[lon], errors="coerce").round(DECIMALS),
    })
    if id_column is not None:
        pts["id"] = df[id_column].values
    pts = pts.dropna(subset=["lat", "lon"])
    if pts.empty:
        return 0
    grouped = pts.groupby(["lat", "lon"])
    per_cell = grouped["id"].nunique() if id_column is not None else grouped.size()
    return int((per_cell == 1).sum())


def governance_table_columns(markdown: str) -> dict[str, set[str]]:
    """Parse the rule-2 table of GOVERNANCE.md into ``{"drop", "prefix", "generalize",
    "well_rows"}`` sets of column names, so a test can hold this module and the policy
    text in step. A row's rule cell decides the set: ``Generalize`` → generalize;
    ``Keep when ...`` or a ``(well rows)`` dataset → well_rows; otherwise drop.
    Names written with a trailing ``*`` are prefixes."""
    section = markdown.split("**2. Drop these columns.**", 1)[1].split("**3.", 1)[0]
    out: dict[str, set[str]] = {"drop": set(), "prefix": set(), "generalize": set(),
                                "well_rows": set()}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or not cells[1] or set(cells[1]) <= {"-", " "}:
            continue
        dataset, columns, rule = cells
        names = re.findall(r"`([^`]+)`", columns)
        if not names:
            continue
        if rule.startswith("Generalize"):
            bucket = "generalize"
        elif rule.startswith("Keep when") or "(well rows)" in dataset:
            bucket = "well_rows"
        else:
            bucket = "drop"
        for n in names:
            if n.endswith("*"):
                out["prefix"].add(n.rstrip("*"))
            else:
                out[bucket].add(n)
    return out
