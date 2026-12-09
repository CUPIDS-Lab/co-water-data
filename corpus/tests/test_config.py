import re
from datetime import UTC, datetime

import pytest

from cejcorpus import config


def test_example_config_loads_with_gate_closed(example_cfg):
    assert example_cfg.get("governance.cleared_issues") == []
    assert example_cfg.get("detection.llm_precision_threshold") == 0.90
    assert example_cfg.get("reliability.alpha_threshold") == 0.80
    assert not config.ingest_cleared(example_cfg)
    assert example_cfg.secrets == {}          # the .env template carries no values


def test_missing_config_file_names_the_template(tmp_path):
    with pytest.raises(FileNotFoundError, match="config.example.yaml"):
        config.load(tmp_path / "config.yaml")


def test_env_file_and_environ_override(tmp_path, monkeypatch):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("llm:\n  model: example-model\n")
    env_path = tmp_path / ".env"
    env_path.write_text("R2_BUCKET=from-file\nMEDIACLOUD_API_KEY=\n")
    monkeypatch.setenv("R2_BUCKET", "from-environ")
    cfg = config.load(cfg_path, env_path=env_path)
    assert cfg.secrets["R2_BUCKET"] == "from-environ"
    assert "MEDIACLOUD_API_KEY" not in cfg.secrets
    assert config.load(cfg_path, env_path=env_path, use_environ=False).secrets["R2_BUCKET"] \
        == "from-file"


def test_require_names_every_missing_key(example_cfg):
    with pytest.raises(config.MissingConfigError) as err:
        config.require(example_cfg, ["R2_BUCKET", "MEDIACLOUD_API_KEY", "llm.model", "window.start"])
    msg = str(err.value)
    assert "R2_BUCKET" in msg and "MEDIACLOUD_API_KEY" in msg and "llm.model" in msg
    assert "window.start" not in msg and "M1" in msg


def test_require_stage(cleared_cfg, example_cfg):
    config.require_stage(cleared_cfg, "storage")
    with pytest.raises(config.MissingConfigError, match="LLM_BASE_URL"):
        config.require_stage(example_cfg, "detect")


def test_new_run_id_format_and_uniqueness():
    when = datetime(2026, 12, 9, 15, 4, 5, tzinfo=UTC)
    rid = config.new_run_id(when)
    assert re.fullmatch(r"corpus-20261209T150405Z-[0-9a-f]{6}", rid)
    assert len({config.new_run_id() for _ in range(50)}) == 50


def test_ingest_gate_requires_every_blocking_issue(example_cfg, cleared_cfg):
    with pytest.raises(config.IngestBlockedError) as err:
        config.ingest_gate(example_cfg, "retrieve.test")
    for n in config.BLOCKING_ISSUES:
        assert f"#{n}" in str(err.value)
    partial = config.Config(settings={"governance": {"cleared_issues": [32, 33]}})
    with pytest.raises(config.IngestBlockedError, match="#34"):
        config.ingest_gate(partial, "retrieve.test")
    with pytest.raises(config.IngestBlockedError):
        config.ingest_gate(None, "retrieve.test")
    config.ingest_gate(cleared_cfg, "retrieve.test")   # no raise


def test_blocking_issues_cover_the_roadmap_items():
    assert set(range(32, 37)) | {83} == set(config.BLOCKING_ISSUES)


def test_catalog_path_points_at_the_planning_catalog():
    assert config.CATALOG_PATH.exists()
    assert config.CATALOG_PATH.parent.name == "planning"
