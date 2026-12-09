"""The committed lookups in data/lookups/: complete, checksummed, consistent."""
import pandas as pd
import pytest
from co_pipeline_core.provenance import sha256_file

from dwr_reference import audit, config, lookups, schema


@pytest.fixture(scope="module")
def manifest():
    return pd.read_csv(config.LOOKUPS / "manifest.csv", dtype=str, keep_default_na=False)


def test_every_table_committed_with_provenance(manifest):
    assert list(manifest["table"]) == schema.ALL_TABLES
    assert (manifest["source_url"].str.startswith("https://")).all()
    assert (manifest["retrieved_at"] != "").all() and (manifest["raw_sha256"].str.len() == 64).all()


def test_committed_csv_matches_its_checksum_and_row_count(manifest):
    for row in manifest.to_dict("records"):
        path = config.LOOKUPS / f"{row['table']}.csv"
        assert sha256_file(path) == row["csv_sha256"], f"{path.name} edited by hand? regenerate it"
        assert len(pd.read_csv(path, dtype=str)) == int(row["rows"])


def test_live_counts_recorded():
    """Verified live on 2026-12-09: 7 divisions, 78 districts, 64 counties + UNKNOWN."""
    assert len(lookups.load("waterdivision")) == 7
    assert len(lookups.load("waterdistrict")) == 78
    assert len(lookups.load("county")) == 65
    assert len(lookups.load("stream_network")) == 6923


def test_committed_tables_validate_and_join():
    frames = {t: lookups.load(t) for t in schema.ALL_TABLES}
    for t, df in frames.items():
        schema.validate(t, df)
    assert all(c["ok"] for c in audit.integrity(frames))
    recon = {r["check"]: r for r in audit.reconcile_boundaries(frames)}
    assert recon["water divisions (division)"]["ok"]
    assert recon["water districts (division, waterDistrict)"]["ok"]


def test_boundary_zips_have_checksums_not_bytes_in_git(manifest):
    gis = manifest[manifest["source"] == "dwr_gis"]
    assert len(gis) == 4 and (gis["crs"] == "NAD_1983_UTM_Zone_13N").all()
    assert not list(config.LOOKUPS.glob("*.zip"))
