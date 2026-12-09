"""The USGS cross-walk (#155): requests never ask for a location, ids are normalized,
the build is one row per USGS site id, and the key goes to USGS only."""
import json
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from groundwater import fetch, usgs


def _q(url):
    return parse_qs(urlparse(url).query)


def test_requests_never_ask_for_a_location():
    for url in (usgs.locations_url(["370938107185401"]), usgs.level_series_url(["370938107185401"])):
        q = _q(url)
        assert urlparse(url).hostname == usgs.HOST and q["skipGeometry"] == ["true"]
        assert not set(q["properties"][0].split(",")) & usgs.LOCATING_PROPERTIES
        assert not {"apiKey", "api_key", "X-Api-Key"} & set(q)
    assert _q(usgs.level_series_url(["1"]))["parameter_code"] == ["72019"]
    assert not set(usgs.CROSSWALK_COLUMNS) & usgs.LOCATING_PROPERTIES


@pytest.mark.parametrize("raw, expected", [
    ("370938107185401", "370938107185401"), (" 370938107185401 ", "370938107185401"),
    ("09095500", "09095500"), ("RGDSSP01", None), ("", None), (None, None),
    (float("nan"), None), ("370938107185401.0", "370938107185401")])
def test_site_id_normalization(raw, expected):
    """DWR's usgsSiteId holds 15 RGDSS ids (``RGDSSP01``...) that are not USGS sites."""
    assert usgs.normalize_site_id(raw) == expected


def test_discover_batches_each_id_once():
    ids = [f"{i:015d}" for i in range(450)]
    plan = usgs.discover(ids, size=200)
    assert [n for n, _ in plan][:2] == ["locations_b001.json", "levels_b001.json"] and len(plan) == 6
    sent = [i.removeprefix("USGS-") for n, u in plan if n.startswith("locations")
            for i in _q(u)["id"][0].split(",")]
    assert sorted(sent) == ids


def test_build_from_real_responses(fixtures_dir):
    wells = pd.DataFrame(json.loads((fixtures_dir / "wells_div7_sample.json").read_text())["ResultList"])
    wells = pd.concat([wells, wells.iloc[[0]].assign(wellId=99),            # two wells, one site
                       wells.iloc[[0]].assign(wellId=98, usgsSiteId="371145105523001"),
                       wells.iloc[[0]].assign(wellId=97, usgsSiteId="RGDSSP01")])
    locs = usgs.parse_locations(json.loads((fixtures_dir / "usgs_locations_sample.json").read_text()))
    ser = usgs.parse_level_series(json.loads((fixtures_dir / "usgs_levels_sample.json").read_text()))
    xw = usgs.build_crosswalk(usgs.site_ids(wells), locs, ser)
    assert list(xw.columns) == usgs.CROSSWALK_COLUMNS and xw["usgsSiteId"].is_unique
    assert len(xw) == 12 and "RGDSSP01" not in set(xw["usgsSiteId"])
    first = wells.iloc[0]["usgsSiteId"]
    row = xw.set_index("usgsSiteId").loc[first]
    assert row["dwr_wells"] == 2 and row["usgs_found"] and row["usgs_site_type_code"] == "GW"
    # well 1 (370938107185401): USGS's own 72019 record is 1983-05-26 .. 1983-11-11
    w1 = xw.set_index("usgsSiteId").loc["370938107185401"]
    assert (w1["usgs_levels_begin"], w1["usgs_levels_end"]) == ("1983-05-26", "1983-11-11")
    assert w1["usgs_aquifer_code"] == "211FRLD" and w1["usgs_well_depth_ft"] == 47.0
    missing = xw.set_index("usgsSiteId").loc["371145105523001"]  # USGS does not list it
    assert not missing["usgs_found"] and pd.isna(missing["usgs_levels_end"])
    spans = usgs.compare_spans(wells.assign(porStart=pd.NA, porEnd="2026-09-08"), xw)
    assert spans["wells_usgs_found"] == len(wells) - 3   # no id, RGDSS, unlisted and spans["usgs_ends_later"] == 0


def test_usgs_key_goes_to_usgs_only(monkeypatch, sandbox):
    from groundwater import config

    monkeypatch.setattr(config, "USGS_API_KEY", "k")
    assert fetch.usgs_session().headers["X-Api-Key"] == "k"
    assert "X-Api-Key" not in fetch.session().headers
    monkeypatch.setattr(usgs, "discover", lambda ids: [("locations_b001.json",
                                                         "https://example.org/x")])
    calls = []

    class Sess:
        def get(self, url, timeout):
            calls.append(url)

    assert fetch.fetch_usgs("2026-12-09", ["1"], sess=Sess(), log=lambda *_: None) == []
    assert calls == []                                    # refused before any request
    errors = json.loads((sandbox / "audit" / "fetch_errors.json").read_text())
    assert errors[0]["source"] == usgs.SOURCE and "not a USGS URL" in errors[0]["error"]


def test_audit_counts_ids_that_encode_a_location():
    ids = pd.Series(["370938107185401", "09095500", "RGDSSP01", None])
    assert usgs.encodes_location(ids) == 1
