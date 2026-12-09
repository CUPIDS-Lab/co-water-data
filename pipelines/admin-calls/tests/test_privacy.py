"""Personal-information rule (#93, #157): a structure is a well by DWR's structureType
(the committed seed), and by its name only when the seed lacks its WDID."""
import pandas as pd

from admin_calls import schema
from admin_calls.parsers import dwr_calls


def _calls(payload):
    return dwr_calls.frame_from_records(payload["ResultList"]).set_index("call_number")


def test_well_found_by_type_is_blanked_and_rounded(historical_payload):
    """2205049 MOGOTE CAMPGROUND NO 1: DWR types it WELL; its name lacks the word."""
    row = _calls(historical_payload).loc[11792]
    assert pd.isna(row["location_structure_name"]) and pd.isna(row["priority_structure_name"])
    assert row["location_wdid"] == "2205049" and row["priority_wdid"] == "2205049"
    assert row["coord_precision_deg"] == 0.01
    assert (row["location_latitude"], row["location_longitude"]) == (37.07, -106.23)


def test_non_well_whose_name_contains_well_is_kept(historical_payload):
    """1005707 "... SUMP WELL": DWR types it DITCH, so the name and coordinates stay."""
    row = _calls(historical_payload).loc[5454]
    assert row["location_structure_name"] == "SAMPLE SUMP WELL"
    assert row["priority_structure_name"] == "SAMPLE SUMP WELL"
    assert pd.isna(row["coord_precision_deg"]) and row["location_latitude"] == 38.476531


def test_wdid_missing_from_the_seed_falls_back_to_the_name():
    calls = pd.DataFrame({
        "location_wdid": ["1005707", "9999991", "9999992"],
        "location_structure_name": ["SAMPLE SUMP WELL", "SAMPLE SUMP WELL", "SAMPLE DITCH"],
        "location_latitude": [38.476531, 38.476531, 38.476531],
        "location_longitude": [-104.603558, -104.603558, -104.603558]})
    out = schema.redact_well_names(calls, types={"1005707": "DITCH"})
    assert out["location_structure_name"].isna().tolist() == [False, True, False]
    assert out["coord_precision_deg"].notna().tolist() == [False, True, False]


def test_blank_structure_type_counts_as_a_well():
    calls = pd.DataFrame({"priority_wdid": ["0200824", "0200817"],
                          "priority_structure_name": ["SAMPLE DITCH", "SAMPLE DITCH 2"]})
    out = schema.redact_well_names(calls, types={"0200824": None, "0200817": "DITCH"})
    assert out["priority_structure_name"].isna().tolist() == [True, False]


def test_each_name_follows_its_own_wdid():
    calls = pd.DataFrame({"location_wdid": ["0400524"], "location_structure_name": ["A DITCH"],
                          "priority_wdid": ["0404134"], "priority_structure_name": ["B"],
                          "bounding_wdid": ["0400999"], "bounding_structure_name": ["C"]})
    out = schema.redact_well_names(
        calls, types={"0400524": "DITCH", "0404134": "WELL", "0400999": "RESERVOIR"})
    assert out.loc[0, "location_structure_name"] == "A DITCH"
    assert pd.isna(out.loc[0, "priority_structure_name"])
    assert out.loc[0, "bounding_structure_name"] == "C"


def test_name_rule_matches_the_word_well_only():
    names = pd.DataFrame({"location_structure_name": [
        "SMITH WELL", "M W EXAMPLE WELL NO 4A", "WELLS NORTH D", "BAGWELL D",
        "WELLS & STARR DITCH", "HOME SUPPLY DITCH"]})
    out = schema.redact_well_names(names)["location_structure_name"]
    assert out.isna().tolist() == [True, True, False, False, False, False]
