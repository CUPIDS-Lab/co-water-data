"""Offline demo run end to end, and the merge of a monthly window with a history."""
import pandas as pd

from groundwater import clean, fetch, pipeline


def test_demo_run_publishes_four_tables_and_the_usgs_crosswalk(sandbox):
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
    dwr = prov["source"].str.startswith("dwr_")
    assert prov.loc[dwr, "source_url"].str.contains("fields=").all() and dwr.sum() == 5
    # USGS requests name their columns and never ask for geometry (#155)
    assert (prov.loc[~dwr, "source_url"].str.contains("properties=")
            & prov.loc[~dwr, "source_url"].str.contains("skipGeometry=true")).all()
    assert (~dwr).sum() == 2
    xw = pd.read_csv(proc / "usgs-crosswalk.csv", dtype={"usgsSiteId": str})
    assert len(xw) == 11 and xw["usgs_found"].all()      # 11 of the 12 demo wells carry one
    assert "USGS cross-walk" in summary
    assert "encodes latitude and longitude to the second: **" in summary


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
    monkeypatch.setattr(pipeline.sources, "discover", lambda vintage, **kw: [])
    assert pipeline.run(mode="live", vintage="2026-12-09", log=lambda *_: None) == pipeline.EX_PARTIAL


def test_monthly_window_merges_onto_a_history_vintage(sandbox, tmp_path):
    """--levels-base: the full record survives, a re-modified measurement is replaced,
    and base rows keep the stamps of the run that retrieved them."""
    assert pipeline.run(mode="demo", vintage="2026-12-09", log=lambda *_: None) == 0
    hist = pd.read_csv(sandbox / "processed" / "water-levels.csv")
    base = hist.assign(snapshot_date="2026-01-01", run_id="HIST")
    base = pd.concat([base, base.iloc[[0]].assign(measurementDate="1950-01-01")])
    base.loc[base.index[1], "depthToWater"] = -1.0              # an old value, modified later
    base_csv = tmp_path / "base.csv"
    base.to_csv(base_csv, index=False)
    assert pipeline.run(mode="demo", vintage="2026-12-09", levels_base=base_csv,
                        log=lambda *_: None) == 0
    out = pd.read_csv(sandbox / "processed" / "water-levels.csv")
    assert len(out) == len(hist) + 1                            # the 1950 row is kept
    assert not (out["depthToWater"] == -1.0).any()              # a tie: this run's row wins
    old = out[out["measurementDate"] == "1950-01-01"]
    assert old["snapshot_date"].tolist() == ["2026-01-01"] and old["run_id"].tolist() == ["HIST"]
    assert out.groupby(["wellId", "measurementDate"]).size().max() == 1


def test_well_tables_carry_reference_names(sandbox):
    """#122: division / district names joined through co_pipeline_core.reference."""
    from co_pipeline_core import reference

    assert pipeline.run(mode="demo", vintage="2026-12-09", log=lambda *_: None) == 0
    div = reference.load("waterdivision").set_index("division")["divisionName"]
    wd = reference.load("waterdistrict").set_index("waterDistrict")["waterDistrictName"]
    for name in ("wells.csv", "geophysical-log-wells.csv"):
        df = pd.read_csv(sandbox / "processed" / name)
        cols = list(df.columns)
        assert cols.index("divisionName") == cols.index("waterDistrict") + 1
        coded = df[df["waterDistrict"].fillna(0) > 0]
        assert len(coded), name
        assert (coded["divisionName"] == coded["division"].map(div)).all()
        assert (coded["waterDistrictName"] == coded["waterDistrict"].map(wd)).all()
    out = clean.with_reference_names(pd.DataFrame({"division": [0, None],
                                                   "waterDistrict": [0, 99]}))
    assert out[["divisionName", "waterDistrictName"]].isna().all().all()


def test_resumed_run_anchors_monthly_windows_to_the_vintage(sandbox, monkeypatch):
    """A `--no-fresh --vintage <date>` resume days later must ask for the same
    `modified` windows (same keys) the first day saved, not a new set (#155)."""
    import datetime as dt

    asked = []

    def fake_fetch_all(arts, *, log=print, force=False):
        asked.extend(a.key for a in arts if a.key.startswith("mod"))
        return []
    monkeypatch.setattr(fetch, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(fetch, "fetch_usgs", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "_usgs_ids", lambda vintage: [])
    pipeline.run(mode="live", fresh=False, vintage="2026-12-10", log=lambda *_: None)
    expected = {a.key for a in pipeline.sources.discover("2026-12-10", today=dt.date(2026, 12, 10))
                if a.key.startswith("mod")}
    assert set(asked) == expected
    last_window = max(expected)
    assert last_window <= "mod20261210"
