"""The USACE National Inventory of Dams cross-check (#146), offline.

The fixture ``fixtures/nid/nation_trimmed.csv`` is the NID national CSV of
2026-12-09 trimmed to 18 rows (15 dams in the jurisdictional fixture, one
associated dike, one Forest Service dam and one Wyoming dam) and without the
``Owner Names`` / ``Designer Names`` columns.
"""
import hashlib
import io

import pandas as pd
import pytest
from co_pipeline_core import personal_info

from dam_safety import config, fetch, nid

TRIMMED = "nid/nation_trimmed.csv"


def _nid(fixtures_dir) -> tuple[str, pd.DataFrame]:
    updated, rows = nid.extract(nid.demo_lines(fixtures_dir / TRIMMED))
    return updated, pd.DataFrame(rows, columns=nid.NID_COLUMNS)


def test_extract_keeps_colorado_and_only_the_person_free_columns(fixtures_dir):
    updated, n = _nid(fixtures_dir)
    assert updated == "2026-12-9"
    assert len(n) == 17 and set(n["State"]) == {"Colorado"}      # the Wyoming row is gone
    assert list(n.columns) == nid.NID_COLUMNS
    assert not {"Owner Names", "Designer Names"} & set(n.columns)
    nid.check_columns()


def test_owner_names_never_leave_the_stream():
    csv_text = ("Data Last Updated:,2026-12-9\n"
                + ",".join(nid.NID_COLUMNS + ["Owner Names"]) + "\n"
                + ",".join(["Colorado" if c == "State" else "x" for c in nid.NID_COLUMNS]
                           + ['"PERSON, A"']) + "\n")
    _, rows = nid.extract(io.StringIO(csv_text))
    assert len(rows) == 1 and "Owner Names" not in rows[0]
    assert "PERSON" not in repr(rows)


def test_a_missing_expected_column_fails_loudly():
    with pytest.raises(ValueError, match="Hazard Potential Classification"):
        nid.extract(io.StringIO("Data Last Updated:,x\n"
                                + ",".join(c for c in nid.NID_COLUMNS
                                           if c != "Hazard Potential Classification") + "\n"))


def test_kept_columns_pass_the_personal_information_check():
    with pytest.raises(personal_info.PersonalInfoError):
        personal_info.check_fields(["primary_name"], socrata=True, mixed=True)
    assert len(nid.check_columns()) == len(nid.NID_COLUMNS)


def test_crosscheck_on_the_demo_dams(demo_frames, fixtures_dir):
    dams = demo_frames["dams"].replace("", pd.NA)
    table = nid.crosscheck(dams, _nid(fixtures_dir)[1])
    by = table.set_index("damId")
    status = table["match_status"].value_counts().to_dict()
    assert status == {"matched": 15, "dwr_only": 3, "nid_only": 2}
    # Chimney Hollow Saddle Dam (active, high hazard, 2026 inventory) has no NID record yet.
    assert by.loc["040249", "match_status"] == "dwr_only"
    # Wildhorse #1: the NID carries another agency id, so it matches on the Federal ID;
    # DWR rates it Low, the NID High.
    w = by.loc["010532"]
    assert (w["match_method"], w["hazard_dwr"], w["hazard_nid"], w["hazard_comparison"]) == \
        ("federal_id", "Low", "High", "disagrees")
    assert bool(w["name_agrees"])                       # "WILDHORSE #1" vs "Wildhorse"
    # La Dore / Ladora: DWR 18 ft and 588 af, NID 23 ft and 280 af.
    ld = by.loc["020230"]
    assert bool(ld["height_disagrees"]) and bool(ld["storage_disagrees"])
    assert bool(ld["name_agrees"])        # through DWR's other name "LADORA DAM AND LAKE"
    assert by.loc["010227", "distance_km"] == 0.0 and not bool(by.loc["010227", "eap_disagrees"])
    dike = table[table["nid_federal_id"] == "CO01656S002"].iloc[0]
    assert dike["match_status"] == "nid_only" and dike["nid_associated_structure"] == "Yes"
    s = nid.summarize(table)
    assert s["by_method"] == {"agency_id": 13, "federal_id": 2}
    assert s["dwr_only_active_high_or_significant"] == 1 and s["hazard"]["disagrees"] == 1


