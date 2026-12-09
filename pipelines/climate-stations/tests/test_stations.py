"""Station enumeration: catalog response → stations.csv shape, active filter, and the
published station dimension with DWR reference names (#122)."""
import pandas as pd
from co_pipeline_core import reference

from climate_stations import stations

SAMPLE = {"ResultList": [
    {"stationNum": 18, "siteId": "USC00051342", "stationName": "CARIBOU RANCH",
     "dataSource": "NOAA", "division": 1, "waterDistrict": 6, "county": "BOULDER ",
     "latitude": 40.0, "longitude": -105.5,
     "startDate": "1964-01-01T00:00:00", "endDate": "1968-12-31T00:00:00"},
    {"stationNum": 1886, "siteId": "CTR01", "stationName": "CENTER CSU",
     "dataSource": "CoAgMet", "division": 3, "waterDistrict": 20, "county": "RIO GRANDE",
     "latitude": 37.7, "longitude": -106.1,
     "startDate": "1993-10-08T00:00:00", "endDate": "2026-02-14T00:00:00"},
]}


def test_parse_maps_canonical_columns():
    df = stations.parse_climate_stations(SAMPLE)
    assert list(df.columns) == stations.STATION_COLUMNS
    assert len(df) == 2
    r = df[df["site_id"] == "18"].iloc[0]
    assert r["network"] == "NOAA"
    assert r["site_id_network"] == "USC00051342"            # GHCN id — the #11 crosswalk key
    assert r["start_date"] == "1964-01-01" and r["end_date"] == "1968-12-31"
    assert r["source"] == "cdss_climate"


def test_select_active_filters_by_end_date():
    df = stations.parse_climate_stations(SAMPLE)
    active = stations.select_active(df, since="2024-01-01")
    assert active["site_id"].tolist() == ["1886"]           # Caribou ended 1968, dropped


# ── reference names (#122): joined through co_pipeline_core.reference ─────────────


def test_reference_names_join_by_division_and_district():
    df = stations.with_reference_names(stations.parse_climate_stations(SAMPLE))
    assert list(df.columns) == stations.DIMENSION_COLUMNS
    r = df.set_index("site_id").loc["1886"]
    div = reference.load("waterdivision").set_index("division")
    wd = reference.load("waterdistrict").set_index("waterDistrict")
    assert r["division_name"] == div.loc[3, "divisionName"] == "Rio Grande"
    assert r["water_district_name"] == wd.loc[20, "waterDistrictName"]


def test_blank_or_zero_codes_stay_unassigned():
    df = pd.DataFrame({"division": ["0", None, "9"], "water_district": ["0", None, "99"]})
    out = stations.with_reference_names(df)
    assert out["division_name"].isna().all() and out["water_district_name"].isna().all()


def test_published_station_dimension_names_every_assigned_station(tmp_path):
    out = stations.write_station_dimension(tmp_path / "stations.csv")
    seed = pd.read_csv(stations.config.STATIONS_CSV, dtype=str)
    assert len(out) == len(seed) and list(out.columns) == stations.DIMENSION_COLUMNS
    assigned = pd.to_numeric(out["water_district"], errors="coerce").fillna(0) > 0
    assert out.loc[assigned, "water_district_name"].notna().all()
    assert out.loc[assigned, "division_name"].notna().all()
    assert out.loc[~assigned, "water_district_name"].isna().all()
    # each station's district belongs to its division in the reference table
    wd = reference.load("waterdistrict")
    pairs = set(zip(wd["division"].astype(int), wd["waterDistrict"].astype(int), strict=True))
    got = out.loc[assigned, ["division", "water_district"]].astype(int)
    assert set(map(tuple, got.to_numpy())) <= pairs
    written = pd.read_csv(tmp_path / "stations.csv", dtype=str)
    assert written["site_id"].tolist() == out["site_id"].tolist()
