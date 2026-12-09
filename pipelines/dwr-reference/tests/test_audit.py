"""Integrity checks, boundary reconciliation and the version check."""
import pandas as pd

from dwr_reference import audit


def _frames():
    return {
        "waterdivision": pd.DataFrame({"division": [1, 2]}),
        "waterdistrict": pd.DataFrame({"division": [1, 2], "waterDistrict": [1, 10]}),
        "stream_network": pd.DataFrame({
            "division": [1, 1], "waterDistrict": [1, 1], "gnisId": ["00000001", "00000002"],
            "TributaryToGnisId": [None, "00000001"]}),
    }


def test_integrity_passes_on_consistent_tables():
    assert all(c["ok"] for c in audit.integrity(_frames()))


def test_integrity_catches_an_orphan_stream_and_district():
    f = _frames()
    f["stream_network"].loc[1, "TributaryToGnisId"] = "09999999"
    f["waterdistrict"].loc[1, "division"] = 9
    bad = {c["check"]: c for c in audit.integrity(f) if not c["ok"]}
    assert bad["stream_network.TributaryToGnisId in stream_network.gnisId"]["examples"] == ["09999999"]
    assert bad["waterdistrict.division in waterdivision"]["examples"] == [9]


def test_reconcile_normalizes_punctuation():
    frames = {"managementdistrict": pd.DataFrame({"managementDistrictName": ["W - Y", "UNKNOWN"]}),
              "boundary_management_districts": pd.DataFrame({"managementDistrictName": ["W-Y"]})}
    (r,) = audit.reconcile_boundaries(frames)
    assert r["ok"] and r["rest"] == 1


def test_version_check_lists_added_removed_and_changed(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    pd.DataFrame({"division": [1, 2, 3], "divisionName": ["a", "b", "c"]}).to_csv(
        old / "waterdivision.csv", index=False)
    pd.DataFrame({"division": [1, 2, 4], "divisionName": ["a", "B", "d"]}).to_csv(
        new / "waterdivision.csv", index=False)
    pd.DataFrame({"county": ["ADAMS"]}).to_csv(old / "county.csv", index=False)
    pd.DataFrame({"county": ["ADAMS"]}).to_csv(new / "county.csv", index=False)
    rows = {r["table"]: r for r in audit.version_check(new, old, ["waterdivision", "county"])}
    w = rows["waterdivision"]
    assert (w["status"], w["added"], w["removed"], w["changed"]) == ("changed", 1, 1, 1)
    assert rows["county"]["status"] == "unchanged"
