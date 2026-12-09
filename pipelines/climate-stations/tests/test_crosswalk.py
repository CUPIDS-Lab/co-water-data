"""CDSS ↔ NRCS AWDB station crosswalk (issue #80).

The matching rules run on trimmed real catalog responses (CDSS climatestations +
AWDB stations); the committed lookup is checked against both pipelines' seeds.
"""
import csv
import json
from pathlib import Path

from climate_stations import config, crosswalk

XWALK = config.LOOKUPS / "snotel_crosswalk.csv"
SNOWPACK_SITES = config.PROJECT_DIR.parent / "snowpack" / "data" / "lookups" / "sites.csv"


def _build(fixtures_dir):
    catalog = json.loads((fixtures_dir / "cdss_climatestations_nrcs_sample.json").read_text())
    awdb = json.loads((fixtures_dir / "awdb_stations_sample.json").read_text())
    rows = crosswalk.build_crosswalk(catalog["ResultList"], awdb,
                                     snowpack_seed={"303:CO:SNTL"}, climate_seed={"10419"})
    return {r["cdss_site_id"]: r for r in rows}


def test_match_rules(fixtures_dir):
    rows = _build(fixtures_dir)
    assert "1" not in rows                     # NOAA record is not an NRCS station
    assert len(rows) == 5                      # one row per stationNum (POR records collapsed)
    burro = rows["1727"]                       # snow-course code → exact AWDB id
    assert (burro["awdb_triplet"], burro["match_method"]) == ("07K02:CO:SNOW", "id")
    assert burro["name_match"] and burro["distance_km"] < 1
    aspen = rows["8023"]                       # no CDSS coordinates: the id still decides
    assert aspen["awdb_triplet"] == "06K22:CO:SNOW" and aspen["distance_km"] == ""
    apishapa = rows["10419"]                   # legacy SNOTEL code → name + distance, not 05M07:CO:SNOW
    assert (apishapa["awdb_triplet"], apishapa["match_method"]) == ("303:CO:SNTL", "name_distance")
    assert apishapa["distance_km"] <= crosswalk.MAX_KM
    assert apishapa["snowpack_source"] == "nrcs_snotel"
    assert apishapa["in_snowpack_seed"] and apishapa["in_climate_seed"]


def test_ghcn_id_record_is_the_predecessor_snow_course(fixtures_dir):
    rows = _build(fixtures_dir)
    assert rows["10594"]["awdb_triplet"] == "829:CO:SNTL"     # Trinchera SNOTEL (05M08S)
    ghcn = rows["8058"]                                         # USS0005M08S, 1965–2000
    assert (ghcn["awdb_triplet"], ghcn["match_method"]) == ("05M08:CO:SNOW", "ghcn_id")
    assert ghcn["snowpack_source"] == "nrcs_snowcourse"


def test_unknown_site_id_is_listed_unmatched():
    catalog = [{"stationNum": 9, "siteId": "XYZ", "stationName": "NOWHERE", "dataSource": "NRCS"}]
    (row,) = crosswalk.build_crosswalk(catalog, [])
    assert row["match_method"] == "unmatched" and row["awdb_triplet"] == ""


def test_name_normalization():
    assert crosswalk.norm_name("Mc Clure Pass") == crosswalk.norm_name("McClure Pass")
    assert crosswalk.norm_name("LAKE IRWIN") == crosswalk.norm_name("Lake Irwin")


def _read(path: Path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def test_committed_crosswalk_resolves():
    rows = _read(XWALK)
    assert rows and list(rows[0]) == crosswalk.COLUMNS
    assert len({r["cdss_site_id"] for r in rows}) == len(rows)
    assert all(r["match_method"] != "unmatched" and r["awdb_triplet"] for r in rows)
    for r in rows:   # the snowpack source follows the triplet's network
        assert r["snowpack_source"] == crosswalk.AWDB_TO_SNOWPACK[r["awdb_triplet"].rsplit(":", 1)[1]]

    # every NRCS station in this pipeline's seed resolves to an AWDB triplet
    seed_nrcs = {r["site_id"] for r in _read(config.STATIONS_CSV) if r["network"] == "NRCS"}
    by_id = {r["cdss_site_id"]: r for r in rows}
    assert seed_nrcs and seed_nrcs <= set(by_id)
    assert all(by_id[s]["in_climate_seed"] == "True" for s in seed_nrcs)

    # in_snowpack_seed is true exactly for triplets in the snowpack seed
    snowpack = {r["site_id"] for r in _read(SNOWPACK_SITES)}
    for r in rows:
        assert (r["in_snowpack_seed"] == "True") == (r["awdb_triplet"] in snowpack)
