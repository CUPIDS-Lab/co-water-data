"""End to end, offline: fixture geodatabases and REST pages -> five validated tables -> audit."""
import json

import pandas as pd

from irrigated_lands import config, fetch, pipeline, schema


def test_demo_run_builds_every_table(demo_frames):
    for t in schema.TABLES:
        assert list(demo_frames[t].columns) == schema.COLUMNS[t]
        assert (demo_frames[t]["run_id"] != "").all()
    prov = pd.read_csv(config.PROVENANCE_CSV)
    rest = prov[prov["source"].str.startswith("rest_")]
    assert set(prov["source"]) - set(rest["source"]) == {"div1", "div2", "republican", "div5",
                                                          "dist47"}
    # one record per district pulled, the 39 without a fixture as zero records (404)
    assert len(rest) == 41
    assert rest["extraction_notes"].str.contains("HTTP 404").sum() == 39
    assert (prov["extraction_quality"] == "clean").all()
    assert not config.SNAPSHOTS.exists() or not list(config.SNAPSHOTS.glob("*.csv"))


def test_parcels_take_the_layer_year_and_join_ids(demo_frames):
    p = demo_frames["irrigated_parcels"]
    assert len(p) == 50
    assert (p["cal_year"] == p["layer"].str[-4:]).all()
    # two Republican rows carry CAL_YEAR 2019 / 0 and two Division 5 2023 rows CAL_YEAR 0
    # upstream; kept, counted
    odd = p[p["source_cal_year"] != p["cal_year"]]
    assert len(odd) == 4 and set(odd["region"]) == {"republican", "div5"}
    assert set(odd.loc[odd["region"] == "div5", "source_cal_year"]) == {"0"}
    assert p["sw_wdids"].str.fullmatch(r"(\d{7}(;\d{7})*)?").all()


def test_parcel_ids_are_published_as_integers(demo_frames):
    # #103: DWR's PARCEL_ID / MASTER_ID published as-is; Div2 1954 stores MASTER_ID
    # as a float upstream, written here as a whole number.
    p = demo_frames["irrigated_parcels"]  # read back as text
    assert p["parcel_id"].str.fullmatch(r"\d+").all() and p["master_id"].str.fullmatch(r"\d+").all()
    d2 = p[p["layer"] == "Div2_Irrig_1954"]
    assert d2["parcel_id"].tolist()[0] == "21400001" and d2["master_id"].tolist()[0] == "7362"
    assert "0" in set(p["parcel_id"])  # DWR leaves some parcels without a PARCEL_ID


def test_acres_summary_adds_up_and_carries_names(demo_frames):
    p, a = demo_frames["irrigated_parcels"], demo_frames["irrigated_acres"]
    assert a["parcels"].astype(int).sum() == len(p)
    assert abs(a["acres"].astype(float).sum() - p["acres"].astype(float).sum()) < 0.1
    named = a[a["water_district"] != ""]
    assert (named["water_district_name"] != "").all() and (named["division_name"] != "").all()


def test_archive_record_matches_the_manifest(demo_frames):
    arch = demo_frames["gis_archive"].set_index("archive")
    man = fetch.read_manifest()
    for name, m in man.items():
        assert arch.loc[name, "sha256"] == m["sha256"]
        assert int(arch.loc[name, "bytes"]) == m["bytes"]
    assert arch.loc["div2", "first_year"] == "1954" and arch.loc["div2", "last_year"] == "2024"


def test_snapshot_pair_is_written_once_per_change(sandbox):
    assert pipeline.run(mode="demo", snapshot=True, snapshot_date="2026-12-09",
                        log=lambda *_: None) == pipeline.EX_OK
    names = sorted(p.name for p in config.SNAPSHOTS.glob("*.csv"))
    assert names == ["gis_archive_2026-12-09.csv", "irrigated_acres_2026-12-09.csv"]
    # same bytes next month: nothing new
    pipeline.run(mode="demo", snapshot=True, snapshot_date="2027-01-09", log=lambda *_: None)
    assert sorted(p.name for p in config.SNAPSHOTS.glob("*.csv")) == names
    report = json.loads((config.AUDIT / "audit.json").read_text())
    assert report["changed_since_last_snapshot"] == []
