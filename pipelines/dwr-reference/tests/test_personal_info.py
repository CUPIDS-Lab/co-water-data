"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. Reference tables name no one; these
tests keep it that way. The well-coordinate test does not apply: no table here has
well locations."""
import pandas as pd
from co_pipeline_core import personal_info

from dwr_reference import config, schema

FETCH_FIELDS = [spec["fields"] for spec in config.load_sources_config()["dwr_rest"]["tables"].values()]
MIXED = False


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)


def test_processed_schema_is_person_free():
    for spec in schema.BOUNDARY_TABLES.values():
        personal_info.check_fields(spec["columns"].values(), mixed=MIXED)
    for name in schema.ALL_TABLES:
        header = pd.read_csv(config.LOOKUPS / f"{name}.csv", nrows=0).columns
        personal_info.check_fields(header, mixed=MIXED)
