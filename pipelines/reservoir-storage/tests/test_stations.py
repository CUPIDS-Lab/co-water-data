"""Tests for reservoir enumeration (station-list URLs + DWR station parsing) and the
published reservoir table with DWR reference names (#122)."""
import pandas as pd
from co_pipeline_core import reference

from reservoir import config, stations


def test_station_list_urls_build():
    # DWR + RISE are the enumerable storage sources
    assert stations.station_list_url("dwr_cdss").startswith("http")
    assert "telemetrystation" in stations.station_list_url("dwr_cdss")
    assert stations.station_list_url("reclamation_rise").startswith("http")
    assert "/location?search=" in stations.station_list_url("reclamation_rise")
    # Northern has no storage service -> empty enumeration URL (boundaries-only hub)
    assert stations.station_list_url("northern_water") == ""


def test_parse_dwr_stations(fixtures_dir):
    df = stations.parse_dwr_stations(fixtures_dir / "dwr_cdss_stations_sample.json")
    # 3 stations in the fixture, but the DISCHRG one is filtered out (STORAGE only)
    assert len(df) == 2
    assert list(df.columns) == stations.SEED_COLUMNS
    assert set(df["reservoir_id"]) == {"GRERESCO", "DILRESCO"}
    assert df["source"].unique().tolist() == ["dwr_cdss"]
    # station metadata is captured (coords / county / period of record)
    green = df.set_index("reservoir_id").loc["GRERESCO"]
    assert green["latitude"] == 39.8826 and green["longitude"] == -106.3314
    assert green["county"] == "Summit"                      # title-cased
    assert green["start_date"] == "1943-10-01" and green["end_date"] == "2026-06-23"
    assert green["elevation_ft"] is None                    # not in telemetrystation
    # DWR codes go to division / water_district; basin is for named basins only (#122)
    assert green["water_district"] == 36 and pd.isna(green["division"])  # fixture has none
    assert green["basin"] is None


def test_parse_rise_location_items(fixtures_dir):
    import json
    payload = json.loads((fixtures_dir / "rise_location_items_sample.json").read_text())
    ids = stations.parse_rise_location_items(payload)
    # Precipitation + catalog-record ignored; storage/elevation/release mapped
    assert ids == {"storage_af": 76, "elevation_ft": 78, "release_cfs": 4310}


def test_rise_enumeration_urls_build():
    assert "/location?search=" in stations.rise_location_search_url("Blue Mesa")
    assert stations.rise_location_items_url(1533).endswith(
        "/location/1533?include=catalogRecords.catalogItems")


def test_merge_into_seed_dedupes(fixtures_dir, tmp_path):
    seed = tmp_path / "reservoirs.csv"
    first = stations.parse_dwr_stations(fixtures_dir / "dwr_cdss_stations_sample.json")
    stations.merge_into_seed(first, seed_path=seed)
    # merging the same rows again must not duplicate
    merged = stations.merge_into_seed(first, seed_path=seed)
    assert len(merged) == 2


# ── reference names (#122): joined through co_pipeline_core.reference ─────────────

def test_reference_names_and_wdid_fallback():
    df = pd.DataFrame({
        "source": ["dwr_cdss", "dwr_cdss", "dwr_cdss", "reclamation_rise"],
        "reservoir_id": ["DILRESCO", "0203358B", "OLDRESCO", "blue-mesa"],
        "basin": [None, None, None, "Gunnison"],
        "division": ["5", None, "0", None], "water_district": ["36", None, "0", None]})
    out = stations.with_reference_names(df).set_index("reservoir_id")
    wd = reference.load("waterdistrict").set_index("waterDistrict")
    assert out.loc["DILRESCO", "division_name"] == "Colorado"
    assert out.loc["DILRESCO", "water_district_name"] == wd.loc[36, "waterDistrictName"]
    # no codes on the row, but the id is a WDID: district 02, division from the reference
    assert out.loc["0203358B", "water_district"] == reference.water_district_of_wdid("0203358B") == 2
    assert out.loc["0203358B", "division"] == 1 and out.loc["0203358B", "division_name"]
    assert out.loc["OLDRESCO", ["division_name", "water_district_name"]].isna().all()   # 0
    rise = out.loc["blue-mesa"]
    assert pd.isna(rise["water_district"]) and pd.isna(rise["division_name"])
    assert rise["basin"] == "Gunnison"


def test_published_reservoir_table_splits_basin_from_district(tmp_path):
    out = stations.write_reservoir_dimension(tmp_path / "reservoirs.csv")
    seed = pd.read_csv(config.LOOKUPS / "reservoirs.csv", dtype=str)
    assert len(out) == len(seed) and list(out.columns) == stations.DIMENSION_COLUMNS
    assert list(seed.columns) == stations.SEED_COLUMNS
    # basin is never a bare district number any more
    assert not seed["basin"].fillna("").str.fullmatch(r"\d+").any()
    dwr, rise = out[out["source"] == "dwr_cdss"], out[out["source"] == "reclamation_rise"]
    assert dwr[["division_name", "water_district_name"]].notna().all().all()
    assert rise[["division", "water_district", "division_name"]].isna().all().all()
    # each district lies in its division; a WDID id agrees with its district
    wd = reference.load("waterdistrict")
    pairs = set(zip(wd["division"].astype(int), wd["waterDistrict"].astype(int), strict=True))
    assert set(map(tuple, dwr[["division", "water_district"]].astype(int).to_numpy())) <= pairs
    for rid, district in zip(dwr["reservoir_id"], dwr["water_district"], strict=True):
        from_id = reference.water_district_of_wdid(rid)
        assert from_id is None or from_id == district, rid
