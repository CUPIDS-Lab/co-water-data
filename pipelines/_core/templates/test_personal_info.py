"""TEMPLATE — copy to pipelines/<name>/tests/test_personal_info.py and fill in the
three marked lines. GOVERNANCE.md §Personal information in public agency records,
rule 6: every DWR pipeline has an offline test that fails if its fetch column list or
its processed schema carries a column rule 2 drops, and, where it publishes wells, if
any well outside the monitoring-network exception has more than two decimal places.

Not collected by the _core test suite (it lives outside tests/).
"""
import pandas as pd

from co_pipeline_core import personal_info

from mymodule import schema, sources  # EDIT: your package's modules

# EDIT: every column list the pipeline sends as fields= / $select=
FETCH_FIELDS = [sources.WELL_FIELDS]
# EDIT: True only for mixed datasets (structures, water rights) that blank well rows
MIXED = False


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)


def test_processed_schema_is_person_free():
    personal_info.check_fields(schema.COLUMNS, mixed=MIXED)


def test_published_well_coordinates_are_generalized(demo_processed: pd.DataFrame):
    # demo_processed: a fixture that runs the offline demo and loads the processed
    # table. Pass exempt= the monitoring-network mask if the pipeline has one.
    assert personal_info.over_precise_rows(demo_processed).empty
    assert (demo_processed[personal_info.PRECISION_COLUMN] == personal_info.PRECISION_DEG).all()
