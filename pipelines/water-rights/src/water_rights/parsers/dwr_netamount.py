"""Parser for ``waterrights/netamount`` → net-amount rows + structure attributes."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from water_rights import config, schema
from water_rights.parsers._common import (
    blank_to_na,
    load_rows,
    structure_frame,
    to_bool_yes_no,
    to_date,
)

SOURCE = "dwr_netamount"
NAME_FIELD = "structureName"


def parse(paths: Iterable[Path], *, vintage: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(net_amounts, structures)``; ``structures`` has one row per input row
    (``clean`` collapses it to one row per WDID)."""
    rows = load_rows(paths)
    if not rows:
        return (pd.DataFrame(columns=schema.NET_AMOUNT_COLUMNS),
                pd.DataFrame(columns=schema.STRUCTURE_COLUMNS + ["last_modified"]))
    # Every requested field, even one the API omitted from all rows.
    raw = pd.DataFrame(rows).reindex(columns=config.load_sources_config()[SOURCE]["fields"])
    num = lambda c: pd.to_numeric(raw[c], errors="coerce")
    facts = pd.DataFrame({
        "right_id": num("waterRightNetAmtNum").astype("Int64"),
        "wdid": raw["wdid"].astype(str),
        "permit": blank_to_na(raw["permit"]),
        "division": num("division").astype("Int64"),
        "water_district": num("waterDistrict").astype("Int64"),
        "admin_number": num("adminNumber").astype(float),
        "order_number": num("orderNumber").astype("Int64"),
        "priority_number": blank_to_na(raw["priorityNumber"]),
        "appropriation_date": to_date(raw["appropriationDate"]),
        "adjudication_date": to_date(raw["adjudicationDate"]),
        "prior_adjudication_date": to_date(raw["priorAdjudicationDate"]),
        "unit": raw["decreedUnits"].map(schema.UNITS),
        "net_absolute": num("netAbsolute").astype(float),
        "net_conditional": num("netConditional").astype(float),
        "net_apex_absolute": num("netApexAbsolute").astype(float),
        "net_apex_conditional": num("netApexConditional").astype(float),
        "decreed_uses": blank_to_na(raw["decreedUses"]),
        "seasonal_limitation": to_bool_yes_no(raw["seasonalLimitation"]),
        "associated_case_numbers": blank_to_na(raw["associatedCaseNumbers"]),
        "last_modified": raw["lastModified"].astype("string").astype(object),
        "source": SOURCE,
        "vintage": vintage,
    })
    return facts[schema.NET_AMOUNT_COLUMNS], structure_frame(raw, NAME_FIELD)
