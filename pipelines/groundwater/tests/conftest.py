from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point the pipeline's data/ tree at a temp dir so tests never touch the repo's."""
    from groundwater import config

    data = tmp_path / "data"
    for name, sub in (("ORIGINAL", "original"), ("PROCESSED", "processed"), ("AUDIT", "audit")):
        (data / sub).mkdir(parents=True)
        monkeypatch.setattr(config, name, data / sub)
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    for name, fname in (("WELLS_CSV", "wells.csv"), ("LEVELS_CSV", "water-levels.csv"),
                        ("LOG_WELLS_CSV", "geophysical-log-wells.csv"),
                        ("PICKS_CSV", "geophysical-log-picks.csv"),
                        ("USGS_XWALK_CSV", "usgs-crosswalk.csv"),
                        ("PROVENANCE_CSV", "provenance.csv")):
        monkeypatch.setattr(config, name, data / "processed" / fname)
    return data
