"""Divisions 4-7 from DWR REST ``structures/parcelusets`` (#161), offline.

The fixtures under ``tests/fixtures/rest/`` are trimmed real pages (2026-12-09): the
DWR envelope (PageNumber, PageCount, ResultCount, ResultDateTime) and a few rows of
the requested columns.
"""
import json
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest
from co_pipeline_core import personal_info

from irrigated_lands import config, parcel_uses, schema

FIXTURES = parcel_uses.config.PROJECT_DIR / "tests" / "fixtures" / "rest"


class _Resp:
    def __init__(self, status: int, body: bytes = b""):
        self.status_code, self.content, self.text = status, body, body.decode()

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    """Answers by water district: a fixture page, a 404 or a 403."""

    def __init__(self, answers: dict[str, _Resp], default: _Resp):
        self.answers, self.default, self.urls = answers, default, []
        self.headers: dict = {}

    def get(self, url, **_):
        self.urls.append(url)
        wd = parse_qs(urlparse(url).query)["wdid"][0].rstrip("*")
        return self.answers.get(wd, self.default)


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_SECONDS", 0)


def test_requests_cover_divisions_4_to_7_and_district_47():
    reqs = parcel_uses.requests_for()
    publish = [r for r in reqs if r.purpose == "publish"]
    assert {r.division for r in publish} == {4, 5, 6, 7}
    assert len(publish) == 41
    assert any(r.water_district == 47 and r.division == 6 for r in publish)
    assert [(r.water_district, r.purpose) for r in reqs if r.purpose == "crosscheck"] == [
        (3, "crosscheck")]


def test_page_url_uses_the_district_wildcard_and_person_free_fields():
    req = parcel_uses.Request(47, 6, "publish")
    q = parse_qs(urlparse(parcel_uses.page_url(req, 2)).query)
    assert q["wdid"] == ["47*"] and q["pageIndex"] == ["2"]
    cols = q["fields"][0].split(",")
    assert cols == parcel_uses.fields()
    assert "structureName" not in cols
    assert "parcelId" in cols              # DWR's parcel ID, published (#193)


def test_name_fields_cannot_be_configured():
    cfg = config.load_sources_config()
    for bad in ("structureName", "parcelName"):
        cfg["rest"]["fields"] = [*cfg["rest"]["fields"], bad]
        with pytest.raises(personal_info.PersonalInfoError):
            parcel_uses.fields(cfg)
        cfg["rest"]["fields"].remove(bad)


def test_minimize_drops_unrequested_columns():
    doc = {"ResultList": [{"wdid": "4700500", "structureName": "X", "calYear": 2020}]}
    assert parcel_uses.minimize(doc, ["wdid", "calYear"])["ResultList"] == [
        {"wdid": "4700500", "calYear": 2020}]


def test_fetch_records_404_as_empty_and_stops_on_403(sandbox):
    page = (FIXTURES / "publish" / "wd47_p1.json").read_bytes()
    sess = _FakeSession({"47": _Resp(200, page), "50": _Resp(403, b"Exceeded Daily Data Limit")},
                        default=_Resp(404))
    manifest = parcel_uses.fetch_all(sess=sess, log=lambda *_: None)
    assert manifest["publish/wd47_p1"]["rows"] == 5 and manifest["publish/wd47_p1"]["sha256"]
    assert manifest["publish/wd28_p1"]["file"] == ""          # 404: zero records
    assert "publish/wd50_p1" not in manifest and "publish/wd51_p1" not in manifest
    errors = json.loads((config.AUDIT / "fetch_errors_rest.json").read_text())
    assert [e["name"] for e in errors] == ["wd50"]
    with pytest.raises(parcel_uses.MissingDistricts, match="wd50"):
        parcel_uses.load("publish")


def test_demo_seed_loads_fixture_rows_with_district_and_division(sandbox):
    parcel_uses.seed_demo(FIXTURES)
    raw = parcel_uses.load("publish")
    assert sorted(raw["water_district"].unique()) == [47, 72]
    assert set(zip(raw["water_district"], raw["division"], strict=True)) == {(47, 6), (72, 5)}
    assert len(parcel_uses.load("crosscheck")) == 4


def test_tables_build_validate_and_add_up(sandbox):
    parcel_uses.seed_demo(FIXTURES)
    uses = parcel_uses.build_parcel_uses(parcel_uses.load(), "r1")
    acres = parcel_uses.build_acres(uses, "r1")
    for name, df in (("parcel_uses", uses), ("parcel_use_acres", acres)):
        assert list(df.columns) == schema.COLUMNS[name]
        schema.validate(name, df)
    assert uses["wdid"].str.fullmatch(r"\d{7}").all()
    assert (uses["acres_prorated"] <= uses["acres_total"] + 1e-9).all()
    assert acres["rows"].sum() == len(uses)
    assert abs(acres["acres_prorated"].sum() - uses["acres_prorated"].sum()) < 0.05
    assert set(acres["division_name"]) == {"Yampa/White", "Colorado"}
    # DWR's undated parcel set (calYear 0) is kept as published, not dropped
    assert (uses["cal_year"] == 0).sum() == 2


