"""Station-metadata: the committed seed carries coordinates, and the enumeration
helpers stay on the same schema (offline; reads the committed seed + parses
in-memory responses)."""
import pandas as pd
from co_pipeline_core import reference

from streamflow import config, stations

META_COLS = ["latitude", "longitude", "elevation_ft", "county", "start_date", "end_date"]


def test_committed_seed_has_station_metadata():
    seed = pd.read_csv(config.SITES_CSV, dtype=str)
    # every station-metadata column is present (data dictionary contract)
    for c in stations.SEED_COLUMNS:
        assert c in seed.columns, f"seed missing column {c}"
    # every USGS gage has coordinates; a handful of CDSS records carry none
    usgs = seed[seed["source"] == "usgs_nwis"]
    assert usgs[["latitude", "longitude"]].notna().all().all()
    assert seed["latitude"].notna().mean() > 0.99
    # in-scope coordinates fall inside Colorado's bounding box
    inscope = seed[(seed["scope"] == "in") & seed["latitude"].notna()]
    lat, lon = inscope["latitude"].astype(float), inscope["longitude"].astype(float)
    assert lat.between(36.9, 41.1).all()
    assert lon.between(-109.2, -101.9).all()


def test_parse_usgs_sites_captures_coords_from_expanded_rdb():
    rdb = (
        "agency_cd\tsite_no\tstation_nm\tdec_lat_va\tdec_long_va\talt_va\n"
        "5s\t15s\t50s\t16s\t16s\t8s\n"
        "USGS\t09095500\tCOLORADO RIVER NEAR CAMEO\t39.2391\t-108.2662\t4799\n"
    )
    df = stations.parse_usgs_sites(rdb)
    row = df.iloc[0]
    assert row["site_id"] == "09095500"
    assert row["latitude"] == "39.2391" and row["longitude"] == "-108.2662"
    assert row["elevation_ft"] == "4799"


def test_parse_usgs_ogc_locations_and_period_of_record():
    """The OGC API replacement for the site service (#74): geometry -> lat/long,
    "Mesa County" -> "Mesa", and POR from the daily-mean series metadata."""
    locs = {"features": [{
        "id": "USGS-09095500", "geometry": {"type": "Point", "coordinates": [-108.2661946, 39.2391463]},
        "properties": {"monitoring_location_number": "09095500",
                       "monitoring_location_name": "COLORADO RIVER NEAR  CAMEO, CO.",
                       "altitude": 4817.25, "county_name": "Mesa County", "site_type_code": "ST"}}]}
    row = stations.parse_usgs_locations(locs).iloc[0]
    assert row["site_id"] == "09095500" and row["usgs_site_no"] == "09095500"
    assert row["site_name"] == "COLORADO RIVER NEAR CAMEO, CO."      # whitespace normalized
    assert row["latitude"] == 39.2391463 and row["longitude"] == -108.2661946
    assert row["elevation_ft"] == 4817.25 and row["county"] == "Mesa"
    series = {"features": [
        {"properties": {"monitoring_location_id": "USGS-09095500",
                        "begin": "1933-10-01T06:00:00+00:00", "end": "2026-12-06T07:00:00+00:00"}}]}
    por = stations.parse_usgs_daily_series(series).iloc[0]
    assert (por["start_date"], por["end_date"]) == ("1933-10-01", "2026-12-06")
    url = stations.usgs_locations_url(["09095500", "09106150"])
    assert "api.waterdata.usgs.gov" in url and "id=USGS-09095500%2CUSGS-09106150" in url


def test_parse_dwr_stations_captures_coords_county_por():
    payload = {"ResultList": [{
        "abbrev": "COLCAMCO", "stationName": "COLORADO RIVER NEAR CAMEO, CO.",
        "usgsSiteId": "09095500", "latitude": 39.239151, "longitude": -108.266208,
        "county": "MESA", "startDate": "1933-10-01T00:00:00", "endDate": "2026-06-22T00:00:00",
    }]}
    df = stations.parse_dwr_stations(payload)
    row = df.iloc[0]
    assert row["site_id"] == "COLCAMCO"
    assert row["latitude"] == 39.239151 and row["longitude"] == -108.266208
    assert row["county"] == "Mesa"               # title-cased
    assert row["start_date"] == "1933-10-01" and row["end_date"] == "2026-06-22"


def test_merge_into_seed_fills_missing_columns():
    usgs = stations.parse_usgs_sites(
        "agency_cd\tsite_no\tstation_nm\n5s\t15s\t50s\nUSGS\t09095500\tCAMEO\n")
    merged = stations.merge_into_seed([usgs])
    assert list(merged.columns) == stations.SEED_COLUMNS   # county/POR present though blank


# ── reference names (#122): joined through co_pipeline_core.reference ─────────────

def test_reference_names_join_and_blank_codes_stay_unassigned():
    df = pd.DataFrame({"source": ["dwr_cdss", "dwr_cdss", "usgs_nwis"],
                       "site_id": ["COLPALCO", "WILHERNM", "09106150"],
                       "division": ["5", "3", None], "water_district": ["72", "99", None]})
    out = stations.with_reference_names(df).set_index("site_id")
    wd = reference.load("waterdistrict").set_index("waterDistrict")
    assert out.loc["COLPALCO", "division_name"] == "Colorado"
    assert out.loc["COLPALCO", "water_district_name"] == wd.loc[72, "waterDistrictName"]
    assert out.loc["WILHERNM", "division_name"] == "Rio Grande"
    assert pd.isna(out.loc["WILHERNM", "water_district_name"])           # 99: not a district
    assert out.loc["09106150", ["division_name", "water_district_name"]].isna().all()


def test_published_site_table_names_every_coded_colorado_station(tmp_path):
    out = stations.write_site_dimension(tmp_path / "sites.csv")
    seed = pd.read_csv(config.SITES_CSV, dtype=str)
    assert len(out) == len(seed) and list(out.columns) == stations.DIMENSION_COLUMNS
    dwr = out[out["source"] == "dwr_cdss"]
    assert dwr["division"].notna().mean() > 0.99
    colorado = dwr[dwr["scope"] != "out:outside-colorado"]
    assert colorado["water_district_name"].notna().all()
    assert colorado["division_name"].notna().all()
    wd = reference.load("waterdistrict")
    pairs = set(zip(wd["division"].astype(int), wd["waterDistrict"].astype(int), strict=True))
    got = colorado[["division", "water_district"]].astype(int)
    assert set(map(tuple, got.to_numpy())) <= pairs                       # district in division
    assert out.loc[out["source"] == "usgs_nwis", "division_name"].isna().all()
