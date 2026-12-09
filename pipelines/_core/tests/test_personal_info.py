"""The DWR personal-information helper (issue #93 rule; helper #115)."""
from pathlib import Path

import pandas as pd
import pytest

from co_pipeline_core import personal_info as pi

REPO = Path(__file__).resolve().parents[3]
GOVERNANCE = REPO / "docs" / "governance" / "GOVERNANCE.md"


def test_drop_sets_match_the_governance_table():
    table = pi.governance_table_columns(GOVERNANCE.read_text(encoding="utf-8"))
    assert table["drop"] == set(pi.ALWAYS_DROP), "edit GOVERNANCE.md and personal_info together"
    assert table["well_rows"] == set(pi.WELL_ROW_DROP)
    assert table["prefix"] == set(pi.PREFIXES)
    assert table["generalize"] == set(pi.GENERALIZE)


def test_check_fields_rejects_dropped_columns_in_any_spelling():
    ok = "receipt,permit,latitude,longitude,county,driller,drillerLic"
    assert pi.check_fields(ok) == ok.split(",")
    for bad in (["receipt", "contactName"], ["permit", "parcel_name"], ["CONTACT_ADDRESS"],
                ["physicalWhatever"], ["wellId", "wellName"], ["utmX"], ["section"],
                ["coordinatesNsDir"], ["locationNumber"], ["locnum"]):
        with pytest.raises(pi.PersonalInfoError):
            pi.check_fields(bad)
    # free-text comments and remarks, in any dataset and any spelling (#142)
    for bad in (["wdid", "comments"], ["permit_no", "comment"], ["receipt", "actionComment"],
                ["abbrev", "meas_remarks"], ["callNumber", "setComments", "releaseComment"]):
        with pytest.raises(pi.PersonalInfoError):
            pi.check_fields(bad, mixed=True, socrata=True)
    assert pi.check_fields(["wdid", "commentType"]) == ["wdid", "commentType"]
    # a prefix match that is not personal: a dam's condition (#101)
    assert pi.check_fields(["damId", "physicalStatus"]) == ["damId", "physicalStatus"]
    with pytest.raises(pi.PersonalInfoError):
        pi.check_fields(["receipt", "title"])
    with pytest.raises(pi.PersonalInfoError):
        pi.check_fields(["plan_id", "plan_name"], socrata=True, mixed=True)
    # Socrata mirrors: generic words checked only when asked
    assert pi.check_fields(["receipt", "address", "location"])
    with pytest.raises(pi.PersonalInfoError):
        pi.check_fields("receipt,permit,address,postal_code,location", socrata=True)
    with pytest.raises(pi.PersonalInfoError):
        pi.check_fields(["receipt", "utm_x", "coordsew_dir"], socrata=True)
    # mixed datasets may fetch the well-row columns; they are blanked per row instead
    assert pi.check_fields(["wdid", "structureName", "structureType", "utmX"], mixed=True)
    with pytest.raises(pi.PersonalInfoError):
        pi.check_fields(["wdid", "associatedContacts"], mixed=True)


def test_authoritative_ids_are_published_not_dropped():
    # Maintainer decision 2026-12-09 (#103): agency ID numbers are kept as-is,
    # on well rows too; only the names beside them are dropped.
    ids = sorted(pi.AUTHORITATIVE_IDS)
    for mixed in (False, True):
        for socrata in (False, True):
            assert pi.personal_columns(ids, mixed=mixed, socrata=socrata) == []
    assert pi.check_fields(["parcel_id", "master_id", "well_id"], socrata=True)
    df = pd.DataFrame({"wdid": ["0100501"], "structureType": ["WELL"], "permit": ["12345-F"],
                       "structureName": ["SMITH WELL 1"], "parcelName": ["SMITH FARM"]})
    out = pi.blank_well_rows(pi.drop_personal(df, mixed=True))
    assert out[["wdid", "permit"]].iloc[0].tolist() == ["0100501", "12345-F"]
    assert pd.isna(out["structureName"].iloc[0]) and "parcelName" not in out


def test_drop_personal_and_blank_well_rows():
    df = pd.DataFrame({
        "wdid": ["0100501", "0100502", "0100503"],
        "structureName": ["BIG DITCH", "SMITH WELL 1", "MYSTERY"],
        "structureType": ["DITCH", "WELL", None],
        "utmX": [500000.0, 500100.0, 500200.0],
        "associatedContacts": ["x", "y", "z"],
    })
    assert list(pi.drop_personal(df).columns) == ["wdid", "structureType"]
    mixed = pi.blank_well_rows(pi.drop_personal(df, mixed=True))
    assert "associatedContacts" not in mixed
    assert mixed["structureName"].tolist()[0] == "BIG DITCH"
    assert mixed["structureName"].isna().tolist() == [False, True, True]
    assert mixed["utmX"].isna().tolist() == [False, True, True]


def test_generalize_coords_rounds_wells_and_keeps_exempt_rows():
    df = pd.DataFrame({"latitude": [39.123456, 40.0, None], "longitude": [-105.98765, -104.5, -103.0],
                       "network": [False, True, False]})
    out = pi.generalize_coords(df, exempt=df["network"])
    assert out["latitude"].tolist()[:2] == [39.12, 40.0]
    assert out["longitude"].tolist()[0] == -105.99
    assert out[pi.PRECISION_COLUMN].tolist()[0] == 0.01
    assert pd.isna(out[pi.PRECISION_COLUMN].tolist()[1])
    assert pi.over_precise_rows(out).empty
    assert len(pi.over_precise_rows(df)) == 1  # the raw input fails the check
    exact = pd.DataFrame({"latitude": [39.123456], "longitude": [-105.1]})
    assert pi.over_precise_rows(exact, exempt=pd.Series([True])).empty


def test_single_well_cells_counts_lonely_cells():
    df = pd.DataFrame({
        "id": ["a", "a", "b", "c", "d", "e"],
        "latitude": [39.001, 39.002, 39.004, 40.0, 41.0, None],
        "longitude": [-105.0, -105.0, -105.001, -104.0, -103.0, -102.0],
    })
    # cells: (39.0,-105.0) holds a,a,b; (40,-104) holds c; (41,-103) holds d; e has no coords
    assert pi.single_well_cells(df) == 2
    assert pi.single_well_cells(df, id_column="id") == 2
    assert pi.single_well_cells(df.iloc[:2], id_column="id") == 1
    assert pi.single_well_cells(df.iloc[5:]) == 0
