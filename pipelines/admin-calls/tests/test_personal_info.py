"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93, #115):
the fetch column list and the published schemas carry no column rule 2 drops, and a
calling structure that is a well is published at 0.01-degree precision. Stamped from
pipelines/_core/templates/test_personal_info.py.
"""
import pandas as pd
from co_pipeline_core import personal_info

from admin_calls import config, schema
from admin_calls.parsers import dwr_calls

# Every column list the pipeline sends as fields=.
FETCH_FIELDS = [config.load_sources_config()["fields"]]
# Mixed: calling structures are mostly ditches, canals and reservoirs, occasionally wells.
MIXED = True


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)


def test_processed_schema_is_person_free():
    personal_info.check_fields(schema.LONG_COLUMNS, mixed=MIXED)
    personal_info.check_fields(schema.ARCHIVE_COLUMNS, mixed=MIXED)


def test_published_well_coordinates_are_generalized(historical_payload):
    calls = dwr_calls.frame_from_records(historical_payload["ResultList"])
    not_well = calls["coord_precision_deg"].isna()
    assert personal_info.over_precise_rows(calls, lat="location_latitude",
                                           lon="location_longitude", exempt=not_well).empty
    well = calls.set_index("call_number").loc[5454]          # a sump well placing a call
    assert well["coord_precision_deg"] == personal_info.PRECISION_DEG
    assert (well["location_latitude"], well["location_longitude"]) == (38.48, -104.6)
    ditch = calls.set_index("call_number").loc[1653]
    assert pd.isna(ditch["coord_precision_deg"]) and ditch["location_latitude"] == 40.206584
