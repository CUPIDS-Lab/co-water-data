from pathlib import Path

import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point every data path at a temporary tree so a test never touches data/."""
    from dwr_telemetry import config

    data = tmp_path / "data"
    paths = {"DATA": data, "ORIGINAL": data / "original", "PROCESSED": data / "processed",
             "AUDIT": data / "audit", "REST_DIR": data / "original" / "dwr_rest",
             "MANIFEST": data / "original" / "manifest.json",
             "PROVENANCE_CSV": data / "processed" / "provenance.csv",
             "HOURLY_DIR": data / "original" / "dwr_rest" / "hourly",
             "HOURLY_MANIFEST": data / "original" / "dwr_rest" / "hourly" / "manifest.json"}
    for name, path in paths.items():
        monkeypatch.setattr(config, name, path)
    monkeypatch.delenv("CDSS_API_KEY", raising=False)
    monkeypatch.setattr(config, "RATE_LIMIT_SECONDS", 0)
    return paths


@pytest.fixture
def demo_frames(sandbox):
    """Run the offline demo once and return the processed tables."""
    from dwr_telemetry import clean, pipeline, schema

    assert pipeline.run(mode="demo", fresh=True, log=lambda *_: None) == pipeline.EX_OK
    return {t: clean.read_table(t) for t in schema.TABLES
            if (sandbox["PROCESSED"] / f"{t}.csv").exists()}


@pytest.fixture
def demo_processed(demo_frames) -> pd.DataFrame:
    """The published stations table (the personal-information template's fixture)."""
    return demo_frames["stations"]
