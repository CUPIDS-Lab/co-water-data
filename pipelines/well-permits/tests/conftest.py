from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point the pipeline's data/ tree at a temp dir so tests never touch the repo's."""
    from well_permits import config

    data = tmp_path / "data"
    for name, sub in (("ORIGINAL", "original"), ("PROCESSED", "processed"), ("AUDIT", "audit")):
        (data / sub).mkdir(parents=True)
        monkeypatch.setattr(config, name, data / sub)
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    for name, fname in (("PERMITS_CSV", "well-permits.csv"),
                        ("FINAL_PERMITS_CSV", "final-permits.csv"),
                        ("ACTIONS_CSV", "permit-actions.csv"),
                        ("PROVENANCE_CSV", "provenance.csv")):
        monkeypatch.setattr(config, name, data / "processed" / fname)
    return data
