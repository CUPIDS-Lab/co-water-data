"""#153: hourly values for every in-scope series, batched by water year x division,
resumable around DWR's daily limit, published one file per water year. Offline."""
import datetime as dt

import pandas as pd
import pytest

from dwr_telemetry import config, fetch, hourly, pipeline, seed, sources

TODAY = dt.date(2026, 12, 9)
QUIET = {"log": lambda *_: None}


def _series(rows):
    return pd.DataFrame(rows, columns=["abbrev", "parameter", "division", "parameterPorStart"])


def test_batches_run_newest_water_year_first_one_parameter_a_request():
    s = _series([("A1", "GAGE_HT", "1", "2024-03-15"), ("A1", "AIRTEMP", "1", "2025-11-02"),
                 ("D1", "GAGE_HT", "1", "2025-01-01"), ("B2", "WATTEMP", "2", "2025-06-01"),
                 ("C1", "PRECIP", "1", "2026-12-01"), ("E1", "TOT_2&4", "1", "2020-01-01")])
    reqs = hourly.plan(s, TODAY)
    assert [r.name for r in reqs[:4]] == [
        "hourly-wy2026-div1-AIRTEMP-001", "hourly-wy2026-div1-GAGE_HT-001",
        "hourly-wy2026-div1-TOT_2-4-001", "hourly-wy2026-div2-WATTEMP-001"]
    assert list(dict.fromkeys(r.meta["batch"] for r in reqs)) == [
        "wy2026-div1", "wy2026-div2", "wy2025-div1", "wy2025-div2", "wy2024-div1",
        "wy2023-div1", "wy2022-div1", "wy2021-div1", "wy2020-div1"]
    gage = reqs[1]
    assert gage.endpoint == "hourly" and "/telemetrytimeserieshour/" in gage.url
    assert gage.params == {"abbrev": "A1,D1", "parameter": "GAGE_HT",       # in-scope rows only
                           "startDate": "10/01/2025", "endDate": "10/01/2026"}
    assert gage.meta["est_rows"] == 2 * 365 * 24
    assert reqs[0].meta["est_rows"] == (365 - 31 - 1) * 24                  # AIRTEMP from Nov 2
    assert "parameter=TOT_2%264" in reqs[2].url                             # & is encoded
    a1_2024 = next(r for r in reqs if r.name == "hourly-wy2024-div1-GAGE_HT-001")
    assert a1_2024.params["abbrev"] == "A1"                                 # D1 not started
    assert a1_2024.params["startDate"] == "03/15/2024" and a1_2024.params["endDate"] == "10/01/2024"
    assert all("C1" not in r.params["abbrev"] for r in reqs)                # not started by WY2026
    # the current water year only on request, with its end date in the names
    cur = hourly.plan(s, TODAY, water_years=[2027], divisions={"1"})
    assert "hourly-wy2027-to20261209-div1-PRECIP-001" in [r.name for r in cur]
    assert {r.params["endDate"] for r in cur} == {"12/10/2026"}


def test_stations_are_asked_fifty_at_a_time():
    s = _series([(f"S{i:03d}", "GAGE_HT", "1", "2020-01-01") for i in range(120)])
    reqs = hourly.plan(s, TODAY, water_years=[2026])
    assert [r.name for r in reqs] == [f"hourly-wy2026-div1-GAGE_HT-00{i}" for i in (1, 2, 3)]
    assert [len(r.params["abbrev"].split(",")) for r in reqs] == [50, 50, 20]


def test_plan_table_sizes_batches_in_calls_rows_and_keyed_days():
    s = _series([(f"S{i:03d}", "GAGE_HT", "1", "2020-01-01") for i in range(60)])
    table = hourly.plan_table(hourly.plan(s, TODAY, water_years=[2026, 2025]))
    assert list(table["batch"]) == ["wy2026-div1", "wy2025-div1"]
    assert list(table["requests"]) == [2, 2] and list(table["est_rows"]) == [60 * 8760] * 2
    assert list(table["est_calls"]) == [9 + 2, 9 + 2]          # 50 x 8,760 rows = 9 pages
    per_day = config.load_sources_config()["hourly_rows_per_keyed_day"]
    assert table["cum_keyed_days"].iloc[-1] == round(table["est_rows"].sum() / per_day, 1)


def test_the_committed_seed_plan_asks_every_in_scope_series_and_nothing_else():
    scoped = seed.in_scope()
    reqs = hourly.plan(scoped, TODAY)
    assert reqs[0].meta["water_year"] == 2026 and reqs[-1].meta["water_year"] <= 1986
    asked = [(a, r.params["parameter"]) for r in reqs if r.meta["water_year"] == 2026
             for a in r.params["abbrev"].split(",")]
    started = scoped[scoped["parameterPorStart"].str.slice(0, 10) < "2026-10-01"]
    assert sorted(asked) == sorted(zip(started["abbrev"], started["parameter"]))
    total = sum(r.meta["est_rows"] for r in reqs)
    assert 300e6 < total < 340e6                     # the documented ~326 million rows
    assert all(len(r.url) < 4000 for r in reqs)      # 50 abbrevs fit in a URL


def test_demo_publishes_the_water_year_without_the_next_years_midnight(sandbox):
    assert pipeline.run_hourly(mode="demo", **QUIET) == pipeline.EX_OK
    out = sandbox["PROCESSED"] / "telemetry_hourly"
    df = pd.read_csv(out / "wy2026.csv", dtype=str)
    assert len(df) == 48                                   # 2 in-scope series x 24 hours
    assert set(zip(df["abbrev"], df["parameter"])) == {("0100569A", "DISCHRG"),
                                                       ("PLAKERCO", "GAGE_HT")}   # not streamflow's
    assert df["measDate"].min() == "2026-09-30 00:00" and df["measDate"].max() == "2026-09-30 23:00"
    prov = pd.read_csv(out / "provenance.csv")
    assert len(prov) == 1 and prov["sha256"].str.len().eq(64).all()
    text = (sandbox["AUDIT"] / "summary-latest-hourly.md").read_text()
    assert "water years published: 2026" in text and "| `wy2026.csv` |" in text


