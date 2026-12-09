"""The #76 scope rule: enumeration, classification by structured fields (never by
name), scope reasons, basins and refresh tiers. Offline: the catalogs are trimmed
real records in fixtures/seed_catalogs_sample.json."""
import datetime as dt
import json

import pandas as pd
import pytest

from streamflow import config, fetch, scope

AS_OF = dt.date(2026, 12, 9)


@pytest.fixture
def catalogs(fixtures_dir):
    return json.loads((fixtures_dir / "seed_catalogs_sample.json").read_text())


@pytest.fixture
def seed(catalogs):
    review = pd.DataFrame([
        {"source": "usgs_nwis", "site_id": "09013000", "station_class": "conveyance",
         "note": "Adams Tunnel", "reviewed_on": "2026-12-09"},
        {"source": "dwr_cdss", "site_id": "HFCWASCO", "station_class": "conveyance",
         "note": "canal wasteway", "reviewed_on": "2026-12-09"},
    ])
    out = scope.build_seed(catalogs["usgs_locations"], catalogs["usgs_series"],
                           catalogs["dwr_stations"], catalogs["dwr_telemetry"], review, as_of=AS_OF)
    return out.set_index(["source", "site_id"])


def test_classification_uses_site_type_not_name(seed):
    """Palisade's name says "DIV"; its USGS type (ST) puts it in scope. The Fort Lyon
    Canal (ST-CA) is deferred and a spring (SP) is out, whatever their names say."""
    pal = seed.loc[("usgs_nwis", "09106150")]
    assert (pal.station_class, pal.class_basis, pal.scope) == ("river", "usgs:ST", "in")
    assert seed.loc[("usgs_nwis", "07122060")].scope == "deferred:conveyance"
    assert seed.loc[("usgs_nwis", "09362600")].scope == "out:non-stream"
    # DWR: its own telemetry type first, then the cross-linked USGS gage's type
    assert seed.loc[("dwr_cdss", "GRDVALCO")].class_basis == "dwr-telemetry:Diversion Structure"
    assert seed.loc[("dwr_cdss", "GRDVALCO")].scope == "deferred:conveyance"
    col = seed.loc[("dwr_cdss", "COLPALCO")]
    assert (col.class_basis, col.scope, col.usgs_site_no) == ("usgs-mirror:ST", "in", "09106150")
    assert seed.loc[("dwr_cdss", "BTABCMCO")].scope == "in"           # Big Thompson successor
    # nothing structured to go on: unclassified, and in scope by default
    assert seed.loc[("dwr_cdss", "ADANETCO")].station_class == "unclassified"
    assert seed.loc[("dwr_cdss", "ADANETCO")].scope == "in"


def test_review_overrides_the_automatic_class(seed):
    tun = seed.loc[("usgs_nwis", "09013000")]          # USGS types it SB-TSM (mine tunnel)
    assert (tun.station_class, tun.class_basis, tun.scope) == ("conveyance", "review",
                                                               "deferred:conveyance")
    was = seed.loc[("dwr_cdss", "HFCWASCO")]           # DWR telemetry says Stream Gage
    assert (was.class_basis, was.scope) == ("review", "deferred:conveyance")


def test_enumeration_bounds(seed):
    ids = {i for _, i in seed.index}
    assert "06623800" not in ids                       # Wyoming gage from the bounding box
    assert len(seed) == 7 + 9                          # 7 CO USGS gages; DWR minus no-abbrev
    assert seed.loc[("dwr_cdss", "LOSORTCO")].scope == "out:outside-colorado"   # state NM
    # labeled CO by CDSS, but its coordinates are in Wyoming
    assert seed.loc[("dwr_cdss", "LSRNDXWY")].scope == "out:outside-colorado"


