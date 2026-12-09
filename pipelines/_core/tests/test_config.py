"""Tests for the shared config helpers."""
import json

from co_pipeline_core import config as core


def test_user_agent(monkeypatch):
    monkeypatch.delenv("CO_WATER_CONTACT", raising=False)
    ua = core.user_agent("snowpack")
    assert ua == ("co-water-data/snowpack (CUPIDS Lab; "
                  "https://github.com/CUPIDS-Lab/co-water-data)")
    assert "@" not in ua  # no personal address is hard-coded


def test_user_agent_contact_from_env(monkeypatch):
    monkeypatch.setenv("CO_WATER_CONTACT", "data-team@example.org")
    ua = core.user_agent("streamflow")
    assert ua == ("co-water-data/streamflow (CUPIDS Lab; "
                  "https://github.com/CUPIDS-Lab/co-water-data; data-team@example.org)")


def test_read_sources_yaml(tmp_path):
    y = tmp_path / "sources.yaml"
    y.write_text("a:\n  base_url: http://x\n")
    assert core.read_sources_yaml(y) == {"a": {"base_url": "http://x"}}


def test_load_cdss_api_key_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CDSS_API_KEY", "from-env")
    assert core.load_cdss_api_key(tmp_path) == "from-env"


def test_load_cdss_api_key_from_file(monkeypatch, tmp_path):
    monkeypatch.delenv("CDSS_API_KEY", raising=False)
    (tmp_path / "dwr_api.json").write_text(json.dumps({"CDSS_API_KEY": "from-file"}))
    assert core.load_cdss_api_key(tmp_path) == "from-file"


def test_load_cdss_api_key_absent(monkeypatch, tmp_path):
    monkeypatch.delenv("CDSS_API_KEY", raising=False)
    assert core.load_cdss_api_key(tmp_path) == ""
