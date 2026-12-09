"""Parsers against trimmed real responses, fetched 2026-12-09 with the pipeline's own
column lists. The REST fixture is the first 12 rows of a ``receipt=0*`` page plus the
one row of ``receipt=0001898``, a record with no water division."""
import json

import pandas as pd

from well_permits import sources
from well_permits.parsers import dwr_rest, socrata


def test_rest_page_parses_to_the_fetch_columns(fixtures_dir):
    df = dwr_rest.parse(fixtures_dir / "dwr_wellpermit_receipt0_sample.json",
                        sources.WELLPERMIT_FIELDS)
    assert list(df.columns) == sources.WELLPERMIT_FIELDS
    assert len(df) == 13
    assert set(df["division"].dropna()) == {1, 2, 6}
    assert df["division"].isna().sum() == 1          # 0001898 has no division
    assert df["receipt"].str.startswith("0").all()
    assert not df["receipt"].str.endswith(" ").any()  # padding stripped
    assert str(df["division"].dtype) == "Int64"
    assert df["dateWellPlugged"].dropna().map(type).eq(type(pd.Timestamp(0).date())).all()
    assert {"Well (Application/Permit)", "Well (Construction Report)"} <= set(df["locationType"])


def test_rest_parser_drops_unexpected_personal_columns(tmp_path):
    page = {"PageNumber": 1, "PageCount": 1, "ResultCount": 1,
            "ResultList": [{"receipt": "1", "contactName": "X", "latitude": 39.5}]}
    path = tmp_path / "p.json"
    path.write_text(json.dumps(page))
    df = dwr_rest.parse(path, ["receipt", "latitude"])
    assert list(df.columns) == ["receipt", "latitude"]


def test_socrata_final_permits_parse(fixtures_dir):
    df = socrata.parse(fixtures_dir / "gwc_final_permits_sample.json", sources.FINAL_PERMIT_SELECT)
    assert list(df.columns) == sources.FINAL_PERMIT_SELECT
    assert len(df) == 4
    assert df["more_information"].str.startswith("https://dnrweblink.state.co.us/").all()
    assert df.loc[0, "permit_no"] == 18 and df.loc[0, "appropriation"] == 400
    assert str(df.loc[0, "priority_date"]) == "1957-06-30"
