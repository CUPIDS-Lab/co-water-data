"""The sources registry: five zips on the DNR file server, person-free columns."""
import pytest
from co_pipeline_core import personal_info

from irrigated_lands import sources


def test_five_archives_four_extracted():
    arts = {a.name: a for a in sources.discover()}
    assert set(arts) == {"div1", "div2", "div3", "republican", "republican_shapefiles"}
    assert [n for n, a in arts.items() if not a.extract] == ["republican_shapefiles"]
    assert all(a.url.startswith("https://dnrftp.state.co.us/CDSS/GIS/") for a in arts.values())


def test_a_name_column_cannot_be_configured():
    # PARCEL_ID is an authoritative ID and no longer dropped (#103); a parcel's name is.
    cfg = {"gis": {"base_url": "https://example.invalid", "license": "x", "layer_pattern": ".",
                   "columns": ["ACRES", "PARCEL_NAME"], "archives": {}}}
    with pytest.raises(personal_info.PersonalInfoError):
        sources.columns(cfg)
    cfg["gis"]["columns"] = ["ACRES", "WELL_NAME"]
    with pytest.raises(personal_info.PersonalInfoError):
        sources.columns(cfg)
