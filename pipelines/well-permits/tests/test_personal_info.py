"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93).

Fails if a fetch column list or the published schema carries a column rule 2 drops,
or if a published well coordinate is more precise than 0.01 degree. Copied from
``pipelines/_core/templates/test_personal_info.py``. Well permits are not a public
monitoring network, so no row is exempt from rounding.
"""
from urllib.parse import parse_qs, urlparse

from co_pipeline_core import personal_info

from well_permits import clean, schema, sources


def test_fetch_column_lists_are_person_free():
    personal_info.check_fields(sources.WELLPERMIT_FIELDS)
    personal_info.check_fields(sources.FINAL_PERMIT_SELECT, socrata=True)
    for col in ("contactName", "physicalAddress", "parcelName", "utmX", "section"):
        assert col not in sources.WELLPERMIT_FIELDS
    for col in ("claimant", "location", "utm_x", "comment"):
        assert col not in sources.FINAL_PERMIT_SELECT


def test_every_request_names_its_columns():
    rest = parse_qs(urlparse(sources.rest_url("dwr_wellpermit", prefix="0")).query)
    assert rest["fields"] == [",".join(sources.WELLPERMIT_FIELDS)]
    soc = parse_qs(urlparse(sources.socrata_url("gwc_final_permits")).query)
    assert soc["$select"] == [",".join(sources.FINAL_PERMIT_SELECT)]
    count = parse_qs(urlparse(sources.count_url(3)).query)
    assert count["fields"] == ["receipt"]


def test_processed_schema_is_person_free():
    personal_info.check_fields(schema.COLUMNS, socrata=True)


def test_published_well_coordinates_are_generalized(sandbox, fixtures_dir):
    from well_permits import pipeline

    pipeline.seed_demo("2026-12-09")
    permits = clean.run("2026-12-09", write_files=False)["permits"]
    assert permits["latitude"].notna().sum() >= 9
    assert personal_info.over_precise_rows(permits).empty
    assert (permits[personal_info.PRECISION_COLUMN] == personal_info.PRECISION_DEG).all()
