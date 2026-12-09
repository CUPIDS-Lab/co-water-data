"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. Dam owners (primaryName,
primaryContact, applicantName), State staff (inspector, assignedTo) and the livestock
tank title (usually the applicant's name) are never fetched or published. No row is a
well, so the precise-location columns are allowed (MIXED) and the well-coordinate
rounding does not apply; the dams' own coordinates are published as DWR gives them."""
from co_pipeline_core import personal_info

from dam_safety import schema, sources

FETCH_FIELDS = [a.metadata.get("fields") or a.metadata["select"] for a in sources.discover()]
MIXED = True


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED, socrata=True)


def test_processed_schema_is_person_free(demo_frames):
    for table in schema.TABLES:
        personal_info.check_fields(schema.columns_of(table), mixed=MIXED)
        personal_info.check_fields(demo_frames[table].columns, mixed=MIXED)


def test_owner_names_do_not_appear_in_any_output(demo_frames, fixtures_dir):
    # the raw REST sample of 2026-12-09 named this owner; the fixture must not carry it
    for path in fixtures_dir.rglob("*.json"):
        assert "LAMBERTSON" not in path.read_text()
    for df in demo_frames.values():
        assert not df.apply(lambda c: c.str.contains("LAMBERTSON")).any().any()


def test_committed_snapshots_are_person_free():
    from pathlib import Path

    import pandas as pd

    snap_dir = Path(__file__).resolve().parents[1] / "data" / "processed" / "snapshots"
    for path in snap_dir.glob("design_review_*.csv"):
        header = pd.read_csv(path, nrows=0).columns
        assert list(header) == schema.design_review_columns(), path.name
        personal_info.check_fields(header, mixed=MIXED)
