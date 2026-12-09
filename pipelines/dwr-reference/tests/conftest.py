from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point every data path at a temporary tree so a test never touches data/."""
    from dwr_reference import config

    data = tmp_path / "data"
    paths = {"DATA": data, "ORIGINAL": data / "original", "PROCESSED": data / "processed",
             "AUDIT": data / "audit", "REST_DIR": data / "original" / "dwr_rest",
             "GIS_DIR": data / "original" / "dwr_gis",
             "MANIFEST": data / "original" / "manifest.json",
             "PROVENANCE_CSV": data / "processed" / "provenance.csv"}
    for name, path in paths.items():
        monkeypatch.setattr(config, name, path)
    return paths
