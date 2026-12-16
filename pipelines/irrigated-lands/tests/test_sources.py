"""The sources registry: ten zips on the DNR file server, person-free columns."""
import pytest
from co_pipeline_core import personal_info

from irrigated_lands import sources


def test_ten_archives_nine_extracted():
    arts = {a.name: a for a in sources.discover()}
    assert set(arts) == {"div1", "div2", "div3", "republican", "republican_shapefiles",
                         "div4", "div5", "div6", "div7", "dist47"}
    assert [n for n, a in arts.items() if not a.extract] == ["republican_shapefiles"]
    assert all(a.url.startswith("https://dnrftp.state.co.us/CDSS/GIS/") for a in arts.values())


def test_divisions_4_to_7_and_district_47_use_the_fgb_file_names():
    # #161: the file server names these <area>_Irrigated_Lands_FGB.zip, not _gdb.zip
    arts = {a.name: a for a in sources.discover()}
    for name, area in (("div4", "Div4"), ("div5", "Div5"), ("div6", "Div6"),
                       ("div7", "Div7"), ("dist47", "Dist47")):
        assert arts[name].url == (
            f"https://dnrftp.state.co.us/CDSS/GIS/{area}_Irrigated_Lands_FGB.zip")
    # the Republican geodatabase the CDSS Division 1 page links since 2026 (2010-2025)
    assert arts["republican"].file == "Republican_Irrigated_FGB.zip"
    assert arts["republican_shapefiles"].file == "Republican_Shapefiles.zip"


def test_a_name_column_cannot_be_configured():
    # PARCEL_ID is an authoritative ID and no longer dropped (#103); a parcel's name is.
    cfg = {"gis": {"base_url": "https://example.invalid", "license": "x", "layer_pattern": ".",
                   "columns": ["ACRES", "PARCEL_NAME"], "archives": {}}}
    with pytest.raises(personal_info.PersonalInfoError):
        sources.columns(cfg)
    cfg["gis"]["columns"] = ["ACRES", "WELL_NAME"]
    with pytest.raises(personal_info.PersonalInfoError):
        sources.columns(cfg)
