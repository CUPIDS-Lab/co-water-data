"""The fetch circuit breaker (#155): a spent DWR daily limit stops the run's requests."""
import json

import pytest
from co_pipeline_core import fetch as corefetch

from groundwater import config, fetch, sources


def _arts(n):
    return sources.discover_history("2026-12-10", list(range(1, n + 1)), [])


@pytest.fixture
def fake_get(monkeypatch):
    """Replace the network call: wells in ``throttled`` raise ``RateLimited``, the rest
    answer one page. Records every well id asked for."""
    asked: list[int] = []
    throttled: set[int] = set()

    def _get(sess, url):
        well = int(url.split("wellId=")[1].split("&")[0])
        asked.append(well)
        if well in throttled:
            raise corefetch.RateLimited("HTTP 403")
        return {"PageCount": 1, "ResultList": [{"wellId": well}]}

    monkeypatch.setattr(fetch, "_get_json", _get)
    monkeypatch.setattr(config, "MAX_CONSECUTIVE_THROTTLES", 3)
    return asked, throttled


def test_breaker_skips_the_rest_after_consecutive_throttles(sandbox, fake_get):
    asked, throttled = fake_get
    throttled.update(range(4, 11))           # the limit is spent from well 4 on
    saved = fetch.fetch_all(_arts(10), sess=object(), log=lambda *_: None)

    assert asked == [1, 2, 3, 4, 5, 6]       # three throttles, then nothing more
    assert len(saved) == 3
    errors = json.loads((config.AUDIT / "fetch_errors.json").read_text())
    assert [e["error"].split(":")[0] for e in errors] == ["RateLimited"] * 3 + [
        "skipped_after_throttle"]
    assert errors[-1]["skipped"] == [f"levels/well{w}" for w in range(7, 11)]
    assert "--no-fresh" in errors[-1]["error"]


def test_breaker_counts_only_consecutive_throttles(sandbox, fake_get):
    asked, throttled = fake_get
    throttled.update({2, 3, 5, 6})           # never three in a row
    saved = fetch.fetch_all(_arts(8), sess=object(), log=lambda *_: None)

    assert asked == list(range(1, 9))
    assert len(saved) == 4
    errors = json.loads((config.AUDIT / "fetch_errors.json").read_text())
    assert not any(e["error"].startswith("skipped_after_throttle") for e in errors)


def test_resume_does_not_ask_for_saved_wells(sandbox, fake_get):
    asked, throttled = fake_get
    throttled.update(range(3, 11))
    fetch.fetch_all(_arts(6), sess=object(), log=lambda *_: None)
    asked.clear()
    throttled.clear()                         # the limit has reset
    fetch.fetch_all(_arts(6), sess=object(), log=lambda *_: None)
    assert asked == [3, 4, 5, 6]


def test_http_403_without_the_retry_wrapper_counts_as_a_throttle():
    class Resp:
        status_code = 403

    err = Exception("403")
    err.response = Resp()
    assert fetch.is_throttle(err)
    assert fetch.is_throttle(corefetch.RateLimited("HTTP 429"))
    assert not fetch.is_throttle(RuntimeError("DWR error: bad wellId"))
