"""#128: the monthly refresh pulls a recent window and merges it onto the deposited
history. Offline: the merge, the window, the backfill batches, and the pipeline's
exit codes around a history base."""
import datetime as dt

import pandas as pd
import pytest

from streamflow import config, history, pipeline

COLS = ["source", "vintage", "site_id", "site_name", "datetime", "variable", "value", "unit",
        "qa_flag", "concept"]


def _rows(*rows):
    """(source, site_id, date, value, qa_flag) -> canonical rows."""
    return pd.DataFrame([{"source": s, "vintage": "v", "site_id": i, "site_name": "",
                          "datetime": d, "variable": "discharge_cfs", "value": v, "unit": "cfs",
                          "qa_flag": q, "concept": ""} for s, i, d, v, q in rows], columns=COLS)


@pytest.mark.parametrize(("today", "start"), [
    (dt.date(2026, 12, 9), dt.date(2025, 10, 1)),
    (dt.date(2026, 10, 1), dt.date(2025, 10, 1)),
    (dt.date(2026, 9, 30), dt.date(2024, 10, 1)),
])
def test_recent_window_starts_with_the_previous_water_year(today, start):
    assert history.recent_start(today) == start
    assert (today - start).days >= 365                      # at least twelve months


def test_merge_keeps_base_rows_and_the_run_wins_on_the_key(tmp_path):
    base = _rows(("dwr_cdss", "A", "1990-01-01", "1.0", "A"),
                 ("dwr_cdss", "A", "2025-10-01", "2.0", "P"),      # provisional then
                 ("dwr_cdss", "A", "2025-10-02", "3.0", "P"),      # not in the window run
                 ("usgs_nwis", "1", "2000-05-05", "9.0", "A"),
                 ("dwr_cdss", "B", "2025-11-01", "4.0", "P"))
    run = _rows(("dwr_cdss", "A", "2025-10-01", "2.5", "A"),       # revised and approved
                ("dwr_cdss", "B", "2025-11-01", "4.0", "P"),
                ("dwr_cdss", "A", "2026-11-30", "5.0", "P"))
    base.to_csv(tmp_path / "base.csv", index=False)
    run.to_csv(tmp_path / "run.csv", index=False)
    stats = history.merge_onto_base(tmp_path / "run.csv", tmp_path / "base.csv", chunk_rows=2)
    out = pd.read_csv(tmp_path / "run.csv", dtype=str, keep_default_na=False)
    assert (stats["base_rows"], stats["current_rows"], stats["replaced"], stats["rows"]) == (5, 3, 2, 6)
    assert len(out) == 6 and not out.duplicated(history.KEY).any()
    val = out.set_index(["site_id", "datetime"])["value"]
    assert val[("A", "2025-10-01")] == "2.5"                      # the run's value wins
    assert val[("A", "2025-10-02")] == "3.0"                      # base-only rows stay
    assert val[("A", "1990-01-01")] == "1.0"
    assert list(out["datetime"]) == sorted(out["datetime"])       # still in date order
    assert stats["base_last"] == {"dwr_cdss": "2025-11-01", "usgs_nwis": "2000-05-05"}
    assert history.gaps(stats["base_last"], dt.date(2025, 10, 1), ["dwr_cdss", "usgs_nwis"]) == \
        {"usgs_nwis": "2000-05-05"}
    assert history.gaps(stats["base_last"], dt.date(2025, 10, 1), ["dwr_cdss"]) == {}


def test_merge_refuses_a_base_with_other_columns(tmp_path):
    _rows(("dwr_cdss", "A", "2025-10-01", "2.0", "P")).to_csv(tmp_path / "run.csv", index=False)
    _rows(("dwr_cdss", "A", "2025-10-01", "2.0", "P")).drop(columns="concept").to_csv(
        tmp_path / "base.csv", index=False)
    with pytest.raises(ValueError, match="base columns"):
        history.merge_onto_base(tmp_path / "run.csv", tmp_path / "base.csv")


