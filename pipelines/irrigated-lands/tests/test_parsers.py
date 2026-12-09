"""The geodatabase reader: finds the .gdb, reads only irrigated-lands layers and only
the configured columns. Fixtures are trimmed real layers (attributes only; the
parcel ids and free-text fields zeroed or blanked)."""
from irrigated_lands import parsers, sources

PATTERN = sources.layer_pattern()
COLS = sources.columns()


def test_finds_a_root_or_nested_gdb(fixtures_dir):
    assert parsers.find_gdb(fixtures_dir / "gis" / "Div1_Irrigated_Lands_gdb.zip") == "SPDSS.gdb"
    assert (parsers.find_gdb(fixtures_dir / "gis" / "Div2_Irrigated_Lands_gdb.zip")
            == "Div2_Irrigated_Lands_FGB/ARKDSS.gdb")


def test_reads_only_irrigated_lands_layers(fixtures_dir):
    z = fixtures_dir / "gis" / "Republican_Irrigated_Lands_gdb.zip"
    assert "DitchtoParcel_2020" in parsers.layer_fields(z)
    assert parsers.irrig_layers(z, PATTERN) == [("Repub_Irrig_2020", 2020)]
    df = parsers.read_archive(z, COLS, PATTERN)
    assert list(df.columns) == ["layer", "layer_year", *COLS]
    assert len(df) == 8 and set(df["layer"]) == {"Repub_Irrig_2020"}


def test_parcel_ids_are_never_read_but_are_reported(fixtures_dir):
    z = fixtures_dir / "gis" / "Div1_Irrigated_Lands_gdb.zip"
    df = parsers.read_archive(z, COLS, PATTERN)
    assert not {"PARCEL_ID", "MASTER_ID"} & set(df.columns)
    found = parsers.personal_fields(z)
    assert set(found["PARCEL_ID"]) == {"Div1_Irrig_1956", "Div1_Irrig_2020"}
    assert "MASTER_ID" in found
