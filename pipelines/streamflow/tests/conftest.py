from pathlib import Path

import pytest

from streamflow import config


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A pipeline run in a temporary data tree (the real seed and fixtures)."""
    data = tmp_path / "data"
    for name, sub in (("ORIGINAL", "original"), ("PROCESSED", "processed"), ("AUDIT", "audit")):
        (data / sub).mkdir(parents=True)
        monkeypatch.setattr(config, name, data / sub)
    monkeypatch.setattr(config, "CANONICAL_CSV", data / "processed" / "streamflow.csv")
    monkeypatch.setattr(config, "PROVENANCE_CSV", data / "processed" / "provenance.csv")
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)            # docs/variables.csv
    (tmp_path / "tests").symlink_to(Path(__file__).parent)          # the demo fixture
    return data
