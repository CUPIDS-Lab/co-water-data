"""Parser for CO DWR / CDSS telemetry daily time series.

The CDSS REST API v2 ``telemetrytimeseriesday`` returns (confirmed against the
live API)::

    {"ResultList": [
        {"abbrev": "GRERESCO", "parameter": "STORAGE",
         "measDate": "2025-06-18T00:00:00", "measValue": 138214.0,
         "measUnit": "acft", "flagA": "", "flagB": "", "measCount": 1,
         "modified": "..."},
        ...],
     "ResultCount": 1234, "PageCount": 1}

The measurement is ``measValue`` (not ``value``); the date is ``measDate``. We
map the CDSS ``parameter`` code to a canonical ``variable`` and reshape to tidy
long. ``flagA``/``flagB`` carry CDSS quality flags → ``qa_flag``, tagged with
their field (``A:O B:Eqp``) because the same code can appear in either field
(``*`` does). An absent flag is ``null`` in the JSON; it is skipped, never written
as the string ``"None"`` (#41). No flag at all → NA.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from reservoir import schema
from reservoir.sources import Artifact

# CDSS parameter code → (canonical variable, concept). ⚠️ confirm codes live.
PARAM_MAP = {
    "STORAGE": ("storage_af", "reservoir.storage_af"),
    "ELEV": ("elevation_ft", "reservoir.elevation_ft"),
}


def qa_flag(row: dict) -> str | None:
    """``A:<flagA> B:<flagB>``, skipping null/blank fields; None when both are empty."""
    parts = []
    for tag, key in (("A", "flagA"), ("B", "flagB")):
        val = row.get(key)
        if val is not None and str(val).strip():
            parts.append(f"{tag}:{str(val).strip()}")
    return " ".join(parts) or None


def parse(path: Path, artifact: Artifact) -> pd.DataFrame:
    payload = json.loads(Path(path).read_text())
    rows = payload.get("ResultList", []) or []
    records = []
    for r in rows:
        param = r.get("parameter") or artifact.metadata.get("param")
        if param not in PARAM_MAP:
            continue
        variable, concept = PARAM_MAP[param]
        flag = qa_flag(r)
        records.append({
            "source": "dwr_cdss",
            "vintage": artifact.vintage,
            "reservoir_id": r.get("abbrev") or artifact.metadata.get("reservoir_id"),
            "reservoir_name": artifact.metadata.get("reservoir_name"),
            "datetime": r.get("measDate") or r.get("measDateTime"),
            "variable": variable,
            "value": r.get("measValue"),  # CDSS field is measValue, not value
            "unit": schema.VARIABLES[variable],
            "qa_flag": flag or pd.NA,
            "concept": concept,
        })
    df = pd.DataFrame.from_records(records, columns=schema.LONG_COLUMNS)
    return schema.normalize_long(df)