def test_status_basin_and_mirror_metadata(seed):
    assert seed.loc[("usgs_nwis", "09106150")].status == "active"
    assert seed.loc[("usgs_nwis", "09013000")].status == "discontinued"     # ended 1998
    assert seed.loc[("usgs_nwis", "09106150")].basin == "Colorado"
    assert seed.loc[("usgs_nwis", "09304500")].basin == "White"            # HUC 14050005
    assert seed.loc[("usgs_nwis", "09251000")].basin == "Yampa-Green"      # HUC 14050002
    col = seed.loc[("dwr_cdss", "COLPALCO")]
    assert col.basin == "Colorado" and col.elevation_ft == 4669.4         # borrowed from USGS
    assert col.operator == "USGS" and "re-serves USGS 09106150" in col.notes


def test_dwr_rows_carry_division_and_district(seed):
    """#122: DWR's own codes on DWR rows (fields= requests them); none on USGS rows."""
    col = seed.loc[("dwr_cdss", "COLPALCO")]
    assert (col.division, col.water_district) == (5, 72)
    assert (seed.loc[("dwr_cdss", "HFCWASCO")].water_district) == 4
    usgs = seed.xs("usgs_nwis")
    assert usgs["division"].isna().all() and usgs["water_district"].isna().all()
    assert {"division", "waterDistrict"} <= set(scope.DWR_STATION_FIELDS)


def test_dwr_rows_carry_station_num(seed):
    """#181: DWR's numeric stationNum on DWR rows, a whole number; none on USGS rows."""
    assert seed.loc[("dwr_cdss", "COLPALCO")].dwr_station_num == 560
    assert seed.loc[("dwr_cdss", "COLCAMCO")].dwr_station_num == 549
    dwr = seed.xs("dwr_cdss")["dwr_station_num"]
    assert str(dwr.dtype) == "Int64" and dwr.notna().all() and dwr.is_unique
    assert seed.xs("usgs_nwis")["dwr_station_num"].isna().all()
    assert "stationNum" in scope.DWR_STATION_FIELDS
    assert {"abbrev", "stationType", "structureType"} == set(scope.DWR_TELEMETRY_FIELDS)


def test_dwr_structure_type_overrides_stream_gage_and_withholds_well_names(catalogs):
    """A telemetry "Stream Gage" on a well is groundwater, out of scope, and its name
    is withheld (#93); on a seep it is a spring. Shapes copy real telemetry records."""
    tel = catalogs["dwr_telemetry"] + [
        {"abbrev": "BTABCMCO", "stationType": "Stream Gage", "structureType": "Well"},
        {"abbrev": "ADANETCO", "stationType": "Stream Gage", "structureType": "Seep"}]
    seed = scope.build_seed(catalogs["usgs_locations"], catalogs["usgs_series"],
                            catalogs["dwr_stations"], tel, None,
                            as_of=AS_OF).set_index(["source", "site_id"])
    well = seed.loc[("dwr_cdss", "BTABCMCO")]
    assert (well.station_class, well.scope) == ("groundwater", "out:non-stream")
    assert well.class_basis == "dwr-telemetry:Stream Gage/Well"
    assert well.site_name == "" and "name withheld" in well.notes
    assert (well.latitude, well.longitude) == (40.41, -105.25)          # rounded to 0.01 deg
    assert well.coord_precision_deg == 0.01
    assert pd.isna(seed.loc[("dwr_cdss", "COLPALCO")].coord_precision_deg)  # gage: as published
    seep = seed.loc[("dwr_cdss", "ADANETCO")]
    assert (seep.station_class, seep.scope) == ("spring", "out:non-stream")
    assert seep.site_name                                   # not a well: name kept


def test_basin_and_status_helpers():
    assert scope.basin_for_huc("140300010101") == "Colorado"              # mainstem at Utah line
    assert scope.basin_for_huc("140300020101") == "Dolores-San Miguel"
    assert scope.basin_for_huc("101800010102") == "North Platte"
    assert scope.basin_for_huc("") == ""
    assert scope.status_for("2026-04-30", AS_OF) == "active"              # seasonal gage
    assert scope.status_for("2024-12-31", AS_OF) == "discontinued"
    assert scope.status_for(None, AS_OF) == "discontinued"


