"""Parsers: a saved DWR REST response or Socrata row list -> one frame (offline)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def parse_rest(path: Path, fields: list[str]) -> pd.DataFrame:
    """One DWR REST response -> a frame with exactly ``fields`` as columns.

    Raises if the response is not one complete page (``PageCount`` must be 1 and
    ``ResultCount`` must equal the rows returned) or if it carries a column that was
    not requested (a personal column must never slip through, #93).
    """
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"{Path(path).name}: not a DWR REST result (no ResultList)")
    rows = doc["ResultList"]
    count, pages = doc.get("ResultCount"), doc.get("PageCount", 1)
    if pages != 1 or (count is not None and count != len(rows)):
        raise ValueError(f"{Path(path).name}: incomplete page (ResultCount={count}, "
                         f"rows={len(rows)}, PageCount={pages})")
    unknown = sorted({k for r in rows for k in r} - set(fields))
    if unknown:
        raise ValueError(f"{Path(path).name}: unrequested field(s) in response: {unknown}")
    return pd.DataFrame.from_records(rows, columns=fields)


def parse_socrata(path: Path, select: list[str]) -> pd.DataFrame:
    """A saved Socrata row list -> a frame with exactly ``select`` as columns (text).

    Socrata omits null cells, so a missing key is a null. A ``url`` cell
    (``{"url": ...}``) is flattened to the URL.
    """
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError(f"{Path(path).name}: not a Socrata row list")  # noqa: TRY004  (bad data)
    unknown = sorted({k for r in rows for k in r} - set(select))
    if unknown:
        raise ValueError(f"{Path(path).name}: unselected column(s) in response: {unknown}")
    flat = [{k: (v.get("url") if isinstance(v, dict) else v) for k, v in r.items()} for r in rows]
    return pd.DataFrame.from_records(flat, columns=select)
