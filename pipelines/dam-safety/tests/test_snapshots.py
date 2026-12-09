"""Design-review snapshots are dated and append-only (#101)."""
import pandas as pd
import pytest

from dam_safety import snapshots


def test_a_snapshot_is_never_overwritten(tmp_path):
    first = pd.DataFrame({"damId": ["010780"], "status": ["PLANS APPROVED"]})
    path = snapshots.write_snapshot(first, "2026-12-09", tmp_path)
    before = path.read_bytes()
    with pytest.raises(snapshots.SnapshotExistsError):
        snapshots.write_snapshot(first.assign(status="CHANGED"), "2026-12-09", tmp_path)
    assert path.read_bytes() == before
    snapshots.write_snapshot(first, "2027-01-09", tmp_path)
    assert [p.name for p in snapshots.list_snapshots(tmp_path)] == [
        "design_review_2026-12-09.csv", "design_review_2027-01-09.csv"]
    assert len(snapshots.history(tmp_path)) == 2