def test_rows_without_acres_are_left_out_and_named(sandbox):
    """DWR served one live row with no acresProrated/acresTotal (District 61, 2025, modified
    2026-12-15). It is left out of parcel_uses, which still validates, and without_acres
    names it; a null in any other required column still fails (#247)."""
    parcel_uses.seed_demo(FIXTURES)
    raw = parcel_uses.load()
    raw.loc[0, ["acresProrated", "acresTotal"]] = None
    assert list(parcel_uses.without_acres(raw).index) == [0]
    uses = parcel_uses.build_parcel_uses(raw, "r1")
    assert len(uses) == len(raw) - 1
    schema.validate("parcel_uses", uses)
    raw.loc[1, "wdid"] = None
    with pytest.raises(ValueError, match="null value"):
        schema.validate("parcel_uses", parcel_uses.build_parcel_uses(raw, "r1"))


def test_demo_parcel_uses_carry_dwr_parcel_ids(sandbox):
    """The Divisions 4-7 pages are trimmed live pages with parcelId (refreshed 2026-12-10,
    same rows as before): every demo parcel_uses row has a whole-number parcel_id (#193)."""
    parcel_uses.seed_demo(FIXTURES)
    uses = parcel_uses.build_parcel_uses(parcel_uses.load(), "r1")
    assert uses["parcel_id"].notna().all()
    assert sorted(uses["parcel_id"].astype(int)) == [
        57200046, 57205116, 57208570, 57208573, 57209800,
        64700094, 64700144, 64700147, 64700205, 64700402]


def _parcels(rows):
    return pd.DataFrame(rows, columns=["cal_year", "parcel_id", "acres", "sw_wdids"])


def _rest(rows):
    df = pd.DataFrame(rows, columns=["wdid", "calYear", "parcelId", "acresProrated",
                                     "acresTotal"])
    return df.assign(water_district=3)


def test_crosscheck_matches_parcel_by_parcel():
    parcels = _parcels([(2020, 101, 10.0, "0300500"), (2020, 102, 6.0, "0300500;0300600"),
                        (2020, 103, 4.0, "")])                     # groundwater only
    rest = _rest([("0300500", 2020, 101, 10.0, 10.0), ("0300500", 2020, 102, 3.0, 6.0),
                  ("0300600", 2020, 102, 3.0, 6.0)])
    x = parcel_uses.crosscheck(parcels, rest)
    assert (x["compared"], x["agree"]) == (3, 3)
    assert x["only_in_gis"] == x["only_in_rest"] == x["rest_without_parcel_id"] == 0


def test_crosscheck_flags_disagreement_and_unmatched_parcels():
    parcels = _parcels([(2020, 101, 10.0, "0300500"), (2020, 104, 5.0, "0300700"),
                        (2020, 105, 9.0, "0800100"),              # another district: ignored
                        (2015, 107, 2.0, "0300500")])             # a year REST lacks: listed
    rest = _rest([("0300500", 2020, 101, 12.0, 12.0),             # acres disagree
                  ("0300500", 2020, 106, 1.0, 1.0),               # parcel not in the geodatabase
                  ("0300500", 2025, 108, 1.0, 1.0)])              # a year the geodatabase lacks
    x = parcel_uses.crosscheck(parcels, rest)
    assert (x["compared"], x["agree"]) == (1, 0)
    assert x["only_in_gis"] == 1 and x["only_in_rest"] == 1
    assert (x["years"], x["years_only_in_gis"], x["years_only_in_rest"]) == ([2020], [2015],
                                                                            [2025])
    assert x["worst"][0] == {"wdid": "0300500", "cal_year": 2020, "parcel_id": 101,
                             "gis_acres": 10.0, "rest_acres": 12.0}


def test_crosscheck_fixture_carries_dwr_parcel_ids(sandbox):
    """The cross-check page is a trimmed live page with parcelId (2026-12-09): the same
    numbers as the Division 1 geodatabase PARCEL_ID, whole numbers."""
    parcel_uses.seed_demo(FIXTURES)
    raw = parcel_uses.load("crosscheck")
    assert raw["parcelId"].tolist() == [10300252, 10300584, 10300765, 10300154]


def test_audit_reports_the_rest_pull(demo_frames):
    report = json.loads((config.AUDIT / "audit.json").read_text())
    assert {d["division"] for d in report["rest_divisions"]} == {5, 6}
    assert report["rest_cal_year_0"]["rows"] == 2
    assert report["rest_fetch_errors"] == []
    # the fixture geodatabases hold no District 3 parcels: nothing to compare offline
    assert report["rest_crosscheck"]["compared"] == 0
    text = (config.AUDIT / "summary-latest.md").read_text()
    assert "## Divisions 4-7" in text
    assert "### REST against the Divisions 4-7 geodatabases" in text


def test_audit_crosschecks_each_division_against_its_geodatabase(demo_frames):
    """#161: the trimmed real REST pages of Districts 47 and 72 against the trimmed real
    District 47 and Division 5 geodatabases (both from the live files of 2026-12-16)."""
    xs = json.loads((config.AUDIT / "audit.json").read_text())["rest_crosscheck_divisions"]
    d6, d5 = xs["6"], xs["5"]
    # District 47: all five REST rows match a parcel with equal acres; the geodatabase
    # also has parcel 64700094's second ditch (4700616), which the page leaves out
    assert (d6["years"], d6["compared"], d6["agree"]) == ([1952, 2020], 5, 5)
    assert (d6["only_in_gis"], d6["only_in_rest"]) == (1, 0)
    # District 72: three 2020 rows agree; REST calYear 0 is the 2023 layer's CAL_YEAR 0
    assert (d5["years"], d5["compared"], d5["agree"]) == ([2020], 3, 3)
    assert (d5["rest_cal_year_0"], d5["rest_cal_year_0_matched"]) == (2, 2)
    assert d5["rest_cal_year_0_layer_years"] == [2023]
