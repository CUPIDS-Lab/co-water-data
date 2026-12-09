"""Offline demo run end to end, and the merge of a monthly window with a history."""
import pandas as pd

from groundwater import clean, fetch, pipeline


def test_demo_run_publishes_four_tables(sandbox):
    assert pipeline.run(mode="demo", vintage="2026-12-09", log=lambda *_: None) == 0
    proc = sandbox / "processed"
    wells = pd.read_csv(proc / "wells.csv")
    levels = pd.read_csv(proc / "water-levels.csv")
    assert len(wells) == 12 and wells["wellId"].is_unique
    assert set(levels["snapshot_date"]) == {"2026-12-09"} and levels["run_id"].nunique() == 1
    assert len(levels) == 15 + 12
    assert (proc / "geophysical-log-wells.csv").exists() and (proc / "geophysical-log-picks.csv").exists()
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "cells holding exactly one rounded well" in summary
    assert summary.count("more precision: **0**") == 2
    prov = pd.read_csv(proc / "provenance.csv")
    assert prov["source_url"].str.contains("fields=").all() and len(prov) == 5


def test_latest_modified_wins_per_measurement():
    df = pd.DataFrame({"wellId": pd.array([1, 1, 1], dtype="Int64"),
                       "measurementDate": ["2020-01-01", "2020-01-01", "2020-02-01"],
                       "depthToWater": [10.0, 11.0, 12.0],
                       "modified": pd.to_datetime(["2021-01-01", "2023-01-01", "2021-01-01"])})
    out = clean.latest_per_key(df, "levels")
    assert out["depthToWater"].tolist() == [11.0, 12.0]


def test_live_run_with_a_failed_request_exits_partial(sandbox, monkeypatch):
    """A failed page must not publish silently as an empty table."""
    def fake_fetch_all(arts, *, log=print, force=False):
        pipeline.seed_demo("2026-12-09")
        (sandbox / "audit" / "fetch_errors.json").write_text('[{"source": "dwr_gw_levels"}]')
        return sorted((sandbox / "original").rglob("*_p001.json"))
    monkeypatch.setattr(fetch, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(pipeline.sources, "discover", lambda vintage: [])
    assert pipeline.run(mode="live", vintage="2026-12-09", log=lambda *_: None) == pipeline.EX_PARTIAL
