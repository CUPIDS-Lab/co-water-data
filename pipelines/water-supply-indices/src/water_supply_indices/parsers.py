"""Parser: a saved Socrata row list -> one frame (offline)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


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
