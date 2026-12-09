"""Shared fixtures. Everything here is synthetic: no article text, no real people."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cejcorpus import config, storage

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def example_cfg() -> config.Config:
    """The committed template: the ingest gate is closed."""
    return config.load(config.CONFIG_EXAMPLE_PATH, env_path=config.ENV_EXAMPLE_PATH,
                       use_environ=False)


@pytest.fixture
def cleared_cfg() -> config.Config:
    """A hypothetical config with every blocking issue cleared and every secret set."""
    secrets = {k: "dummy" for keys in config.REQUIRED_SECRETS.values() for k in keys}
    return config.Config(settings={"governance": {"cleared_issues": list(config.BLOCKING_ISSUES)}},
                         secrets=secrets)


@pytest.fixture
def db():
    conn = storage.connect_sqlite(path=":memory:")
    storage.ensure_schema(conn)
    yield conn
    conn.close()


@pytest.fixture
def synthetic_catalog() -> dict:
    return json.loads((FIXTURES / "synthetic_catalog.json").read_text())
