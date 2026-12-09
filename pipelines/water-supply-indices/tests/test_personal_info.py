"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. SWSI names no one. The substitute
water supply plans' `plan_name` is sometimes a person's name, so it is never
requested; their section and quarter-section columns are not requested either. No
row is a well, so the coordinate rule does not apply (the plans carry no coordinates)."""
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

from water_supply_indices import schema, sources

FETCH_FIELDS = [a.metadata["select"] for a in sources.discover()]
MIXED = True


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED, socrata=True)
    plans = next(a for a in sources.discover() if a.name == "swsp_plans").metadata["select"]
    assert not {"plan_name", "section", "q160", "q40"} & set(plans)


def test_processed_schema_is_person_free(demo_frames):
    for table in schema.TABLES:
        personal_info.check_fields(schema.COLUMNS[table], mixed=MIXED)
        personal_info.check_fields(demo_frames[table].columns, mixed=MIXED)


def test_committed_snapshots_are_person_free():
    snap_dir = Path(__file__).resolve().parents[1] / "data" / "processed" / "snapshots"
    for path in snap_dir.glob("swsp_plans_*.csv"):
        header = pd.read_csv(path, nrows=0).columns
        assert list(header) == schema.COLUMNS["swsp_plans"], path.name
        personal_info.check_fields(header, mixed=MIXED)
