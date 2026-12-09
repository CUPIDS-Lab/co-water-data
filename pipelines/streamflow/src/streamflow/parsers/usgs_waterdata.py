"""Parser for the USGS Water Data OGC API ``daily`` collection (vintage ``ogcapi``).

The legacy WaterServices ``dv`` service is decommissioned on 2027-02-22 (#74);
``parsers/usgs_nwis.py`` keeps parsing raw files saved before the switch. This
module parses the replacement, a GeoJSON FeatureCollection (confirmed live
2026-12-09)::

    {"type": "FeatureCollection",
     "features": [
        {"properties": {"time": "2024-06-03", "value": "12400",
                        "unit_of_measure": "ft^3/s",
                        "approval_status": "Approved", "qualifier": null,
                        "monitoring_location_id": "USGS-09095500",
                        "parameter_code": "00060", "statistic_id": "00003",
                        "time_series_id": "..."}}, ...],
     "links": [{"rel": "next", "href": "...?cursor=..."}, ...]}

``fetch.py`` follows the ``next`` cursor and saves every page's features in one
file, so this parser sees the whole period of record. A site with no data
returns an empty ``features`` list (HTTP 200), which yields an empty frame.

``qa_flag`` keeps the legacy codes so flags stay comparable across vintages:
``approval_status`` becomes ``A`` (Approved) or ``P`` (Provisional), followed by
the qualifiers. Qualifiers the legacy service also reported map to its NWIS codes
(``ESTIMATED`` -> ``e``, ``ICE`` -> ``Ice``, ``SEASONAL`` -> ``Ssn``, ``REVISED`` -> ``R``,
``ZEROFLOW`` -> ``ZFL``); any other qualifier is kept verbatim (e.g. ``OTHERAGENCY``).
Flags are kept, never used to drop a row.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from streamflow import schema
from streamflow.parsers.usgs_nwis import PARAM_MAP
from streamflow.sources import Artifact

APPROVAL = {"approved": "A", "provisional": "P"}
# Qualifiers the legacy dv service reported as NWIS codes, mapped back to those codes
# so flags compare across vintages (checked on all 33 gages of the 2026-06 curated seed, 2026-12-09).
# Qualifiers the legacy service never emitted (OTHERAGENCY, EQUIP, BACKWATER, DRY,
# FORCEINTERPOLATION, RATINGDEV, DAYUNKNOWN, ...) are kept verbatim: new information.
QUALIFIER = {"ESTIMATED": "e", "ICE": "Ice", "SEASONAL": "Ssn", "REVISED": "R",
             "ZEROFLOW": "ZFL"}
# Units the API reports per parameter; anything else is a contract change, not data.
EXPECTED_UNIT = {"00060": "ft^3/s", "00065": "ft"}


def qa_flag(approval_status, qualifier) -> str | None:
    """Compose a legacy-style flag (``"A"``, ``"P e"``, ``"A Ice"``) or ``None``."""
    parts = []
    if approval_status:
        parts.append(APPROVAL.get(str(approval_status).strip().lower(), str(approval_status)))
    if isinstance(qualifier, str):
        qualifier = [qualifier]
    for q in qualifier or []:
        parts.append(QUALIFIER.get(str(q).strip().upper(), str(q).strip()))
    return " ".join(p for p in parts if p) or None


def parse(path: Path, artifact: Artifact) -> pd.DataFrame:
    payload = json.loads(Path(path).read_text())
    records = []
    for feat in payload.get("features", []) or []:
        p = feat.get("properties", {}) or {}
        loc = p.get("monitoring_location_id") or ""
        site_id = loc.split("-", 1)[1] if loc.startswith("USGS-") else (
            loc or artifact.metadata.get("site_id"))
        param_cd = p.get("parameter_code") or artifact.metadata.get("param_cd")
        variable, concept = PARAM_MAP.get(
            param_cd, (artifact.metadata.get("variable", "discharge_cfs"),
                       "streamflow.discharge_cfs"))
        unit = p.get("unit_of_measure")
        if unit and EXPECTED_UNIT.get(param_cd) and unit != EXPECTED_UNIT[param_cd]:
            raise ValueError(f"{loc} {param_cd}: unexpected unit {unit!r} "
                             f"(expected {EXPECTED_UNIT[param_cd]!r}); refusing to relabel")
        try:
            val = float(p.get("value"))
        except (TypeError, ValueError):
            val = None
        flag = qa_flag(p.get("approval_status"), p.get("qualifier"))
        records.append({
            "source": "usgs_nwis",
            "vintage": artifact.vintage,
            "site_id": site_id,
            # The daily collection carries no station name; use the seed's.
            "site_name": artifact.metadata.get("site_name"),
            "datetime": p.get("time"),
            "variable": variable,
            "value": val,
            "unit": schema.VARIABLES.get(variable),
            "qa_flag": flag if flag is not None else pd.NA,
            "concept": concept,
        })
    df = pd.DataFrame.from_records(records, columns=schema.LONG_COLUMNS)
    return schema.normalize_long(df)
