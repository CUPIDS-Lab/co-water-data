"""The committed conveyance seed: built by rule, checksummed, never hand-edited."""
import json

import pandas as pd
from co_pipeline_core.provenance import sha256_file

from dwr_structures import config, seed


def test_build_keeps_diversion_structures_and_splits_multi_wdid(fixtures_dir):
    rows = json.loads((fixtures_dir / "telemetrystation.json").read_text())["ResultList"]
    out = seed.build_from_stations(pd.DataFrame(rows))
    assert set(out["abbrev"]) == {"ADATUNCO", "MOFTUNCO", "ROBTUNCO", "HSPCOMCO", "BURDITCO"}
    assert sorted(out.loc[out["abbrev"] == "BURDITCO", "wdid"]) == ["1000605", "1000806"]
    assert out.duplicated(["wdid", "abbrev"]).sum() == 0       # HSPCOMCO listed 4 times
    assert out["wdid"].str.fullmatch(r"\d{7}").all()


def test_well_type_station_names_are_blanked():
    st = pd.DataFrame({"stationType": ["Diversion Structure"] * 2, "wdid": ["0100001", "0100002"],
                       "abbrev": ["A", "B"], "stationName": ["SMITH WELL", "BIG DITCH"],
                       "structureType": ["Well", "Ditch"], "stationPorStart": [None, None]})
    for c in seed.SEED_COLUMNS:
        if c not in st:
            st[c] = None
    out = seed.build_from_stations(st).set_index("abbrev")
    assert pd.isna(out.loc["A", "stationName"]) and out.loc["B", "stationName"] == "BIG DITCH"


def test_committed_seed_matches_its_manifest():
    m = pd.read_csv(config.LOOKUPS / "manifest.csv", dtype=str).iloc[0]
    assert m["table"] == "conveyances" and m["source_url"].startswith("https://dwr.state.co.us/")
    assert sha256_file(config.CONVEYANCES_CSV) == m["csv_sha256"], "regenerate, don't hand-edit"
    conv = seed.load_conveyances()
    assert len(conv) == int(m["rows"])
    assert {"0404634", "0604655", "8000653"} <= set(conv["wdid"])   # Adams, Moffat, Roberts


def test_committed_seed_joins_the_reference_districts():
    from co_pipeline_core import reference
    conv = seed.load_conveyances()
    wd = reference.load("waterdistrict")
    known = {(str(a), str(b)) for a, b in zip(wd["division"], wd["waterDistrict"])}
    pairs = set(zip(conv["division"], conv["waterDistrict"]))
    assert pairs <= known
    # every WDID names a real district; the station's own district differs from its
    # WDID's district for a few (a gage below the headgate, or across a boundary):
    # 24 of 674 rows on 2026-12-09, documented in the data dictionary
    wdid_district = conv["wdid"].map(reference.water_district_of_wdid)
    assert set(wdid_district) <= set(wd["waterDistrict"])
    assert (wdid_district != conv["waterDistrict"].astype(int)).sum() <= 30
