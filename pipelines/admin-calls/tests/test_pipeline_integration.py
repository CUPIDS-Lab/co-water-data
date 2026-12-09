"""End to end, offline: demo retrieve → clean → audit, into a temporary tree."""
import pandas as pd
import pytest

from admin_calls import clean, config, pipeline


@pytest.fixture
def tmp_tree(tmp_path, monkeypatch):
    data = tmp_path / "data"
    for name, path in {"ORIGINAL": data / "original", "PROCESSED": data / "processed",
                       "AUDIT": data / "audit", "SNAPSHOTS": data / "processed" / "snapshots"}.items():
        monkeypatch.setattr(config, name, path)
    monkeypatch.setattr(config, "CANONICAL_CSV", data / "processed" / "admin-calls.csv")
    monkeypatch.setattr(config, "PROVENANCE_CSV", data / "processed" / "provenance.csv")
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)
    return tmp_path


def test_demo_run_produces_a_valid_call_table(tmp_tree):
    assert pipeline.run(mode="demo", log=lambda m: None) == pipeline.EX_OK
    df = pd.read_csv(config.CANONICAL_CSV, dtype={"location_wdid": str})
    assert df["call_number"].is_unique
    assert len(df) == 17                                 # 13 history + 6 active, 2 shared
    assert df["is_active"].sum() == 6
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert set(prov["source"]) == {"dwr_calls_historical", "dwr_calls_active"}
    assert set(prov["extraction_quality"]) == {"clean"}
    assert (config.AUDIT / "summary-latest.md").exists()
    assert not list(config.SNAPSHOTS.glob("*.csv"))         # demo never writes the archive


def test_merge_keeps_the_latest_modified_and_prefers_active_on_a_tie():
    cols = ["source", "call_number", "modified"]
    hist = pd.DataFrame([["dwr_calls_historical", 1, "2026-01-02T00:00:00-07:00"],
                         ["dwr_calls_historical", 2, "2026-01-05T00:00:00-07:00"]], columns=cols)
    act = pd.DataFrame([["dwr_calls_active", 1, "2026-01-02T00:00:00-07:00"],
                        ["dwr_calls_active", 2, "2026-01-03T00:00:00-07:00"]], columns=cols)
    for df in (hist, act):
        for c in clean.schema.LONG_COLUMNS:
            if c not in df:
                df[c] = None
    out = clean.merge([hist, act]).set_index("call_number")["source"].to_dict()
    assert out == {1: "dwr_calls_active", 2: "dwr_calls_historical"}


def test_call_table_carries_reference_labels(tmp_tree):
    """#122: division and calling-district names from co_pipeline_core.reference; the
    archive's columns stay as committed."""
    from co_pipeline_core import reference

    from admin_calls import schema

    assert pipeline.run(mode="demo", log=lambda m: None) == pipeline.EX_OK
    df = pd.read_csv(config.CANONICAL_CSV, dtype={"location_wdid": str})
    assert list(df.columns) == schema.TABLE_COLUMNS
    div = reference.load("waterdivision").set_index("division")["divisionName"]
    wd = reference.load("waterdistrict").set_index("waterDistrict")["waterDistrictName"]
    assert (df["division_name"] == df["division"].map(div)).all()
    assert (df["location_water_district"]
            == df["location_wdid"].map(reference.water_district_of_wdid)).all()
    named = df["location_water_district"].isin(wd.index)
    assert (df.loc[named, "location_water_district_name"]
            == df.loc[named, "location_water_district"].map(wd)).all()
    # compact WDIDs such as 6499999 (a state-line point, district 64) are named too
    assert named.mean() > 0.9
    assert not set(schema.REFERENCE_COLUMNS) & set(schema.ARCHIVE_COLUMNS)
