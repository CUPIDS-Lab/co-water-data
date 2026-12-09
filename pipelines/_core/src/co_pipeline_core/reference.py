"""One shared copy of the DWR reference lookups for every pipeline (issue #94).

The code lists other DWR datasets join through (water divisions and districts,
counties, designated basins, groundwater management districts, station flags,
telemetry parameters, the stream network ...) are built and committed **once**, by
the ``dwr-reference`` pipeline, under ``pipelines/dwr-reference/data/lookups/``.
Pipelines read them through :func:`load` instead of keeping their own copies::

    from co_pipeline_core import reference
    districts = reference.load("waterdistrict")      # division, waterDistrict, waterDistrictName
    stations.merge(districts, left_on="water_district", right_on="waterDistrict")

Column names are DWR's own (``waterDistrict``, ``gnisId``), so a lookup also joins
to any raw DWR response on the same name. Set ``DWR_REFERENCE_LOOKUPS`` to read
from another directory. The table list and provenance are in that directory's
``manifest.csv``; see ``pipelines/dwr-reference/docs/data-dictionary.md``.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd

#: ``pipelines/dwr-reference/data/lookups`` in this checkout (``_core`` is installed
#: as an editable path dependency, so this resolves inside the repository).
DEFAULT_LOOKUPS = Path(__file__).resolve().parents[3] / "dwr-reference" / "data" / "lookups"

#: Integer code columns (nullable) and numeric measures; everything else is text,
#: so codes with leading zeros (``gnisId``) survive.
INT_COLUMNS = {"division", "waterDistrict", "startIyr", "endIyr", "tributaryToLevel",
               "designatedBasinId", "managementDistrictId"}
FLOAT_COLUMNS = {"streamLength", "tributaryToStreamMile"}

_WDID = re.compile(r"(\d{2})\d{5}[A-Z]?")


def lookups_dir() -> Path:
    return Path(os.environ.get("DWR_REFERENCE_LOOKUPS") or DEFAULT_LOOKUPS)


def available() -> list[str]:
    """Names of the lookup tables present (``manifest.csv`` order)."""
    manifest = lookups_dir() / "manifest.csv"
    if not manifest.exists():
        return []
    return list(pd.read_csv(manifest, dtype=str)["table"])


def load(name: str) -> pd.DataFrame:
    """Read one lookup table with stable types (``Int64`` codes, text identifiers)."""
    path = lookups_dir() / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(f"no DWR reference table {name!r} in {lookups_dir()} "
                                f"(have: {', '.join(available()) or 'none'})")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in df.columns:
        blank = df[col] == ""
        if col in INT_COLUMNS:
            df[col] = pd.to_numeric(df[col].mask(blank)).astype("Int64")
        elif col in FLOAT_COLUMNS:
            df[col] = pd.to_numeric(df[col].mask(blank))
        else:
            df[col] = df[col].mask(blank)   # blank -> missing; text stays text
    return df


def water_district_of_wdid(wdid: str) -> int | None:
    """The water district a WDID belongs to (its first two digits), or ``None``.

    A WDID is seven digits (district + structure number), sometimes followed by a
    one-letter suffix in telemetry abbreviations (``0203358B``). Anything else
    (``CHERESCO``) is not a WDID and returns ``None``.
    """
    m = _WDID.fullmatch(str(wdid).strip())
    return int(m.group(1)) if m else None
