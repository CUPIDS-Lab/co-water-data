"""Personal-information rule (#93): well names are blanked, ditch names are kept."""
import pandas as pd

from admin_calls import schema
from admin_calls.parsers import dwr_calls


def test_well_structure_name_is_blanked_but_wdid_kept(historical_payload):
    df = dwr_calls.frame_from_records(historical_payload["ResultList"]).set_index("call_number")
    row = df.loc[5454]                               # a sump well placing a call
    assert pd.isna(row["location_structure_name"]) and pd.isna(row["priority_structure_name"])
    assert row["location_wdid"] == "1005707"


def test_rule_matches_the_word_well_only():
    names = pd.DataFrame({"location_structure_name": [
        "SMITH WELL", "M W EXAMPLE WELL NO 4A", "WELLS NORTH D", "BAGWELL D",
        "WELLS & STARR DITCH", "HOME SUPPLY DITCH"]})
    out = schema.redact_well_names(names)["location_structure_name"]
    assert out.isna().tolist() == [True, True, False, False, False, False]
