"""Parsers on trimmed real responses (2026-12-09)."""
import json

import pytest

from dam_safety import parsers, sources

ARTS = {a.name: a for a in sources.discover()}


def test_rest_tables_parse_to_the_requested_fields(fixtures_dir):
    for name in ("jurisdictional", "non_jurisdictional", "livestock_erosion"):
        fields = ARTS[name].metadata["fields"]
        df = parsers.parse_rest(fixtures_dir / "rest" / f"{name}.json", fields)
        assert list(df.columns) == fields and len(df) > 0


def test_rest_rejects_partial_pages_and_unrequested_fields(tmp_path, fixtures_dir):
    doc = json.loads((fixtures_dir / "rest" / "jurisdictional.json").read_text())
    fields = ARTS["jurisdictional"].metadata["fields"]
    partial = dict(doc, PageCount=2)
    (tmp_path / "p.json").write_text(json.dumps(partial))
    with pytest.raises(ValueError, match="incomplete page"):
        parsers.parse_rest(tmp_path / "p.json", fields)
    leaked = dict(doc)
    leaked["ResultList"] = [dict(doc["ResultList"][0], primaryName="SOMEONE")]
    leaked["ResultCount"] = 1
    (tmp_path / "l.json").write_text(json.dumps(leaked))
    with pytest.raises(ValueError, match="unrequested"):
        parsers.parse_rest(tmp_path / "l.json", fields)


def test_socrata_flattens_urls_and_fills_omitted_nulls(fixtures_dir):
    select = ARTS["design_review"].metadata["select"]
    df = parsers.parse_socrata(fixtures_dir / "socrata" / "m6vb-k9fw.json", select)
    assert list(df.columns) == select
    assert df["more_information"].str.startswith("https://dwr.state.co.us/").all()
    assert df["rejected"].isna().all()       # no row in the fixture was rejected
