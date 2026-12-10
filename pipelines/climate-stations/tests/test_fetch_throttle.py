"""The fetch circuit breaker (#239): a spent DWR daily limit stops the run's requests,
and a run with skipped requests exits 4 (partial retrieval). Offline: the network
call is replaced."""
import importlib
import json
from pathlib import Path

import pytest
from co_pipeline_core import fetch as corefetch

from climate_stations import config, fetch, pipeline

SITES = {"13778", "10154", "1886"}           # three seed stations
TYPES = {"Precip", "MaxTemp"}                 # → six (station, measType) requests


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A run in a temporary data tree (the real seed lookups and fixtures)."""
    data = tmp_path / "data"
    for name, sub in (("ORIGINAL", "original"), ("PROCESSED", "processed"), ("AUDIT", "audit")):
        (data / sub).mkdir(parents=True)
        monkeypatch.setattr(config, name, data / sub)
    monkeypatch.setattr(config, "CANONICAL_CSV", data / "processed" / "climate-stations.csv")
    monkeypatch.setattr(config, "PROVENANCE_CSV", data / "processed" / "provenance.csv")
    monkeypatch.setattr(config, "STATIONS_PROCESSED_CSV", data / "processed" / "stations.csv")
    monkeypatch.setattr(config, "MANIFEST", data / "original" / "manifest.json")
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)            # docs/variables.csv
    (tmp_path / "tests").symlink_to(Path(__file__).parent)          # the demo fixture
    return data


@pytest.fixture
def fake_fetch(sandbox, monkeypatch):
    """Replace the network call: requests whose (site, measType) is in ``throttled``
    raise ``RateLimited``, the rest report no data. Records every request made."""
    asked: list[str] = []
    throttled: set[str] = set()

    def _fetch(sess, art, *, force=False):
        key = f"{art.metadata['site_id']}/{art.metadata['meas_type']}"
        asked.append(key)
        if key in throttled:
            raise corefetch.RateLimited("HTTP 403")
        # otherwise falls through to None: a 404, no data, not an error

    monkeypatch.setattr(fetch, "fetch_artifact", _fetch)
    monkeypatch.setattr(fetch, "_session", lambda: None)            # no HTTP cache file
    monkeypatch.setattr(config, "MAX_CONSECUTIVE_THROTTLES", 2)
    return asked, throttled


def _plan():
    src = config.get_sources()["cdss_climate"]
    return [f"{a.metadata['site_id']}/{a.metadata['meas_type']}"
            for a in src.discover(sites=SITES, meas_types=TYPES)]


def _errors(sandbox):
    return json.loads((sandbox / "audit" / "fetch_errors.json").read_text())


def test_breaker_skips_the_rest_after_consecutive_throttles(sandbox, fake_fetch):
    asked, throttled = fake_fetch
    plan = _plan()
    assert len(plan) == 6
    throttled.update(plan[1:])                  # the limit is spent from the second request
    fetch.fetch_all(sites=SITES, meas_types=TYPES, progress=False)

    assert asked == plan[:3]                     # one ok, two throttles, then nothing more
    errors = _errors(sandbox)
    assert [e["error"].split(":")[0] for e in errors] == ["RateLimited"] * 2 + [
        "skipped_after_throttle"]
    skip = errors[-1]
    assert skip["source"] == "cdss_climate" and skip["url"] is None
    assert skip["skipped"] == plan[3:]
    assert skip["error"].startswith("skipped_after_throttle: 3 artifact(s) not requested "
                                    "after 2 consecutive throttled requests")
    assert "--no-fresh" in skip["error"]


def test_breaker_counts_only_consecutive_throttles(sandbox, fake_fetch):
    asked, throttled = fake_fetch
    plan = _plan()
    throttled.update({plan[0], plan[2], plan[4]})   # never two in a row
    fetch.fetch_all(sites=SITES, meas_types=TYPES, progress=False)

    assert asked == plan
    assert not any(corefetch.is_skip_entry(e) for e in _errors(sandbox))


def test_max_throttled_reads_climate_max_throttled(monkeypatch):
    monkeypatch.delenv("CLIMATE_MAX_THROTTLED", raising=False)
    try:
        assert importlib.reload(config).MAX_CONSECUTIVE_THROTTLES == 3
        monkeypatch.setenv("CLIMATE_MAX_THROTTLED", "7")
        assert importlib.reload(config).MAX_CONSECUTIVE_THROTTLES == 7
    finally:
        monkeypatch.delenv("CLIMATE_MAX_THROTTLED", raising=False)
        importlib.reload(config)


def _fake_fetch_all(errors):
    def fetch_all(**_):
        pipeline._seed_demo()                           # one real fixture station
        (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors))
        return []
    return fetch_all


def test_skipped_requests_exit_4_and_say_so(sandbox, monkeypatch):
    errors = [{"source": "cdss_climate", "url": "https://dwr.state.co.us/x",
               "error": "RateLimited: HTTP 403"},
              {"source": "cdss_climate", "url": None,
               "error": "skipped_after_throttle: 2 artifact(s) not requested ...",
               "skipped": ["13778/MaxTemp", "10154/Precip"]}]
    monkeypatch.setattr(fetch, "fetch_all", _fake_fetch_all(errors))
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_PARTIAL == 4
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "Incomplete retrieval" in summary and "| cdss_climate | 1 | 2 |" in summary
    assert pipeline.fetch_gaps() == {"cdss_climate": {"failed": 1, "skipped": 2}}


def test_failures_without_skips_are_reported_but_exit_0(sandbox, monkeypatch):
    errors = [{"source": "cdss_climate", "url": "https://dwr.state.co.us/x",
               "error": "HTTPError: 500 Server Error"}]
    monkeypatch.setattr(fetch, "fetch_all", _fake_fetch_all(errors))
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_OK
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "| cdss_climate | 1 | 0 |" in summary


def test_complete_retrieval_exits_0(sandbox, monkeypatch):
    monkeypatch.setattr(fetch, "fetch_all", _fake_fetch_all([]))
    assert pipeline.run(mode="live", log=lambda *_: None) == pipeline.EX_OK
    assert "Incomplete" not in (sandbox / "audit" / "summary-latest.md").read_text()