def test_a_nonjurisdictional_dam_matches_through_the_agency_id():
    dams = pd.DataFrame([{"damId": "670403", "nidFederalId": None,
                          "jurisdiction": "non-jurisdictional", "physicalStatus": "Active",
                          "damName": "COTTONWOOD #2", "otherDamNames": None, "latitude": 40.0,
                          "longitude": -105.0, "damHeight": 10.0, "normalStorage": 30.0,
                          "hazardClass": None, "eap": None}])
    row = {c: "" for c in nid.NID_COLUMNS}
    row.update({"Federal ID": "CO02263", "NID ID": "CO02263", "Dam Name": "Cottonwood #2",
                "State or Federal Agency ID": "670403", "Latitude": "40.0",
                "Longitude": "-105.0105", "Dam Height (Ft)": "12",
                "Normal Storage (Acre-Ft)": "30", "Hazard Potential Classification": "Low"})
    t = nid.crosscheck(dams, pd.DataFrame([row])).iloc[0]
    assert (t["match_status"], t["match_method"], t["hazard_comparison"]) == \
        ("matched", "agency_id", "dwr_blank")
    assert 0.8 < t["distance_km"] < 1.0 and not bool(t["location_disagrees"])
    assert bool(t["height_disagrees"]) and not bool(t["storage_disagrees"])


def test_an_embankment_of_a_dam_complex_matches_its_associated_structure(fixtures_dir):
    # DWR gives every embankment of a complex the main dam's id; the NID lists the
    # others as associated structures under that NID ID (real Granby Dike 2 record).
    nid_rows = _nid(fixtures_dir)[1]
    dike = nid_rows[nid_rows["Federal ID"] == "CO01656S002"]
    main = dike.assign(**{"Federal ID": "CO01656", "Dam Name": "Granby",
                          "Is Associated Structure?": "No", "State or Federal Agency ID": ""})
    base = {"jurisdiction": "jurisdictional", "physicalStatus": "Active",
            "otherDamNames": None, "latitude": None, "longitude": None, "damHeight": None,
            "normalStorage": None, "hazardClass": None, "eap": None}
    dams = pd.DataFrame([{**base, "damId": "510001", "nidFederalId": "CO01656",
                          "damName": "GRANBY DIKE 2"},
                         {**base, "damId": "510002", "nidFederalId": "CO01656",
                          "damName": "GRANBY"}])
    t = nid.crosscheck(dams, pd.concat([main, dike])).set_index("damId")
    assert (t.loc["510001", "match_method"], t.loc["510001", "nid_federal_id"]) == \
        ("associated_name", "CO01656S002")
    assert (t.loc["510002", "match_method"], t.loc["510002", "nid_federal_id"]) == \
        ("federal_id", "CO01656")


def test_fetch_streams_the_national_file_and_saves_only_colorado(sandbox, fixtures_dir):
    body = (fixtures_dir / TRIMMED).read_bytes()

    class _Resp:
        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size):
            for i in range(0, len(body), 1000):      # split mid-line on purpose
                yield body[i:i + 1000]

    class _Sess:
        def get(self, url, timeout, stream):
            assert url == nid.NID_URL and stream
            return _Resp()

    info = nid.fetch(_Sess())
    assert info["national_sha256"] == hashlib.sha256(body).hexdigest()
    assert info["colorado_rows"] == 17 and info["nid_data_last_updated"] == "2026-12-9"
    saved = nid.load_raw()
    assert len(saved) == 17 and list(saved.columns) == nid.NID_COLUMNS
    assert nid.raw_path().is_relative_to(config.ORIGINAL)
    assert callable(fetch.fetch_nid)


def test_demo_audit_reports_the_crosscheck(demo_frames):
    text = (config.AUDIT / "summary-latest.md").read_text()
    assert "## National Inventory of Dams cross-check (#146)" in text
    assert "Matched: **15**" in text
    table = pd.read_csv(config.AUDIT / "nid_crosscheck.csv", dtype=str)
    assert list(table.columns) == nid.CROSSCHECK_COLUMNS
