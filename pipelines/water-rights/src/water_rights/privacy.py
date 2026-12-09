"""Personal information in DWR water-rights records (issue #93).

Implements the rule in ``docs/governance/GOVERNANCE.md`` → *Personal information
in public agency records* (adopted in PR #112) for the two water-rights
endpoints. In short:

1. **Never fetch personal columns.** Each endpoint is called with ``fields=``
   (``data/lookups/sources.yaml``). No contact, PLSS legal-location (``section``,
   ``q10/q40/q160``), section-line footage, UTM, ``comments`` (free text that can
   name people) or ``moreInformation`` field is requested. Anything else the API
   returns anyway is dropped before the response is written.
2. **Names of wells are dropped.** ``structureName`` (net amounts) and
   ``waterRightName`` (transactions) are kept when ``structureType`` is not a
   well (ditch, reservoir, pipeline, spring, ...) and replaced with null when it
   is a well (any type containing "well": Well, Well Field, Well Group) or blank.
   ``structureName`` is often the owner's surname for a well.
3. **Well coordinates are generalized to 0.01°** (about 1.1 km × 0.85 km); the
   processed structures table records ``coord_precision_deg = 0.01`` on those
   rows.

A water-rights endpoint can select columns but not rows, so rules 2–3 run in
``fetch`` on each page **before** it is written to ``data/original/``, and no
HTTP cache is kept on disk, so a well's name never persists (GOVERNANCE rule 1,
"the fetch step drops them before it writes the raw file"). The parsers apply the
same function again; it is idempotent.

When the shared ``co_pipeline_core`` helper for this rule (#115) lands, this
module should delegate to it.
"""
from __future__ import annotations

from collections.abc import Iterable

#: Decimal places kept on a well's latitude/longitude (GOVERNANCE rule 3).
COORD_DECIMALS = 2
COORD_PRECISION_DEG = 0.01

NAME_FIELDS = ("structureName", "waterRightName")

#: Columns GOVERNANCE rule 2 drops (lower-cased DWR spellings) that could appear
#: on a water-rights endpoint or any DWR endpoint, plus water rights' ``comments``.
DROPPED_COLUMNS: frozenset[str] = frozenset({
    "parcelname", "parcelid", "utmx", "utmy", "coordsns", "coordsnsdir", "coordsew",
    "coordsewdir", "coordinatesns", "coordinatesnsdir", "coordinatesew",
    "coordinatesewdir", "section", "q160", "q40", "q10", "wellname", "contact",
    "associatedcontacts", "primaryname", "primarycontact", "applicantname",
    "inspector", "assignedto", "claimant", "measmadeby", "comments",
})
#: Column-name prefixes that are always dropped (every contact*/physical* column).
DROPPED_PREFIXES: tuple[str, ...] = ("contact", "physical")


def is_well(structure_type) -> bool:
    """True for a well-type structure, or a blank/unknown type (fails safe)."""
    if not isinstance(structure_type, str) or not structure_type.strip():
        return True
    return "well" in structure_type.lower()


def name_is_public(structure_type) -> bool:
    """True if a structure of this type may carry its name in the published data."""
    return not is_well(structure_type)


def dropped(fields: Iterable[str]) -> list[str]:
    """The given column names that GOVERNANCE rule 2 drops (should be empty)."""
    out = []
    for f in fields:
        k = f.lower().replace("_", "")
        if k in DROPPED_COLUMNS or k.startswith(DROPPED_PREFIXES):
            out.append(f)
    return out


def _round(value):
    return round(float(value), COORD_DECIMALS) if isinstance(value, (int, float)) else value


def minimize_record(row: dict, allowed_fields: Iterable[str] | None = None) -> dict:
    """Return a copy of one API record with the rule applied.

    ``allowed_fields`` (the requested ``fields=`` list) drops anything else the API
    returned; dropped columns go regardless. Idempotent.
    """
    allowed = set(allowed_fields) if allowed_fields else None
    banned = set(dropped(row))
    out = {k: v for k, v in row.items()
           if k not in banned and (allowed is None or k in allowed)}
    if is_well(out.get("structureType")):
        for f in NAME_FIELDS:
            if f in out:
                out[f] = None
        for f in ("latitude", "longitude"):
            if out.get(f) is not None:
                out[f] = _round(out[f])
    return out


def minimize_payload(payload: dict, allowed_fields: Iterable[str] | None = None) -> dict:
    """Apply :func:`minimize_record` to every row of a CDSS response envelope."""
    allowed = list(allowed_fields) if allowed_fields else None
    out = dict(payload)
    out["ResultList"] = [minimize_record(r, allowed) for r in payload.get("ResultList", [])]
    return out
