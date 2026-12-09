"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93).

Fails if a fetch column list or the published schema carries a column rule 2 drops
(``wellName``, ``contact``, section/quarters, footage, ``locationNumber`` /
``locnum``, ...), or if a published well outside the monitoring-network exception has
a coordinate more precise than 0.01°. Copied from
``pipelines/_core/templates/test_personal_info.py``.
"""
from urllib.parse import parse_qs, urlparse

import pandas as pd
from co_pipeline_core import personal_info

from groundwater import clean, pipeline, schema, sources


def test_fetch_column_lists_are_person_free():
    for fields in sources.FIELDS.values():
        personal_info.check_fields(fields)
    for col in ("wellName", "contact", "coordinatesNs", "locationNumber", "q40"):
        assert col not in sources.WELL_FIELDS
    for col in ("wellName", "locnum", "coordsns", "section"):
        assert col not in sources.LOG_WELL_FIELDS
    assert "comment" not in sources.PICK_FIELDS


def test_every_request_names_its_columns():
    for table in sources.FIELDS:
        q = parse_qs(urlparse(sources.url(table, {"wellId": 1})).query)
        assert q["fields"] == [",".join(sources.FIELDS[table])]


def test_processed_schema_is_person_free():
    personal_info.check_fields(schema.COLUMNS)


def test_published_coordinates_are_generalized_outside_the_network(sandbox):
    pipeline.seed_demo("2026-12-09")
    t = clean.run("2026-12-09", write_files=False)
    wells, logs = t["wells"], t["log_wells"]
    net = wells["monitoring_network"]
    assert net.any() and (~net).any()
    assert personal_info.over_precise_rows(wells, exempt=net).empty
    assert personal_info.over_precise_rows(logs).empty
    assert (wells.loc[~net, "coord_precision_deg"] == 0.01).all()
    assert wells.loc[net, "coord_precision_deg"].isna().all()
    # the exception follows the data source (DWR publication network), not a name
    assert (wells.loc[net, "publicationName"].notna()).all()
    assert (logs["coord_precision_deg"] == 0.01).all()


def test_exception_is_not_granted_by_a_wellname_like_value():
    df = pd.DataFrame({"wellId": [1, 2], "publicationName": [pd.NA, "WEST SLOPE"],
                       "latitude": [37.123456, 37.123456], "longitude": [-107.1, -107.1],
                       "modified": pd.to_datetime(["2020-01-01", "2020-01-01"])})
    raw = df.reindex(columns=sources.WELL_FIELDS)
    raw[["wellId", "publicationName", "latitude", "longitude", "modified"]] = df[
        ["wellId", "publicationName", "latitude", "longitude", "modified"]]
    raw["wellId"] = raw["wellId"].astype("Int64")
    out = clean.build(raw, "wells", "2026-12-09", "r")
    assert out["latitude"].tolist() == [37.12, 37.123456]
