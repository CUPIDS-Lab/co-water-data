"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. A geodatabase can't select columns,
so the zip is read outside the repository for the configured columns only (rule 1);
the well layers' WELL_NAME is never read. PARCEL_ID and MASTER_ID are DWR's parcel ID
numbers and are published as-is (GOVERNANCE.md "Authoritative ID numbers are
published", #103). No row is a well and no table carries coordinates, so the coordinate rule does
not apply."""
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info

from irrigated_lands import fetch, parcel_uses, schema, sources

FETCH_FIELDS = [sources.columns(), parcel_uses.fields()]
MIXED = False


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)
    # authoritative IDs are read as published (#178); a structure's name is not
    assert {"PARCEL_ID", "MASTER_ID"} <= set(sources.columns())
    assert "structureName" not in parcel_uses.fields()


def test_processed_schema_is_person_free(demo_frames):
    for table in schema.TABLES:
        personal_info.check_fields(schema.COLUMNS[table], mixed=MIXED)
        personal_info.check_fields(demo_frames[table].columns, mixed=MIXED)


def test_no_zip_is_written_under_data(demo_frames, sandbox):
    assert not list(sandbox["DATA"].rglob("*.zip"))
    assert {p.name for p in sandbox["PARCELS_DIR"].iterdir()} == {
        "div1.csv", "div2.csv", "republican.csv", "div5.csv", "dist47.csv"}
    for name in ("div1", "div5", "dist47"):  # free text is never read (#142)
        assert set(fetch.read_manifest()[name]["fields_not_read"]) == {"COMMENTS"}


def test_committed_snapshots_are_person_free():
    snap_dir = Path(__file__).resolve().parents[1] / "data" / "processed" / "snapshots"
    for prefix, table in (("gis_archive_", "gis_archive"), ("irrigated_acres_", "irrigated_acres")):
        for path in snap_dir.glob(f"{prefix}*.csv"):
            header = pd.read_csv(path, nrows=0).columns
            assert list(header) == schema.COLUMNS[table], path.name
            personal_info.check_fields(header, mixed=MIXED)
