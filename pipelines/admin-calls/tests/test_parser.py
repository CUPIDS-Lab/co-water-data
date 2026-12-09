"""The parser against trimmed real DWR responses (fixtures captured 2026-12-08)."""
import json

import pandas as pd
import pytest

from admin_calls import schema
from admin_calls.parsers import dwr_calls
from admin_calls.sources import Artifact


def _parse(path, slug="dwr_calls_historical"):
    return dwr_calls.parse(path, Artifact(slug, "current", "u", path))


def test_historical_fixture_parses_to_the_contract(fixtures_dir):
    df = _parse(fixtures_dir / "dwr_calls_historical_sample.json")
    assert list(df.columns) == schema.LONG_COLUMNS
    assert len(df) == 13
    schema.validate(schema.with_reference_names(df))   # raises on a contract violation
    assert set(df["call_type"]) == set(schema.CALL_TYPES)


def test_release_dates_and_active_flag(fixtures_dir):
    df = _parse(fixtures_dir / "dwr_calls_historical_sample.json").set_index("call_number")
    still_on = df.loc[37168]
    assert still_on["is_active"] and pd.isna(still_on["released_at"])
    # Released across a year boundary; the local date is the first 10 characters.
    winter = df.loc[27720]
    assert not winter["is_active"]
    assert (winter["set_date"], winter["released_date"]) == ("2020-11-01", "2021-04-15")
    assert winter["set_at"] == "2020-11-01T08:00:00-07:00"


def test_identifiers_and_priority_fields_keep_their_form(fixtures_dir):
    df = _parse(fixtures_dir / "dwr_calls_active_sample.json", "dwr_calls_active")
    row = df.set_index("call_number").loc[39869]
    assert row["priority_admin_number"] == pytest.approx(26302.23953, abs=1e-6)
    assert row["priority_date"] == "1922-01-05"
    hist = _parse(fixtures_dir / "dwr_calls_historical_sample.json").set_index("call_number")
    assert hist.loc[1653, "location_wdid"] == "0200824"      # leading zero = water district 02
    assert hist.loc[37168, "bounding_wdid"] == "2500505"


def test_missing_values_stay_missing(fixtures_dir):
    df = _parse(fixtures_dir / "dwr_calls_historical_sample.json").set_index("call_number")
    assert pd.isna(df.loc[9713, "water_source"])
    assert pd.isna(df.loc[12701, "location_stream_mile"])


def test_non_envelope_body_is_a_parse_error(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps("Error: Exceeded Daily Data Limit"))
    with pytest.raises(ValueError):
        _parse(p)


def test_every_saved_page_is_read(tmp_path, historical_payload):
    rows = historical_payload["ResultList"]
    p1, p2 = tmp_path / "h.json", tmp_path / "h_p2.json"
    p1.write_text(json.dumps({**historical_payload, "PageCount": 2, "ResultList": rows[:5]}))
    p2.write_text(json.dumps({**historical_payload, "PageCount": 2, "ResultList": rows[5:]}))
    assert dwr_calls.page_paths(p1) == [p1, p2]
    assert len(_parse(p1)) == len(rows)
