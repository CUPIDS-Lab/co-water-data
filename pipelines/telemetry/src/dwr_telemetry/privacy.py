"""Personal information in DWR telemetry records (issue #93), applied before a page is saved.

``docs/governance/GOVERNANCE.md`` §Personal information in public agency records, via
the shared helper ``co_pipeline_core.personal_info`` (#115). The telemetry inventory
is a **mixed** dataset: stream gages, ditches, tunnels and reservoirs keep their
station names and full coordinates; well-type stations (the groundwater-level stations and any other
station typed a well, or untyped, which the rule treats as a well)
lose ``stationName`` and have latitude/longitude rounded to 0.01 degree. The
monitoring-network exception (rule 3) is not used: the rule is applied uniformly.

1. **Never fetch personal columns.** Every request names its columns with
   ``fields=`` (``sources.yaml``, checked by ``personal_info.check_fields(...,
   mixed=True)``): the discharge measurements' ``measMadeBy`` (staff initials) and
   ``measRemarks`` (free text) are never requested.
2-3. Well rows are minimized in ``fetch`` **before** the page is written to
   ``data/original/`` (the API selects columns, not rows), and no HTTP cache is kept on
   disk. ``clean`` applies the rule again on the frame and adds ``coord_precision_deg``.
"""
from __future__ import annotations

import json

import pandas as pd
from co_pipeline_core import personal_info

#: Columns blanked on well rows: the helper's well-row list, plus the station name
#: (a well's name is often its owner's) and any alias list.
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