def test_window_and_division_shape_the_requests():
    """--since asks each source for the window under its own file name; --division
    picks DWR stations by water division (the backfill batches)."""
    since = dt.date(2025, 10, 1)
    usgs = next(config.get_sources()["usgs_nwis"].discover(sites={"09095500"}, since=since))
    assert "time=2025-10-01%2F.." in usgs.url
    assert usgs.local_path.name == "09095500_00060_since20251001.json"
    dwr_src = config.get_sources()["dwr_cdss"]
    dwr = next(dwr_src.discover(sites={"COLCAMCO"}, since=since))
    assert "min-measDate=10%2F01%2F2025" in dwr.url
    assert dwr.local_path.name == "COLCAMCO_Streamflow_since20251001.json"
    full = next(dwr_src.discover(sites={"COLCAMCO"}))
    assert full.local_path.name == "COLCAMCO_Streamflow.json"     # never the same file
    seed = pd.read_csv(config.SITES_CSV, dtype=str, keep_default_na=False).set_index("site_id")
    div5 = {a.metadata["site_id"] for a in dwr_src.discover(divisions={"5"})}
    assert div5 and set(seed.loc[sorted(div5), "division"]) == {"5"}
    batches = [{a.metadata["site_id"] for a in dwr_src.discover(divisions={d})}
               for d in "1234567"]
    assert set().union(*batches) == {a.metadata["site_id"] for a in dwr_src.discover()}
    assert not list(config.get_sources()["usgs_nwis"].discover(divisions={"5"}))


def _demo_base(sandbox, tmp_path, *, last="2024-05-31"):
    """A history base: one old USGS row plus a stale copy of a demo row."""
    assert pipeline.run(mode="demo", log=lambda *_: None) == pipeline.EX_OK
    demo = pd.read_csv(config.CANONICAL_CSV, dtype=str, keep_default_na=False)
    old = demo.iloc[[0]].assign(datetime="1950-01-01", value="1.0")
    stale = demo.iloc[[0]].assign(value="-1.0")
    tail = demo.iloc[[0]].assign(datetime=last, value="2.0")
    dwr = demo.iloc[[0]].assign(source="dwr_cdss", site_id="COLCAMCO", datetime=last)
    base = pd.concat([old, tail, dwr, stale], ignore_index=True)
    base.to_csv(tmp_path / "base.csv", index=False)
    prov = pd.read_csv(config.PROVENANCE_CSV, dtype=str).assign(retrieved_at="2026-01-01T00:00:00Z")
    prov.to_csv(tmp_path / "base-provenance.csv", index=False)
    return demo


def test_monthly_run_merges_onto_the_history_base(sandbox, tmp_path):
    demo = _demo_base(sandbox, tmp_path)
    rc = pipeline.run(mode="demo", log=lambda *_: None, since=dt.date(2024, 6, 1),
                      base=tmp_path / "base.csv", base_provenance=tmp_path / "base-provenance.csv")
    assert rc == pipeline.EX_OK
    out = pd.read_csv(config.CANONICAL_CSV, dtype=str, keep_default_na=False)
    assert len(out) == len(demo) + 3                              # old + tail + DWR rows kept
    first = out[out["datetime"] == demo["datetime"].iloc[0]]
    assert list(first.loc[first["source"] == "usgs_nwis", "value"]) == [demo["value"].iloc[0]]
    prov = pd.read_csv(config.PROVENANCE_CSV, dtype=str)
    assert len(prov) == 2 and "2026-01-01T00:00:00Z" in set(prov["retrieved_at"])
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "## History base (#128)" in summary and "Gap" not in summary


def test_a_base_that_ends_before_the_window_exits_5(sandbox, tmp_path):
    _demo_base(sandbox, tmp_path, last="2023-01-01")
    rc = pipeline.run(mode="demo", log=lambda *_: None, since=dt.date(2024, 6, 1),
                      base=tmp_path / "base.csv")
    assert rc == pipeline.EX_BASE
    assert "Gap between the base and the window" in (sandbox / "audit" / "summary-latest.md").read_text()
    assert pipeline.run(mode="demo", log=lambda *_: None, base=tmp_path / "missing.csv") == \
        pipeline.EX_BASE
    assert pipeline.run(mode="demo", log=lambda *_: None, since=dt.date(2024, 6, 1)) == 0
    assert "## Window only" in (sandbox / "audit" / "summary-latest.md").read_text()


def test_cli_recent_window_and_batches(monkeypatch):
    seen = {}
    monkeypatch.setattr(pipeline, "run", lambda **kw: seen.update(kw) or 0)
    assert pipeline.main(["--recent", "--base", "b.csv", "--sources", "dwr_cdss"]) == 0
    assert seen["since"].month == 10 and seen["since"].day == 1 and str(seen["base"]) == "b.csv"
    pipeline.main(["--sources", "dwr_cdss", "--division", "1,2", "--no-fresh"])
    assert seen["divisions"] == {"1", "2"} and seen["since"] is None and seen["fresh"] is False
    with pytest.raises(SystemExit):
        pipeline.main(["--recent", "--since", "2025-10-01"])
