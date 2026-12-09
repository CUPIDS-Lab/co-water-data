"""Parser for ``waterrights/transaction`` → decree-transaction rows + structure attributes."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from water_rights import codes, config, schema
from water_rights.parsers._common import (
    blank_to_na,
    load_rows,
    structure_frame,
    to_bool_yes_no,
    to_date,
)

SOURCE = "dwr_transaction"
NAME_FIELD = "waterRightName"


def parse(paths: Iterable[Path], *, vintage: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(transactions, structures)``.

    Units: ``maxDecreedRate`` is a rate in cfs and ``totalVolumetricLimit`` a volume
    in acre-feet; a transaction may carry either or both, so they are two columns
    (``rate_cfs``, ``volume_af``) rather than an amount + unit pair."""
    rows = load_rows(paths)
    if not rows:
        return (pd.DataFrame(columns=schema.TRANSACTION_COLUMNS),
                pd.DataFrame(columns=schema.STRUCTURE_COLUMNS + ["last_modified"]))
    # Every requested field, even one the API omitted from all rows.
    raw = pd.DataFrame(rows).reindex(columns=config.load_sources_config()[SOURCE]["fields"])
    num = lambda c: pd.to_numeric(raw[c], errors="coerce")
    legend = codes.decoded_legend()
    plan_legend = codes.decoded_plan_legend()
    facts = pd.DataFrame({
        "transaction_id": num("WaterRightNum").astype("Int64"),
        "wdid": raw["wdid"].astype(str),
        "permit": blank_to_na(raw["permit"]),
        "division": num("division").astype("Int64"),
        "water_district": num("waterDistrict").astype("Int64"),
        "case_number": blank_to_na(raw["caseNumber"]),
        "case_number_url": blank_to_na(raw["caseNumberUrl"]),
        "adjudication_type": blank_to_na(raw["adjudicationType"]),
        "adjudication_type_decoded": blank_to_na(raw["adjudicationType"]).map(
            lambda v: codes.decode_adjudication_type(v, legend)),   # DWR legend, #143
        "adjudication_date": to_date(raw["adjudicationDate"]),
        "prior_adjudication_date": to_date(raw["priorAdjudicationDate"]),
        "appropriation_date": to_date(raw["appropriationDate"]),
        "signature_date": to_date(raw["signatureDate"]),
        "admin_number": num("adminNumber").astype(float),
        "order_number": num("orderNumber").astype("Int64"),
        "priority_number": blank_to_na(raw["priorityNumber"]),
        "rate_cfs": num("maxDecreedRate").astype(float),
        "volume_af": num("totalVolumetricLimit").astype(float),
        "decreed_uses": blank_to_na(raw["decreedUses"]),
        "seasonal_limitation": to_bool_yes_no(raw["seasonalLimitation"]),
        "associated_wdid": blank_to_na(raw["associatedWdid"]),
        "plan_type": blank_to_na(raw["planType"]),
        "plan_type_decoded": blank_to_na(raw["planType"]).map(
            lambda v: codes.decode_plan_type(v, plan_legend)),   # HydroBase aug_role, #143
        "plan_wdid": blank_to_na(raw["planWdid"]),
        "last_modified": raw["lastModified"].astype("string").astype(object),
        "source": SOURCE,
        "vintage": vintage,
    })
    return facts[schema.TRANSACTION_COLUMNS], structure_frame(raw, NAME_FIELD)
