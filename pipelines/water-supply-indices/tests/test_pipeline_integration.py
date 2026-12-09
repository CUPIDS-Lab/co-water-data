"""End to end, offline: fixtures -> four validated tables -> audit -> exit 0."""
import pandas as pd

from water_supply_indices import config, pipeline, schema


def test_demo_run_builds_every_table(demo_frames):
    for t in schema.TABLES:
        assert list(demo_frames[t].columns) == schema.COLUMNS[t]
        assert (demo_frames[t]["run_id"] != "").all()
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert len(prov) == 4 and (prov["extraction_quality"] == "clean").all()
    assert prov["extraction_notes"].str.contains("rowsUpdatedAt=2026-12-08T10:00:00Z").all()
    assert prov["extraction_notes"].str.contains("dataset=").all()
    assert not config.SNAPSHOTS.exists() or not list(config.SNAPSHOTS.glob("*.csv"))


def test_swsi_tables_are_harmonized(demo_frames):
    basin, huc, comp = (demo_frames[t] for t in ("swsi_basin", "swsi_huc", "swsi_components"))
    assert set(basin["division"]) == {str(d) for d in range(1, 8)}
    assert (huc["huc8"].str.fullmatch(r"\d{8}")).all()
    assert basin["report_date"].str.fullmatch(r"\d{4}-\d{2}-01").all()
    # the 2016-07 component id reused for two components survives as two rows
    reused = comp[(comp["component_id"] == "07099400") & (comp["report_date"] == "2016-07-01")]
    assert set(reused["component_name"]) == {"ARKANSAS RIVER ABOVE PUEBLO", "PUEBLO RESERVOIR INFLOW"}


def test_plans_carry_reference_names_and_two_statutes(demo_frames):
    plans = demo_frames["swsp_plans"]
    assert (plans["division_name"] != "").all() and (plans["water_district_name"] != "").all()
    assert len(plans[plans["plan_id"] == "9344"]) == 2
    assert plans["expiration_date"].str.fullmatch(r"(\d{4}-\d{2}-\d{2})?").all()
    assert (plans["source_rows_updated_at"] == "2026-12-08T10:00:00Z").all()


def test_snapshot_on_request_survives_fresh_runs(sandbox):
    rc = pipeline.run(mode="demo", snapshot=True, snapshot_date="2026-12-09", log=lambda *_: None)
    assert rc == pipeline.EX_OK
    path = config.SNAPSHOTS / "swsp_plans_2026-12-09.csv"
    before = path.read_bytes()
    pipeline.run(mode="demo", fresh=True, snapshot=True, snapshot_date="2026-12-09",
                 log=lambda *_: None)
    assert path.read_bytes() == before
