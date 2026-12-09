"""DWR REST ``wellpermits/wellpermitactionhistory`` pages → DataFrame (#140).

Same envelope as ``wellpermit``. Only :data:`well_permits.sources.ACTION_FIELDS`
are kept (anything else DWR sends is dropped, then ``drop_personal`` runs as a
safety net). The division is the partition's, read from the page's file name.
``actionDate`` is kept as the local calendar date DWR wrote (``YYYY-MM-DD``):
recent actions carry a time of day, older ones midnight, and converting through
UTC would move late-evening actions to the next day.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

from well_permits import sources
from well_permits.parsers.dwr_rest import read_page


def parse(path: Path, columns: list[str]) -> pd.DataFrame:
    window, _page = sources.parse_action_path(path)
    df = pd.DataFrame(read_page(path)).reindex(columns=columns)
    df = personal_info.drop_personal(df)
    for col in df.columns:
        df[col] = df[col].map(lambda v: v.strip() if isinstance(v, str) else v).replace("", pd.NA)
    df["actionDate"] = df["actionDate"].astype("string").str.slice(0, 10)
    df.insert(df.columns.get_loc("permit") + 1, "division", window.division)
    df["division"] = df["division"].astype("Int64")
    return df
