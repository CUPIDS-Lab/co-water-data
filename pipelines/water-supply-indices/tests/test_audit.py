"""Audit checks (informational, never gating)."""
import datetime as dt

from water_supply_indices import audit, clean, config, pipeline


def test_currency_gaps_range_and_plans(sandbox):
    pipeline.retrieve(mode="demo", fresh=True)
    frames = clean.run(run_id="test", snapshot_date="2026-12-09", write=False)
    cur = audit.currency(frames["swsi_basin"], dt.date(2026, 12, 9))
    assert cur == {"first": "2024-06", "latest": "2025-06", "months_behind": 18}
    gaps = audit.missing_months(frames["swsi_basin"], "basin")
    assert len(gaps["Arkansas"]) == 10     # 2024-07..2025-04: trimmed out of the fixture
    assert all(v == 0 for v in audit.out_of_range(frames["swsi_huc"]).values())
    assert audit.out_of_range(frames["swsi_huc"].assign(swsi=5.0))["swsi"] == len(frames["swsi_huc"])
    assert audit.crosswalk()["without_snowpack_basin"] == []
    p = audit.plans(frames["swsp_plans"])
    assert p["plans"] == 13 and p["plan_ids"] == 12 and p["without_wdid"] == 7
    text = audit.summary(frames, dt.date(2026, 12, 9))
    assert "The published SWSI ends at **2025-06**" in text
    assert (config.AUDIT / "audit.json").exists()
