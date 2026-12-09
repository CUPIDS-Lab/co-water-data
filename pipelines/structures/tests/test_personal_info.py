"""GOVERNANCE.md §Personal information in public agency records, rule 6 (#93), from
pipelines/_core/templates/test_personal_info.py. Structures are a *mixed* dataset:
ditches, canals, tunnels and reservoirs keep their names and full coordinates; wells
(and structures with no type) do not."""
import pandas as pd
from co_pipeline_core import personal_info

from dwr_structures import clean, config, schema, seed

FETCH_FIELDS = [spec["fields"] for spec in config.load_sources_config()["endpoints"].values()]
MIXED = True


def test_fetch_column_lists_are_person_free():
    for fields in FETCH_FIELDS:
        personal_info.check_fields(fields, mixed=MIXED)
    flat = {c for fields in FETCH_FIELDS for c in fields}
    assert "associatedContacts" not in flat
    # from/to/group structure names can be wells named for their owner: never requested
    assert not {c for c in flat if c.endswith("StructureName")}


def test_processed_schema_is_person_free():
    for spec in schema.TABLES.values():
        personal_info.check_fields(spec["columns"], mixed=MIXED)


def test_published_well_coordinates_are_generalized(demo_processed: pd.DataFrame):
    well = clean.is_well(demo_processed)
    assert well.sum() == 3                       # the fixture's three wells
    assert personal_info.over_precise_rows(demo_processed, exempt=~well).empty
    assert (demo_processed.loc[well, personal_info.PRECISION_COLUMN]
            == personal_info.PRECISION_DEG).all()
    assert demo_processed.loc[~well, personal_info.PRECISION_COLUMN].isna().all()


def test_well_rows_carry_no_name_alias_or_utm(demo_processed: pd.DataFrame):
    well = clean.is_well(demo_processed)
    for col in ["structureName", "associatedAkas", "utmX", "utmY"]:
        assert demo_processed.loc[well, col].isna().all(), col
    # non-well structures keep their names
    named = demo_processed.set_index("wdid")["structureName"]
    assert named["0404634"] == "ADAMS TUNNEL" and named["0604655"] == "MOFFAT TUNNEL"


def test_committed_seed_names_no_well():
    conv = seed.load_conveyances()
    personal_info.check_fields(conv.columns, mixed=MIXED)
    well = personal_info.is_well_type(conv["structureType"])
    assert conv.loc[well, "stationName"].isna().all()