def test_hitting_the_limit_exits_5_and_names_the_resume_point(sandbox, monkeypatch):
    def limited(reqs, **_):
        return {"rows": 0, "zero": [], "errors": [{"error": "HTTP 403"}], "skipped": [],
                "limit_reached": True, "stopped_at": reqs[0].name}
    monkeypatch.setattr(fetch, "fetch_all", limited)
    rc = pipeline.run_hourly(mode="live", water_years=[2026], divisions={"7"}, **QUIET)
    assert rc == pipeline.EX_LIMIT
    text = (sandbox["AUDIT"] / "summary-latest-hourly.md").read_text()
    assert "Stopped at the CDSS daily limit" in text and "starts at `hourly-wy2026-div7-AIRTEMP-001`" in text
    assert ("uv run python -m dwr_telemetry.pipeline --mode live --hourly --no-fresh "
            "--water-years 2026 --division 7") in text
    assert not list((sandbox["PROCESSED"] / "telemetry_hourly").glob("wy*.csv"))
    plan = pd.read_csv(sandbox["AUDIT"] / "hourly-plan.csv")
    assert list(plan["batch"]) == ["wy2026-div7"]


def test_a_resumed_run_skips_saved_pages_and_known_empty_requests(sandbox, monkeypatch):
    cfg = config.load_sources_config()
    done = sources._request(cfg, "hourly", "hourly-wy2026-div1-001", {"abbrev": "A"})
    empty = sources._request(cfg, "hourly", "hourly-wy2026-div1-002", {"abbrev": "B"})
    done.local_path.parent.mkdir(parents=True)
    done.local_path.write_text("not read")                    # the manifest is enough
    manifest = {"dwr_rest/hourly/hourly-wy2026-div1-001.json": {
        "endpoint": "hourly", "request": done.name, "page": 1, "pages": 1, "rows": 7},
        f"hourly/{empty.name}#zero": {"endpoint": "hourly", "request": empty.name, "zero": True}}
    fetch.write_manifest(manifest, config.HOURLY_MANIFEST)
    monkeypatch.setattr(fetch, "_get", lambda *_: pytest.fail("no request expected"))
    res = fetch.fetch_all([done, empty], manifest_path=config.HOURLY_MANIFEST, record_zero=True,
                          **QUIET)
    assert res["rows"] == 7 and [z["request"] for z in res["zero"]] == [empty.name]
    st = hourly.status(pd.DataFrame({"request": [done.name, empty.name, "x"]}), manifest)
    assert list(st["status"]) == ["complete", "zero", "pending"]


def test_a_daily_fresh_run_keeps_the_hourly_tree(sandbox):
    assert pipeline.run_hourly(mode="demo", **QUIET) == pipeline.EX_OK
    assert pipeline.run(mode="demo", fresh=True, **QUIET) == pipeline.EX_OK
    assert config.HOURLY_MANIFEST.exists()
    assert (sandbox["PROCESSED"] / "telemetry_hourly" / "wy2026.csv").exists()
    assert (sandbox["PROCESSED"] / "telemetry_daily.csv").exists()


def test_a_year_over_the_dataverse_limit_is_split_by_division(tmp_path, monkeypatch):
    parts = {}
    for div in ("1", "2"):
        p = tmp_path / f"part{div}.csv"
        p.write_text(f"A{div},GAGE_HT,2026-01-01 00:00,1.0,ft,O,,4,x\n")
        parts[div] = [p]
    assert [p.name for p in hourly._write(parts, 2026, tmp_path)] == ["wy2026.csv"]
    monkeypatch.setattr(hourly, "DATAVERSE_FILE_LIMIT", 60)
    written = hourly._write(parts, 2026, tmp_path)
    assert [p.name for p in written] == ["wy2026-div1.csv", "wy2026-div2.csv"]
    assert not (tmp_path / "wy2026.csv").exists()


def test_cli_hourly_options(sandbox, monkeypatch):
    assert pipeline._water_years("2020-2022,2026") == [2026, 2022, 2021, 2020]
    for bad in (["--hourly", "--fresh"], ["--hourly", "--backfill"], ["--water-years", "2026"]):
        with pytest.raises(SystemExit):
            pipeline.main(bad)
    seen = {}
    monkeypatch.setattr(pipeline, "run_hourly", lambda **kw: seen.update(kw) or 0)
    assert pipeline.main(["--hourly", "--no-fresh", "--water-years", "2025-2026",
                          "--division", "1,2", "--plan"]) == 0
    assert seen == {"mode": "live", "water_years": [2026, 2025], "divisions": {"1", "2"},
                    "plan_only": True}


def test_plan_only_is_offline(sandbox, monkeypatch):
    monkeypatch.setattr(fetch, "fetch_all", lambda *a, **k: pytest.fail("no network"))
    assert pipeline.run_hourly(water_years=[2026], plan_only=True, **QUIET) == 0
    plan = pd.read_csv(sandbox["AUDIT"] / "hourly-plan.csv", dtype={"division": str})
    assert list(plan["division"]) == ["1", "2", "3", "4", "5", "6", "7"]
    reqs = pd.read_csv(sandbox["AUDIT"] / "hourly-requests.csv")
    assert reqs["request"].str.startswith("hourly-wy2026-div").all()
    assert list(plan.columns)[:3] == ["order", "batch", "water_year"]
