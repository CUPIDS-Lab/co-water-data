"""The personal-information rule (GOVERNANCE.md, #93): enforced offline (rule 6)."""
from water_rights import config, privacy, schema
from water_rights.parsers import dwr_netamount

WELL_WDID = "0603342"


def test_fetch_field_lists_request_no_dropped_column():
    cfg = config.load_sources_config()
    for slug in ("dwr_netamount", "dwr_transaction"):
        assert privacy.dropped(cfg[slug]["fields"]) == [], slug


def test_processed_schemas_carry_no_dropped_column():
    for cols in (schema.NET_AMOUNT_COLUMNS, schema.TRANSACTION_COLUMNS, schema.STRUCTURE_COLUMNS):
        assert privacy.dropped(cols) == []


def test_dropped_matches_governance_spellings():
    found = privacy.dropped(["contactName", "physicalAddress", "parcelId", "utmX",
                             "coordinatesNs", "q40", "wellName", "comments", "wdid", "permit"])
    assert "wdid" not in found and "permit" not in found   # identifiers stay
    assert len(found) == 8


def test_well_name_dropped_and_coordinates_generalized(net_payload):
    well = next(r for r in net_payload["ResultList"] if r["wdid"] == WELL_WDID)
    assert well["structureName"]                      # the fixture is unredacted
    out = privacy.minimize_record(well)
    assert out["structureName"] is None
    assert out["latitude"] == round(well["latitude"], 2)
    assert out["longitude"] == round(well["longitude"], 2)


def test_non_well_name_and_location_kept(net_payload):
    ditch = net_payload["ResultList"][0]
    out = privacy.minimize_record(ditch)
    assert out["structureName"] == "ANDERSON DITCH"
    assert out["latitude"] == ditch["latitude"]


def test_well_types_and_blank_type_are_redacted():
    for t in ("Well", "Well Field", "Well Group", "", None):
        assert privacy.is_well(t)
    for t in ("Ditch", "Reservoir", "Pipeline", "Spring", "Minimum Flow"):
        assert privacy.name_is_public(t)


def test_unrequested_and_dropped_fields_never_saved():
    row = {"wdid": "0600501", "structureType": "Ditch", "structureName": "X DITCH",
           "comments": "free text", "contactName": "someone", "extra": 1}
    out = privacy.minimize_record(row, allowed_fields=["wdid", "structureType",
                                                       "structureName", "comments"])
    assert set(out) == {"wdid", "structureType", "structureName"}


def test_minimize_is_idempotent(net_payload):
    once = privacy.minimize_payload(net_payload)
    assert privacy.minimize_payload(once) == once


def test_published_well_coordinates_have_at_most_two_decimals(fixtures_dir):
    _, st = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage="2026-12-09")
    wells = st[st["privacy_redacted"]]
    assert len(wells) and wells["structure_name"].isna().all()
    for c in ("latitude", "longitude"):
        assert (wells[c].round(2) == wells[c]).all()
    assert (wells["coord_precision_deg"] == 0.01).all()