def test_committed_seed_follows_the_rule():
    seed = pd.read_csv(config.SITES_CSV, dtype=str, keep_default_na=False)
    assert list(seed.columns) == scope.SEED_COLUMNS
    assert not seed.duplicated(["source", "site_id"]).any()
    assert set(seed["status"]) <= {"active", "discontinued"}
    allowed = {"in", "deferred:conveyance", "deferred:storage", "out:non-stream",
               "out:outside-colorado"}
    assert set(seed["scope"]) <= allowed
    inscope = seed[seed["scope"] == "in"]
    assert set(inscope["station_class"]) <= {"river", "unclassified"}
    # every gage of the 2026-06 curated seed is still in, and Palisade (#73) joined it
    for no in ("09095500", "09106150", "06714000", "08220000", "09260000"):
        assert ((inscope["source"] == "usgs_nwis") & (inscope["site_id"] == no)).any(), no
    assert "COLPALCO" in set(inscope["site_id"])
    assert "North Platte" in set(inscope["basin"])
    # wells: name withheld, coordinates generalized (#93, co_pipeline_core.personal_info)
    from co_pipeline_core import personal_info
    wells = seed[seed["notes"].str.contains(r"name withheld \(well")]
    assert len(wells) and (wells["site_name"] == "").all()
    assert (wells["coord_precision_deg"] == "0.01").all()
    assert personal_info.over_precise_rows(wells).empty
    # reviewed classes were applied
    review = pd.read_csv(config.LOOKUPS / "station_class_review.csv", dtype=str)
    merged = review.merge(seed, on=["source", "site_id"], suffixes=("_review", ""))
    assert len(merged) == len(review)
    assert (merged["station_class"] == merged["station_class_review"]).all()


def test_tiers_select_in_scope_gages():
    src = config.get_sources()["usgs_nwis"]
    active = {a.metadata["site_id"] for a in src.discover()}             # default tier
    old = {a.metadata["site_id"] for a in src.discover(tier="discontinued")}
    assert "09106150" in active and "06714000" in old                    # USGS ended 2007
    assert not active & old
    assert "07122060" not in active | old                                # deferred canal
    # an explicit --sites request is honored whatever the scope
    assert [a.metadata["site_id"] for a in src.discover(sites={"07122060"})] == ["07122060"]
    with pytest.raises(ValueError, match="tier"):
        list(src.discover(tier="frozen"))
    assert config.outputs_for("active") == (config.CANONICAL_CSV, config.PROVENANCE_CSV)
    assert config.outputs_for("discontinued")[0].name == "streamflow-discontinued.csv"


def test_fetch_stops_a_source_after_consecutive_throttles(tmp_path, monkeypatch):
    """A daily CDSS limit cannot be waited out: after N throttled artifacts in a row
    the rest of that source is skipped and logged once, and the other source runs."""
    from co_pipeline_core import fetch as corefetch
    monkeypatch.setattr(config, "ORIGINAL", tmp_path / "original")
    monkeypatch.setattr(config, "MANIFEST", tmp_path / "original" / "manifest.json")
    monkeypatch.setattr(config, "AUDIT", tmp_path / "audit")
    monkeypatch.setattr(config, "MAX_CONSECUTIVE_THROTTLES", 2)
    calls = []

    def fake_fetch(sess, art, *, force=False, usgs_sess=None):
        calls.append(art.source)
        if art.source == "dwr_cdss":
            raise corefetch.RateLimited("HTTP 403")
        # USGS: falls through to None, i.e. "no data"

    monkeypatch.setattr(fetch, "fetch_artifact", fake_fetch)
    monkeypatch.setattr(fetch, "_session", lambda: None)               # no HTTP cache file
    monkeypatch.setattr(fetch, "_usgs_session", lambda: None)
    fetch.fetch_all(sites={"09095500", "09106150", "09152500", "09304500"}, progress=False)
    assert calls.count("dwr_cdss") == 2 and calls.count("usgs_nwis") == 4
    errors = json.loads((tmp_path / "audit" / "fetch_errors.json").read_text())
    skipped = [e for e in errors if e["error"].startswith("skipped_after_throttle")]
    assert len(skipped) == 1 and len(skipped[0]["skipped"]) == 2
