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
    from irrigated_lands import config

    data = tmp_path / "data"
    paths = {"DATA": data, "ORIGINAL": data / "original", "PROCESSED": data / "processed",
             "AUDIT": data / "audit", "PARCELS_DIR": data / "original" / "parcels",
             "MANIFEST": data / "original" / "manifest.json",
             "PROVENANCE_CSV": data / "processed" / "provenance.csv",
             "SNAPSHOTS": data / "processed" / "snapshots",
             "PARCEL_USES_DIR": data / "original" / "parcel_uses",
             "PARCEL_USES_MANIFEST": data / "original" / "parcel_uses" / "manifest.json"}
    for name, path in paths.items():
        monkeypatch.setattr(config, name, path)
    return paths


@pytest.fixture
def demo_frames(sandbox) -> dict[str, pd.DataFrame]:
    """Run the offline demo and load the processed tables as text."""
    from irrigated_lands import config, pipeline, schema

    assert pipeline.run(mode="demo", fresh=True, log=lambda *_: None) == pipeline.EX_OK
    return {t: pd.read_csv(config.PROCESSED / f"{t}.csv", dtype=str, keep_default_na=False)
            for t in schema.TABLES}
