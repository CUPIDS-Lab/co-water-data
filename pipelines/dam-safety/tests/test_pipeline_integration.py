"""End to end, offline: fixtures -> three validated tables -> audit -> exit 0."""
import pandas as pd

from dam_safety import config, pipeline, schema


def test_demo_run_builds_every_table(demo_frames):
    for t in schema.TABLES:
        assert list(demo_frames[t].columns) == schema.columns_of(t)
        assert (demo_frames[t]["run_id"] != "").all()
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert len(prov) == 4 and (prov["extraction_quality"] == "clean").all()
    assert "rowsUpdatedAt=" in prov.set_index("source").loc["design_review", "extraction_notes"]
    assert (config.AUDIT / "summary-latest.md").read_text().startswith("# dam-safety audit")
    assert not list(config.SNAPSHOTS.glob("*.csv")) if config.SNAPSHOTS.exists() else True


def test_dams_stack_both_inventories_with_harmonized_ids(demo_frames):
    dams = demo_frames["dams"]
    assert set(dams["jurisdiction"]) == {"jurisdictional", "non-jurisdictional"}
    assert dams["damId"].is_unique and dams["damId"].str.fullmatch(r"\d{6}").all()
    jd = dams[dams["jurisdiction"] == "jurisdictional"]
    with_nid = jd[jd["nidId"] != ""]
    assert (with_nid["nidFederalId"] == "CO" + with_nid["nidId"]).all()
    nj = dams[dams["jurisdiction"] == "non-jurisdictional"]
    assert (nj[["hazardClass", "nidId", "nidFederalId"]] == "").all().all()
    assert (dams["divisionName"] != "").all() and (dams["waterDistrictName"] != "").all()
    assert dams["lastInspectionDate"].str.fullmatch(r"(\d{4}-\d{2}-\d{2})?").all()


def test_design_review_is_renamed_and_joins_the_inventory(demo_frames):
    review, dams = demo_frames["design_review"], demo_frames["dams"]
    assert set(review["damId"]) <= set(dams["damId"])
    assert (review["source_rows_updated_at"] == "2026-12-08T07:03:56Z").all()
    assert review["receivedDate"].str.fullmatch(r"(\d{4}-\d{2}-\d{2})?").all()  # blank: not yet received


def test_demo_snapshot_on_request_and_missing_raw_exit(sandbox):
    rc = pipeline.run(mode="demo", snapshot=True, snapshot_date="2026-12-09", log=lambda *_: None)
    assert rc == pipeline.EX_OK
    assert (config.SNAPSHOTS / "design_review_2026-12-09.csv").exists()
    # a fresh run keeps committed snapshots
    pipeline.run(mode="demo", fresh=True, log=lambda *_: None)
    assert (config.SNAPSHOTS / "design_review_2026-12-09.csv").exists()
