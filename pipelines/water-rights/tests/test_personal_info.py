"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93).

Stamped from pipelines/_core/templates/test_personal_info.py: fails if a fetch
column list or a processed schema carries a column rule 2 drops, or if a published
well has a coordinate finer than 0.01°. Water rights is a mixed dataset (wells
alongside ditches and reservoirs), so well rows are blanked rather than the
columns dropped. Plus checks of the fetch-time minimization this pipeline adds.
"""
import pandas as pd
import pytest
from co_pipeline_core import personal_info

from water_rights import config, pipeline, privacy, schema

FETCH_FIELDS = [config.load_sources_config()[s]["fields"]
                for s in ("dwr_netamount", "dwr_transaction")]
MIXED = True
WELL_WDID = "0603342"


@pytest.fixture
def demo_structures(tmp_data) -> pd.DataFrame:
    assert pipeline.run(mode="demo", log=lambda *_: None) == pipeline.EX_OK
    return pd.read_csv(config.STRUCTURES_CSV, dtype={"wdid": str})


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)


def test_processed_schema_is_person_free():
    for cols in (schema.NET_AMOUNT_COLUMNS, schema.TRANSACTION_COLUMNS, schema.STRUCTURE_COLUMNS):
        personal_info.check_fields(cols, mixed=MIXED)


def test_published_well_coordinates_are_generalized(demo_structures):
    wells = demo_structures["privacy_redacted"].astype(bool)
    assert wells.any() and demo_structures.loc[wells, "structure_name"].isna().all()
    assert personal_info.over_precise_rows(demo_structures, exempt=~wells).empty
    assert (demo_structures.loc[wells, personal_info.PRECISION_COLUMN]
            == personal_info.PRECISION_DEG).all()
    assert demo_structures.loc[~wells, personal_info.PRECISION_COLUMN].isna().all()


def test_well_name_and_coordinates_minimized_at_collection(net_payload):
    well = next(r for r in net_payload["ResultList"] if r["wdid"] == WELL_WDID)
    assert well["structureName"]                      # the fixture is unredacted
    out = privacy.minimize_record(well)
    assert out["structureName"] is None
    assert out["latitude"] == round(well["latitude"], 2)
    assert out["longitude"] == round(well["longitude"], 2)
    assert out["orderNumber"] == well["orderNumber"]   # JSON types untouched


def test_non_well_name_and_location_kept(net_payload):
    ditch = net_payload["ResultList"][0]
    out = privacy.minimize_record(ditch)
    assert out["structureName"] == "ANDERSON DITCH" and out["latitude"] == ditch["latitude"]


def test_well_types_and_blank_type_are_wells():
    for t in ("Well", "Well Field", "Well Group", "", None):
        assert privacy.is_well(t)
    for t in ("Ditch", "Reservoir", "Pipeline", "Spring", "Minimum Flow"):
        assert privacy.name_is_public(t)


def test_unrequested_and_dropped_fields_never_saved():
    row = {"wdid": "0600501", "structureType": "Ditch", "structureName": "X DITCH",
           "comments": "free text", "contactName": "someone"}
    out = privacy.minimize_record(row, allowed_fields=["wdid", "structureType",
                                                       "structureName", "contactName"])
    assert set(out) == {"wdid", "structureType", "structureName"}


def test_minimize_is_idempotent(net_payload):
    once = privacy.minimize_payload(net_payload)
    assert privacy.minimize_payload(once) == once
