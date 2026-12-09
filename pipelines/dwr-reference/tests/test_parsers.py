"""Parsers against trimmed real responses (REST JSON, zipped shapefile attributes)."""
import json

import pytest

from dwr_reference import parsers

FIELDS = {"waterdivision": ["division", "divisionName"],
          "divrecobservationcodes": ["obsCode", "startIyr", "endIyr", "obsCodeLong", "obsDescr"],
          "stream_network": ["division", "waterDistrict", "gnisId", "gnisName", "streamLength",
                             "tributaryToLevel", "TributaryToGnisId", "tribGnisName",
                             "tributaryToStreamMile"]}


def test_rest_water_divisions(fixtures_dir):
    df = parsers.parse_rest(fixtures_dir / "rest" / "waterdivision.json", FIELDS["waterdivision"])
    assert list(df.columns) == ["division", "divisionName"]
    assert len(df) == 7 and str(df["division"].dtype) == "Int64"
    assert df.set_index("division").loc[1, "divisionName"] == "South Platte"


def test_rest_nullable_years_stay_integers(fixtures_dir):
    df = parsers.parse_rest(fixtures_dir / "rest" / "divrecobservationcodes.json",
                            FIELDS["divrecobservationcodes"])
    assert str(df["endIyr"].dtype) == "Int64"
    assert df["endIyr"].isna().sum() == 9
    assert "2010.0" not in df.to_csv(index=False)        # not a float in the CSV


def test_rest_stream_ids_keep_leading_zeros(fixtures_dir):
    df = parsers.parse_rest(fixtures_dir / "rest" / "stream_network.json", FIELDS["stream_network"])
    assert "00010001" in set(df["gnisId"])
    mainstem = df[df["gnisName"] == "South Platte River"]
    assert mainstem["TributaryToGnisId"].isna().all()          # level 0: leaves the state
    assert (mainstem["tributaryToLevel"] == 0).all()


def test_rest_rejects_truncated_page(tmp_path, fixtures_dir):
    doc = json.loads((fixtures_dir / "rest" / "waterdivision.json").read_text())
    doc["ResultCount"] = 8
    p = tmp_path / "waterdivision.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="incomplete page"):
        parsers.parse_rest(p, FIELDS["waterdivision"])


def test_rest_rejects_unrequested_fields(tmp_path, fixtures_dir):
    doc = json.loads((fixtures_dir / "rest" / "waterdivision.json").read_text())
    doc["ResultList"][0]["contactName"] = "x"                  # issue #93: never cache it
    p = tmp_path / "waterdivision.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="unrequested"):
        parsers.parse_rest(p, FIELDS["waterdivision"])


def test_dbf_water_districts(fixtures_dir):
    import zipfile
    with zipfile.ZipFile(fixtures_dir / "gis" / "Water_Districts.zip") as zf:
        fields, rows = parsers.read_dbf(zf.read("Water_Districts.dbf"))
    assert [f[0] for f in fields][:5] == ["OBJECTID", "DISTRICT", "DIVISION", "BASIN", "NAME"]
    assert len(rows) == 78 and isinstance(rows[0]["DISTRICT"], int)


def test_boundary_attributes_renamed_and_dated(fixtures_dir):
    df = parsers.parse_boundary(fixtures_dir / "gis" / "Designated_Basins.zip", "designated_basins")
    assert list(df.columns) == ["designatedBasinId", "designatedBasinName", "formationDate",
                                "amendedDate"]
    row = df.set_index("designatedBasinId").loc[1]
    assert row["designatedBasinName"] == "Northern High Plains"
    assert row["formationDate"] == "1966-05-13" and row["amendedDate"] == "1967-09-15"


def test_boundary_crs(fixtures_dir):
    from dwr_reference import clean
    wkt = parsers.read_prj(fixtures_dir / "gis" / "DIV3CO.zip")
    assert clean.crs_name(wkt) == "NAD_1983_UTM_Zone_13N"


def test_text_line_breaks_normalized_to_lf(fixtures_dir):
    df = parsers.parse_rest(fixtures_dir / "rest" / "divrectypes.json", ["divRecType", "divRecTypeLong"])
    text = "".join(df["divRecTypeLong"])
    assert "\r" not in text and "\n" in text
