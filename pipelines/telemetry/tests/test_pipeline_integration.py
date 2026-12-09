"""End to end, offline: fixtures -> validated tables -> audit -> exit 0."""
import pandas as pd

from dwr_telemetry import config, pipeline, schema


def test_demo_run(demo_frames):
    for t in schema.TABLES:
        assert (t in demo_frames) != (t in schema.PARTITIONED), t   # hourly: its own mode
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert (prov["extraction_quality"] == "clean").all() and len(prov) == 5
    text = (config.AUDIT / "summary-latest.md").read_text()
    assert text.startswith("# telemetry audit") and "| FAIL" not in text


def test_daily_values_are_in_scope_and_carry_units(demo_frames):
    d, s = demo_frames["telemetry_daily"], demo_frames["series"]
    joined = d.merge(s[["abbrev", "parameter", "scope", "parameterUnit"]],
                     on=["abbrev", "parameter"], how="left")
    assert (joined["scope"] == "in").all()
    assert ("RIODELCO", "DISCHRG") not in set(zip(d["abbrev"], d["parameter"]))  # streamflow's
    assert {"WATTEMP", "PRECIP", "AIRTEMP", "GAGE_HT"} <= set(d["parameter"])
    assert joined["parameterUnit"].notna().all()


def test_stations_join_the_reference_names(demo_frames):
    st = demo_frames["stations"].set_index("abbrev")
    assert st.loc["RIODELCO", "divisionName"] == "Rio Grande"
    assert st["waterDistrictName"].notna().all()


def test_limit_reached_exits_5(sandbox, monkeypatch):
    def fake_live(**_):
        pipeline._seed_demo()
        return {"limit reached": True}
    monkeypatch.setattr(pipeline, "retrieve_live", fake_live)
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_LIMIT


def test_backfill_plans_full_history_requests(sandbox, monkeypatch):
    """--backfill (#153): the inventory plus water-year windows reaching each batch's
    earliest series; --start is a floor."""
    import datetime as dt

    from dwr_telemetry import fetch

    seen = []

    def fake_fetch_all(reqs, **_):
        seen.extend(reqs)
        return {"rows": 0, "zero": [], "errors": [], "skipped": [], "limit_reached": False}

    monkeypatch.setattr(fetch, "fetch_all", fake_fetch_all)
    info = pipeline.retrieve_live(backfill=True, end=dt.date(2026, 12, 9), log=lambda *_: None)
    daily = [r for r in seen if r.endpoint == "daily"]
    assert seen[0].endpoint == "datatypes" and all(r.name.startswith("backfill-") for r in daily)
    starts = {r.params["startDate"][-4:] for r in daily}
    assert min(starts) < "1990" and "full period of record" in info["window"]
    seen.clear()
    pipeline.retrieve_live(backfill=True, start=dt.date(2020, 1, 1), end=dt.date(2026, 12, 9),
                           log=lambda *_: None)
    assert min(int(r.params["startDate"][-4:]) for r in seen if r.endpoint == "daily") >= 2020
