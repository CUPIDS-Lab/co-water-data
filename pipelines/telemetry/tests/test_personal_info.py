"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. Telemetry is a *mixed* dataset: gages,
ditches and reservoirs keep their names and full coordinates; well-type stations (and
stations with no structure type) do not."""
import pandas as pd
from co_pipeline_core import personal_info

from dwr_telemetry import clean, config, schema, seed

FETCH_FIELDS = [spec["fields"] for spec in config.load_sources_config()["endpoints"].values()]
MIXED = True


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)
    flat = {c for fields in FETCH_FIELDS for c in fields}
    assert not {"measMadeBy", "measRemarks", "contactName"} & flat


def test_processed_schema_is_person_free():
    for spec in schema.TABLES.values():
        personal_info.check_fields(spec["columns"], mixed=MIXED)


def test_published_well_coordinates_are_generalized(demo_processed: pd.DataFrame):
    well = clean.is_well(demo_processed)
    assert well.sum() == 1                       # the fixture's groundwater-level well
    assert personal_info.over_precise_rows(demo_processed, exempt=~well).empty
    assert (demo_processed.loc[well, personal_info.PRECISION_COLUMN]
            == personal_info.PRECISION_DEG).all()
    assert demo_processed.loc[~well, personal_info.PRECISION_COLUMN].isna().all()


def test_well_rows_carry_no_station_name(demo_processed: pd.DataFrame):
    well = clean.is_well(demo_processed)
    assert demo_processed.loc[well, "stationName"].isna().all()
    named = demo_processed.set_index("abbrev")["stationName"]
    assert named["RIODELCO"].startswith("RIO GRANDE")


def test_committed_seed_names_no_one():
    s = seed.load_series()
    personal_info.check_fields(s.columns, mixed=MIXED)
    assert "stationName" not in s.columns
