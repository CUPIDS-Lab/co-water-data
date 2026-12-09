"""The committed WDID -> structureType seed (#157): contract, provenance, builder."""
import json

import pandas as pd
from co_pipeline_core import personal_info
from co_pipeline_core.provenance import sha256_file

from admin_calls import structure_types
from admin_calls.parsers import dwr_calls


def test_seed_is_two_person_free_columns():
    seed = pd.read_csv(structure_types.STRUCTURE_TYPES_CSV, dtype=str, keep_default_na=False)
    assert list(seed.columns) == structure_types.SEED_COLUMNS
    personal_info.check_fields(seed.columns)
    personal_info.check_fields(structure_types.STRUCTURES_FIELDS)
    assert seed["wdid"].str.fullmatch(r"\d{7}").all() and seed["wdid"].is_unique
    assert seed["wdid"].tolist() == sorted(seed["wdid"])


def test_seed_matches_its_manifest():
    """The seed changes only by regeneration: a hand edit breaks the checksum."""
    man = pd.read_csv(structure_types.SEED_MANIFEST_CSV, dtype=str).set_index("table")
    row = man.loc["structure_types"]
    assert row["csv_sha256"] == sha256_file(structure_types.STRUCTURE_TYPES_CSV)
    assert int(row["rows"]) == len(structure_types.load())
    assert "fields=wdid,structureType" in row["source_url"]


def test_seed_covers_the_fixture_calls(historical_payload, active_payload):
    for payload in (historical_payload, active_payload):
        calls = dwr_calls.frame_from_records(payload["ResultList"])
        assert structure_types.unseeded_wdids(calls) == []
    assert structure_types.load()["2205049"] == "WELL"
    assert structure_types.load()["1005707"] == "DITCH"


def test_call_wdids_and_unseeded():
    calls = pd.DataFrame({"location_wdid": ["0100503", "0100503"],
                          "priority_wdid": ["1005707", None],
                          "bounding_wdid": [None, "6499998"]})
    assert structure_types.call_wdids(calls) == ["0100503", "1005707", "6499998"]
    assert structure_types.unseeded_wdids(calls, types={"0100503": "DITCH"}) == [
        "1005707", "6499998"]


def test_batch_urls_name_the_fields_and_carry_no_key():
    ids = [f"{i:07d}" for i in range(1, 121)]
    urls = structure_types.batch_urls(ids, base_url="https://dwr.state.co.us/Rest/GET/api/v2")
    assert len(urls) == 3
    assert all("/structures/?format=json&fields=wdid,structureType&wdid=" in u for u in urls)
    assert urls[0].endswith(",0000050") and urls[2].split("wdid=")[1].count(",") == 19
    assert not any("key" in u.lower() or "token" in u.lower() for u in urls)


def test_build_from_records_keeps_type_as_published():
    seed = structure_types.build_from_records([
        {"wdid": "2205049", "structureType": "WELL"},
        {"wdid": "0100503", "structureType": "DITCH"},
        {"wdid": "0100503", "structureType": "DITCH"},
        {"wdid": "0100999", "structureType": ""},
        {"wdid": "BADWDID", "structureType": "DITCH"}])
    assert seed["wdid"].tolist() == ["0100503", "0100999", "2205049"]
    assert pd.isna(seed.loc[1, "structureType"])


def test_fetch_skips_a_batch_with_no_records(monkeypatch, fake_session, fake_response):
    from admin_calls import config
    monkeypatch.setattr(config, "load_sources_config",
                        lambda: {"base_url": "https://dwr.state.co.us/Rest/GET/api/v2"})
    body = json.dumps({"ResultList": [{"wdid": "0100503", "structureType": "DITCH"}]})
    sess = fake_session([fake_response(200, body.encode()), fake_response(404)])
    ids = [f"{i:07d}" for i in range(1, 61)]
    assert structure_types.fetch_structure_types(sess, ids) == [
        {"wdid": "0100503", "structureType": "DITCH"}]
    assert len(sess.urls) == 2
