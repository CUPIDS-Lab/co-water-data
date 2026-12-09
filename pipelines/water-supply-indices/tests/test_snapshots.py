"""Plan snapshots are dated and append-only (#102)."""
import pandas as pd
import pytest

from water_supply_indices import snapshots


def test_a_snapshot_is_never_overwritten(tmp_path):
    first = pd.DataFrame({"plan_id": ["9344"], "plan_status": ["Approved"]})
    path = snapshots.write_snapshot(first, "2026-12-09", tmp_path)
    before = path.read_bytes()
    with pytest.raises(snapshots.SnapshotExistsError):
        snapshots.write_snapshot(first.assign(plan_status="Withdrawn"), "2026-12-09", tmp_path)
    assert path.read_bytes() == before
    snapshots.write_snapshot(first, "2027-01-09", tmp_path)
    assert [p.name for p in snapshots.list_snapshots(tmp_path)] == [
        "swsp_plans_2026-12-09.csv", "swsp_plans_2027-01-09.csv"]
    assert len(snapshots.history(tmp_path)) == 2
