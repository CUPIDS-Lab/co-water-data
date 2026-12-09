"""Parsers against trimmed real responses, fetched 2026-12-09 with the pipeline's own
column lists: division-7 wells (5 in DWR's WEST SLOPE network, 7 not), division-2
geophysical-log wells, well 1's level history, and levels / picks modified since
2024-12-19."""
from groundwater import sources
from groundwater.parsers import dwr_rest


def test_wells_parse(fixtures_dir):
    df = dwr_rest.parse(fixtures_dir / "wells_div7_sample.json", sources.WELL_FIELDS)
    assert list(df.columns) == sources.WELL_FIELDS
    assert len(df) == 12 and df["wellId"].is_unique
    assert set(df["division"]) == {7}
    assert df["publicationName"].notna().sum() == 5
    assert str(df["wellId"].dtype) == "Int64"


def test_level_history_parses_local_dates(fixtures_dir):
    df = dwr_rest.parse(fixtures_dir / "levels_well1_sample.json", sources.LEVEL_FIELDS)
    assert len(df) == 12 and set(df["wellId"]) == {1}
    assert str(df["measurementDate"].iloc[0]) == "1983-05-26"     # -06:00 offset kept local
    assert df["depthWaterBelowLandSurface"].iloc[0] == 27.32


def test_recent_levels_and_picks_parse(fixtures_dir):
    lv = dwr_rest.parse(fixtures_dir / "levels_recent_sample.json", sources.LEVEL_FIELDS)
    pk = dwr_rest.parse(fixtures_dir / "picks_recent_sample.json", sources.PICK_FIELDS)
    assert len(lv) == 15 and lv["modified"].min() >= __import__("pandas").Timestamp("2024-12-19")
    assert len(pk) == 10 and pk["aquifer"].notna().all()


def test_log_wells_parse(fixtures_dir):
    df = dwr_rest.parse(fixtures_dir / "log_wells_div2_sample.json", sources.LOG_WELL_FIELDS)
    assert list(df.columns) == sources.LOG_WELL_FIELDS and len(df) == 8
    assert set(df["division"]) == {2}


def test_empty_frame_keeps_types():
    df = dwr_rest.parse_empty(sources.LEVEL_FIELDS)
    assert df.empty and str(df["wellId"].dtype) == "Int64"
