import json
from pathlib import Path

import pytest

from water_rights import config


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def net_payload(fixtures_dir) -> dict:
    return json.loads((fixtures_dir / "netamount_sample.json").read_text())


@pytest.fixture
def tx_payload(fixtures_dir) -> dict:
    return json.loads((fixtures_dir / "transaction_sample.json").read_text())


@pytest.fixture
def tmp_data(tmp_path, monkeypatch) -> Path:
    """Point every data path at a temp tree so tests never touch data/."""
    data = tmp_path / "data"
    paths = {"DATA": data, "ORIGINAL": data / "original", "PROCESSED": data / "processed",
             "AUDIT": data / "audit"}
    for k, v in paths.items():
        v.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(config, k, v)
    for k, name in {"NET_AMOUNTS_CSV": "net-amounts.csv", "TRANSACTIONS_CSV": "transactions.csv",
                    "STRUCTURES_CSV": "structures.csv", "PROVENANCE_CSV": "provenance.csv"}.items():
        monkeypatch.setattr(config, k, data / "processed" / name)
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    return data
