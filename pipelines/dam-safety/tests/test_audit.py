"""Audit flags on the demo tables (informational, never gating)."""
from dam_safety import audit, clean, config, pipeline, snapshots  # noqa: F401


def test_risk_flags_and_harmonization(sandbox):
    pipeline.retrieve(mode="demo", fresh=True)
    frames = clean.run(run_id="test", snapshot_date="2026-12-09", write=False)
    risk = audit.risk_flags(frames["dams"])
    assert risk["high_hazard_restricted"] >= 1
    assert risk["high_or_significant_without_eap"] >= 1
    h = audit.harmonization(frames["dams"], frames["livestock_erosion_dams"])
    assert len(h["wdid_malformed"]) >= 1          # the fixture keeps the 4- and 6-digit WDIDs
    assert h["wdid_district_mismatch"] >= 1
    d = audit.design_review_checks(frames["design_review"], frames["dams"])
    assert d["damId_not_in_inventory"] == []
    text = audit.summary(frames)
    assert "High- or significant-hazard dams without an EAP" in text
    assert (config.AUDIT / "audit.json").exists()
