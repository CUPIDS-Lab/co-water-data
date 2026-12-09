"""#128: a partial live retrieval must not look green. The circuit breaker's skip
list and failed series make the run exit 4 and are reported in summary-latest.md."""
import json
from pathlib import Path

import pytest

from streamflow import config, fetch, pipeline


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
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


def _fake_fetch(errors):
    def fetch_all(**_):
        pipeline._seed_demo()                                  # one real USGS fixture
        (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors))
        return []
    return fetch_all


SKIPPED = [{"source": "dwr_cdss", "url": "https://dwr.state.co.us/x", "error": "RateLimited: HTTP 403"},
           {"source": "dwr_cdss", "url": None,
            "error": "skipped_after_throttle: 2 artifact(s) not requested ...",
            "skipped": ["CLARIVCO", "CLASRKCO"]}]


def test_partial_retrieval_exits_4_and_says_so(sandbox, monkeypatch):
    monkeypatch.setattr(fetch, "fetch_all", _fake_fetch(SKIPPED))
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_PARTIAL
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "Incomplete retrieval" in summary and "| dwr_cdss | 1 | 2 |" in summary
    assert pipeline.fetch_gaps() == {"dwr_cdss": {"failed": 1, "skipped": 2}}


def test_complete_retrieval_exits_0(sandbox, monkeypatch):
    monkeypatch.setattr(fetch, "fetch_all", _fake_fetch([]))
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_OK
    assert "Incomplete" not in (sandbox / "audit" / "summary-latest.md").read_text()
