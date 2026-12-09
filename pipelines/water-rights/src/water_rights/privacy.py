"""Personal information in DWR water-rights records (issue #93).

Applies ``docs/governance/GOVERNANCE.md`` → *Personal information in public agency
records* through the shared helper :mod:`co_pipeline_core.personal_info` (#115).
Water rights is a **mixed** dataset (ditches and reservoirs alongside wells), so:

1. **Never fetch personal columns.** Each endpoint is called with ``fields=``
   (``data/lookups/sources.yaml``), checked by ``personal_info.check_fields(...,
   mixed=True)``. The lists also leave out ``comments`` (free text that can name
   people), the PLSS legal location, section-line footage, UTM and
   ``moreInformation``. ``permit`` (a well's permit number) is fetched and published:
   authoritative ID numbers are kept (GOVERNANCE.md; maintainer decision 2026-12-09,
   #103).
2. **Well rows lose their name.** ``structureName`` / ``waterRightName`` (the
   helper's ``WELL_ROW_DROP`` columns) are blanked when ``structureType`` is a well
   or blank (``personal_info.is_well_type``) and kept for ditches, reservoirs,
   pipelines, springs and other non-well structures.
3. **Well coordinates are generalized to 0.01°** (``personal_info.DECIMALS``); the
   processed structures table carries ``coord_precision_deg``.

The API selects columns but not rows, so rules 2–3 run on every page in ``fetch``
**before** it is written to ``data/original/`` (GOVERNANCE rule 1: "the fetch step
drops them before it writes the raw file"), and no HTTP cache is kept on disk. The
helper works on DataFrames; the raw page is JSON, so :func:`minimize_payload`
applies the helper's definitions record by record (keeping the JSON types intact).
The parsers re-apply it; it is idempotent.
"""
from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
from co_pipeline_core import personal_info

COORD_DECIMALS = personal_info.DECIMALS
COORD_PRECISION_DEG = personal_info.PRECISION_DEG
_GENERALIZE = tuple(personal_info.GENERALIZE)


def _well_row_column(name: str) -> bool:
    """A column the rule keeps on a mixed dataset but blanks on well rows."""
    return (personal_info.is_personal(name)
            and not personal_info.is_personal(name, mixed=True))


def check_fields(fields: Iterable[str]) -> list[str]:
    """Raise if a fetch list or schema names a column the rule drops (mixed dataset)."""
    return personal_info.check_fields(list(fields), mixed=True)


def well_mask(structure_types: Iterable) -> pd.Series:
    """Boolean Series: True where the structure type is a well or blank."""
    return personal_info.is_well_type(pd.Series(list(structure_types), dtype="object"))


def is_well(structure_type) -> bool:
    return bool(well_mask([structure_type]).iloc[0])


def name_is_public(structure_type) -> bool:
    """True if a structure of this type may carry its name in the published data."""
    return not is_well(structure_type)


def _minimize(row: dict, well: bool, allowed: set | None) -> dict:
    out = {k: v for k, v in row.items()
           if not personal_info.is_personal(k, mixed=True)
           and (allowed is None or k in allowed)}
    if well:
        for k in out:
            if _well_row_column(k):
                out[k] = None
        for k in _GENERALIZE:
            if isinstance(out.get(k), (int, float)):
                out[k] = round(float(out[k]), COORD_DECIMALS)
    return out


def minimize_records(rows: list[dict], allowed_fields: Iterable[str] | None = None) -> list[dict]:
    """Apply the rule to a list of API records (one vectorized well test per call)."""
    allowed = set(allowed_fields) if allowed_fields else None
    wells = well_mask(r.get("structureType") for r in rows).tolist() if rows else []
    return [_minimize(r, w, allowed) for r, w in zip(rows, wells)]


def minimize_record(row: dict, allowed_fields: Iterable[str] | None = None) -> dict:
    return minimize_records([row], allowed_fields)[0]


def minimize_payload(payload: dict, allowed_fields: Iterable[str] | None = None) -> dict:
    """Apply the rule to every row of a CDSS response envelope."""
    out = dict(payload)
    out["ResultList"] = minimize_records(payload.get("ResultList", []), allowed_fields)
    return out
