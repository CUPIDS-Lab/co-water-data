"""Personal information in DWR structure records (issue #93), applied before a page is saved.

``docs/governance/GOVERNANCE.md`` §Personal information in public agency records, via
the shared helper ``co_pipeline_core.personal_info`` (#115). Structures are a
**mixed** dataset: ditches, canals, tunnels, pipelines and reservoirs keep their names
and full coordinates; wells (and structures with no type, which the rule treats as
wells) do not.

1. **Never fetch personal columns.** Every request names its columns with
   ``fields=`` (``sources.yaml``, checked by ``personal_info.check_fields(...,
   mixed=True)``): ``associatedContacts``, the PLSS legal location, the section-line
   footage and the from / to / group structure names are never requested.
2. **Well rows lose their name, alias and UTM coordinates**, and
3. **their latitude/longitude are rounded to 0.01 degree.**

The API selects columns but not rows, so 2–3 run on each page in ``fetch`` **before**
it is written to ``data/original/`` (GOVERNANCE rule 1: "the fetch step drops them
before it writes the raw file"), and no HTTP cache is kept on disk. ``clean`` applies
the same rule again on the frame (idempotent) and adds ``coord_precision_deg``.
"""
from __future__ import annotations

import json

import pandas as pd
from co_pipeline_core import personal_info

#: Columns blanked on well rows: the helper's well-row list, plus the alias list
#: (an alias can repeat the owner's name) and the telemetry station name.
WELL_ROW_BLANK = {c for c in personal_info.WELL_ROW_DROP} | {"associatedAkas", "stationName"}
#: Raw coordinate names rounded on well rows.
COORDS = {"latdecdeg", "longdecdeg", "latitude", "longitude"}


def _is_well(record: dict) -> bool:
    return bool(personal_info.is_well_type(pd.Series([record.get("structureType")])).iloc[0])


def minimize_record(record: dict) -> dict:
    """Blank the well-row columns and round the coordinates of one well record."""
    if "structureType" not in record or not _is_well(record):
        return record
    out = dict(record)
    for k, v in record.items():
        if k in WELL_ROW_BLANK or personal_info.is_personal(k):
            out[k] = None
        elif k in COORDS and isinstance(v, (int, float)):
            out[k] = round(v, personal_info.DECIMALS)
    return out


def minimize_payload(content: bytes) -> bytes:
    """A DWR result page with every well record minimized (other bytes as sent when
    nothing changes, so a page without wells keeps its original checksum)."""
    doc = json.loads(content)
    rows = doc.get("ResultList") or []
    new = [minimize_record(r) for r in rows]
    if new == rows:
        return content
    doc["ResultList"] = new
    return json.dumps(doc, separators=(",", ":")).encode()
