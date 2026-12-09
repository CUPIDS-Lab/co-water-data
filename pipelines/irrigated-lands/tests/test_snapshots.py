"""Snapshots are dated, append-only, and written only when a zip's bytes change."""
import pandas as pd
import pytest

from irrigated_lands import snapshots


def _archive(sha: str) -> pd.DataFrame:
    return pd.DataFrame({"archive": ["div1", "div2"], "sha256": ["a" * 64, sha]})


def test_a_snapshot_is_never_overwritten(tmp_path):
    acres = pd.DataFrame({"region": ["div1"], "acres": [1.0]})
    paths = snapshots.write_pair(_archive("b" * 64), acres, "2026-12-09", tmp_path)
    before = [p.read_bytes() for p in paths]
    with pytest.raises(snapshots.SnapshotExistsError):
        snapshots.write_pair(_archive("c" * 64), acres, "2026-12-09", tmp_path)
    assert [p.read_bytes() for p in paths] == before


def test_only_changed_archives_trigger_a_snapshot(tmp_path):
    assert snapshots.changed(_archive("b" * 64), tmp_path) == ["div1", "div2"]
    snapshots.write_pair(_archive("b" * 64), pd.DataFrame({"x": [1]}), "2026-12-09", tmp_path)
    assert snapshots.changed(_archive("b" * 64), tmp_path) == []
    assert snapshots.changed(_archive("c" * 64), tmp_path) == ["div2"]
