"""The schema contract: every DWR field is mapped, and violations are rejected."""
import pandas as pd
import pandera.errors
import pytest

from admin_calls import config, schema
from admin_calls.parsers import dwr_calls


def test_every_requested_field_is_mapped_and_published():
    fields = config.load_sources_config()["fields"]
    assert set(fields) == set(schema.RAW_TO_COLUMN)
    assert set(schema.RAW_TO_COLUMN.values()) <= set(schema.CALL_COLUMNS)


def _valid(payload) -> pd.DataFrame:
    df = dwr_calls.frame_from_records(payload["ResultList"])
    df.insert(0, "vintage", "current")
    df.insert(0, "source", "dwr_calls_historical")
    return schema.with_reference_names(df)


def test_unknown_call_type_is_rejected(historical_payload):
    df = _valid(historical_payload)
    df.loc[0, "call_type"] = "MYSTERY CALL"
    with pytest.raises(pandera.errors.SchemaError):
        schema.validate(df)


def test_duplicate_call_number_is_rejected(historical_payload):
    df = _valid(historical_payload)
    df.loc[1, "call_number"] = df.loc[0, "call_number"]
    with pytest.raises(pandera.errors.SchemaError):
        schema.validate(df)


def test_admin_number_decodes_to_the_published_priority_date(active_payload):
    for rec in active_payload["ResultList"]:
        first, _ = schema.admin_number_dates(rec["priorityAdminNumber"])
        assert first == rec["priorityDate"][:10]
    # A subordinated right: adjudication date . appropriation date.
    assert schema.admin_number_dates(26302.23953) == ("1922-01-05", "1915-08-01")
