"""The shared loader for the DWR reference lookups (issue #94)."""
import pytest

from co_pipeline_core import reference


@pytest.fixture
def committed():
    if not (reference.DEFAULT_LOOKUPS / "manifest.csv").exists():
        pytest.skip("pipelines/dwr-reference/data/lookups not in this checkout")


def test_load_types_codes_and_keeps_leading_zeros(committed):
    wd = reference.load("waterdistrict")
    assert str(wd["division"].dtype) == "Int64" and len(wd) == 78
    net = reference.load("stream_network")
    assert net["gnisId"].str.len().eq(8).all()          # 00010001, not 10001
    assert net["TributaryToGnisId"].isna().any()        # mainstems: blank -> missing
    assert "waterdivision" in reference.available()


def test_unknown_table_names_what_exists(committed):
    with pytest.raises(FileNotFoundError, match="waterdivision"):
        reference.load("no_such_table")


def test_lookups_dir_override(tmp_path, monkeypatch):
    (tmp_path / "waterdivision.csv").write_text("division,divisionName\n1,South Platte\n")
    monkeypatch.setenv("DWR_REFERENCE_LOOKUPS", str(tmp_path))
    df = reference.load("waterdivision")
    assert df.loc[0, "division"] == 1 and df.loc[0, "divisionName"] == "South Platte"


@pytest.mark.parametrize("wdid,district", [("0203358", 2), ("0203358B", 2), ("8003405", 80),
                                           ("CHERESCO", None), ("70RRESCO", None), ("", None)])
def test_water_district_of_wdid(wdid, district):
    assert reference.water_district_of_wdid(wdid) == district
