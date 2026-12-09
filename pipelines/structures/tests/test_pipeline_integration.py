"""End to end, offline: fixtures -> validated tables -> audit -> exit 0."""
import pandas as pd

from dwr_structures import config, pipeline, schema


def test_demo_run(demo_frames):
    for t in schema.REQUIRED + ["diversions_daily", "telemetry_discharge_daily",
                                "conveyance_crosscheck"]:
        assert t in demo_frames, t
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert (prov["extraction_quality"] == "clean").all() and len(prov) == 6
    text = (config.AUDIT / "summary-latest.md").read_text()
    assert text.startswith("# structures audit") and "| FAIL" not in text


def test_harmonized_on_wdid_and_water_class(demo_frames):
    wc = demo_frames["water_classes"]
    for t in ("diversions_monthly", "diversions_daily"):
        joined = demo_frames[t].merge(wc[["wdid", "waterClassNum", "sourceDescr"]],
                                      on=["wdid", "waterClassNum"], how="left")
        assert joined["sourceDescr"].notna().any()
        assert len(joined) == len(demo_frames[t])


def test_daily_needs_a_key_in_live_mode(sandbox):
    import pytest
    with pytest.raises(SystemExit, match="CDSS_API_KEY"):
        pipeline.run(mode="live", daily=True, log=lambda *_: None)
