"""Parse one saved DWR REST page into a frame with exactly the requested columns.

Offline: reads files under ``data/original/`` and never touches the network.
A page carrying a column that was not requested fails to parse, so a change on
DWR's side can never slip an unrequested (possibly personal) column into the
outputs (issue #93).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def read_page(path: Path) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"{Path(path).name}: not a DWR REST result (no ResultList)")
    count = doc.get("ResultCount")
    if count is not None and count != len(doc["ResultList"]):
        raise ValueError(f"{Path(path).name}: truncated page "
                         f"(ResultCount={count}, rows={len(doc['ResultList'])})")
    return doc


def _text(value):
    """Normalize Windows line breaks inside text (DWR sends ``\\r\\n`` in some fields)."""
    if isinstance(value, str) and "\r" in value:
        return value.replace("\r\n", "\n").replace("\r", "\n")
    return value


def parse_page(path: Path, fields: list[str]) -> pd.DataFrame:
    """One page -> a frame whose columns are ``fields`` (values untyped; see ``schema``)."""
    rows = read_page(path)["ResultList"]
    unknown = sorted({k for r in rows for k in r} - set(fields))
    if unknown:
        raise ValueError(f"{Path(path).name}: unrequested field(s) in response: {unknown}")
    data = {c: pd.Series([_text(r.get(c)) for r in rows], dtype=object) for c in fields}
    return pd.DataFrame(data, columns=fields)
