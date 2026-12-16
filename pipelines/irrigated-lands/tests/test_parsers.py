"""The geodatabase reader: finds the .gdb, reads only irrigated-lands layers and only
the configured columns. Fixtures are trimmed real layers (attributes only; free-text
fields blanked; the parcel ids are DWR's, restored from the live zips on 2026-12-09)."""
from irrigated_lands import parsers, sources

PATTERN = sources.layer_pattern()
COLS = sources.columns()


def test_finds_a_root_or_nested_gdb(fixtures_dir):
    assert parsers.find_gdb(fixtures_dir / "gis" / "Div1_Irrigated_Lands_gdb.zip") == "SPDSS.gdb"
    assert (parsers.find_gdb(fixtures_dir / "gis" / "Div2_Irrigated_Lands_gdb.zip")
            == "Div2_Irrigated_Lands_FGB/ARKDSS.gdb")


def test_reads_the_divisions_4_to_7_file_geodatabases(fixtures_dir):
    # #161: the "FGB" zips hold an ESRI file geodatabase at the root, read by the same branch
    z5 = fixtures_dir / "gis" / "Div5_Irrigated_Lands_FGB.zip"
    z47 = fixtures_dir / "gis" / "Dist47_Irrigated_Lands_FGB.zip"
    assert parsers.find_gdb(z5) == "CRDSS.gdb"
    assert parsers.find_gdb(z47) == "Dist47_Irrigated_Lands.gdb"
    assert parsers.irrig_layers(z47, PATTERN) == [("Dist47_Irrig_1952", 1952),
                                                  ("Dist47_Irrig_2020", 2020)]
    df = parsers.read_archive(z5, COLS, PATTERN)
    assert list(df.columns) == ["layer", "layer_year", *COLS]
    # Division 5's 2023 layer: 227 parcels carry CAL_YEAR 0 upstream (two in the fixture)
    late = df[df["layer"] == "Div5_Irrig_2023"]
    assert late["CAL_YEAR"].tolist() == [0, 0] and set(late["layer_year"]) == {2023}
    assert df["PARCEL_ID"].tolist()[:3] == [57200046, 57205116, 57209800]
    assert parsers.personal_fields(z47) == {"COMMENTS": ["Dist47_Irrig_1952",
                                                         "Dist47_Irrig_2020"]}


def test_reads_only_irrigated_lands_layers(fixtures_dir):
    z = fixtures_dir / "gis" / "Republican_Irrigated_FGB.zip"
    assert "Repub_Ditches_2020" in parsers.layer_fields(z)
    assert parsers.irrig_layers(z, PATTERN) == [("Repub_Irrig_2020", 2020)]
    df = parsers.read_archive(z, COLS, PATTERN)
    assert list(df.columns) == ["layer", "layer_year", *COLS]
    assert len(df) == 8 and set(df["layer"]) == {"Repub_Irrig_2020"}


def test_parcel_ids_are_read_as_published(fixtures_dir):
    # Maintainer decision 2026-12-09 (#103): DWR's parcel ids are published as-is.
    z = fixtures_dir / "gis" / "Div1_Irrigated_Lands_gdb.zip"
    df = parsers.read_archive(z, COLS, PATTERN).set_index("layer")
    assert df.loc["Div1_Irrig_1956", "PARCEL_ID"].tolist()[:2] == [10800001, 10800002]
    assert df.loc["Div1_Irrig_2020", "MASTER_ID"].tolist()[-1] == 100
    # free text is a rule-2 column (#142): reported as unread, never read
    assert parsers.personal_fields(z) == {"COMMENTS": ["Div1_Irrig_1956", "Div1_Irrig_2020"]}
