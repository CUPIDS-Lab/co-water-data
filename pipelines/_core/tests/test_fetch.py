"""Tests for the shared fetch plumbing."""
from co_pipeline_core import fetch as core


class _Resp:
    def __init__(self, status):
        self.status_code = status


class _Sess:
    def __init__(self, status):
        self._status = status
        self.calls = 0

    def get(self, url, timeout=None):
        self.calls += 1
        return _Resp(self._status)


def test_get_with_retry_passes_through_non_retry_status():
    s = _Sess(404)
    r = core.get_with_retry(s, "http://x", max_retries=3, timeout=5, retry_codes=(429, 503))
    assert r.status_code == 404 and s.calls == 1   # 404 not in retry_codes → no retry


def test_get_with_retry_retries_then_reraises_on_retry_code():
    s = _Sess(503)
    try:
        core.get_with_retry(s, "http://x", max_retries=3, timeout=5, retry_codes=(429, 503))
        assert False, "expected RateLimited"
    except core.RateLimited:
        assert s.calls == 3   # retried up to max_retries


def test_make_emitter_silent_and_callable():
    assert core.make_emitter(False, lambda ev: "x")({"phase": "start"}) is None
    seen = []
    emit = core.make_emitter(lambda ev: seen.append(ev), lambda ev: "x")
    emit({"phase": "tick"})
    assert seen == [{"phase": "tick"}]


def test_make_emitter_throttled_uses_render(capsys):
    emit = core.make_emitter(True, lambda ev: f"RENDERED {ev['phase']}")
    emit({"phase": "start"})
    out = capsys.readouterr().out
    assert "RENDERED start" in out


def _prepared(sess, url):
    import requests
    return sess.prepare_request(requests.Request("GET", url))


def test_make_session_sends_cdss_key_as_token_header_only_to_cdss(tmp_path):
    s = core.make_session(tmp_path, "test-agent", cdss_api_key="k-123")
    cdss = _prepared(s, f"https://{core.CDSS_HOST}/Rest/GET/api/v2/structures?format=json")
    assert cdss.headers.get("Token") == "k-123"
    assert "k-123" not in cdss.url and "apiKey" not in cdss.url
    usgs = _prepared(s, "https://waterservices.usgs.gov/nwis/dv/?format=json")
    assert "Token" not in usgs.headers


def test_make_session_without_key_sends_no_token(tmp_path):
    s = core.make_session(tmp_path, "test-agent")
    p = _prepared(s, f"https://{core.CDSS_HOST}/Rest/GET/api/v2/structures")
    assert "Token" not in p.headers


def test_make_session_drops_token_on_off_host_redirect(tmp_path):
    s = core.make_session(tmp_path, "test-agent", cdss_api_key="k-123")
    first = _prepared(s, f"https://{core.CDSS_HOST}/Rest/GET/api/v2/structures")
    nxt = first.copy()                     # resolve_redirects copies the headers...
    nxt.url = "https://elsewhere.example/landing"   # ...then points at the new host

    class _Redirect:
        request = first

    s.rebuild_auth(nxt, _Redirect())
    assert first.headers.get("Token") == "k-123" and "Token" not in nxt.headers


def test_make_session_keeps_credentials_out_of_cache_keys(tmp_path):
    s = core.make_session(tmp_path, "test-agent", cdss_api_key="k-123")
    ignored = set(s.settings.ignored_parameters)
    assert {"Token", "ApiKey", "apiKey"} <= ignored


# ── the daily-limit circuit breaker (#239) ───────────────────────────────────

def _http_error(status):
    err = Exception(f"HTTP {status}")
    err.response = _Resp(status)
    return err


def test_is_throttle_on_rate_limited_and_403_429_only():
    assert core.is_throttle(core.RateLimited("HTTP 403"))
    assert core.is_throttle(_http_error(403)) and core.is_throttle(_http_error(429))
    assert not core.is_throttle(_http_error(500))
    assert not core.is_throttle(RuntimeError("DWR error: bad wellId"))


def test_breaker_trips_after_limit_consecutive_throttles():
    b = core.ThrottleBreaker(3)
    assert b.record(core.RateLimited("HTTP 403")) and b.record(_http_error(429))
    assert not b.tripped
    b.record(core.RateLimited("HTTP 403"))
    assert b.tripped and b.count == 3


def test_breaker_resets_on_success_or_other_error():
    b = core.ThrottleBreaker(2)
    b.record(core.RateLimited("HTTP 403"))
    assert b.record(None) is False and b.count == 0          # a success (or a 404 no-data)
    b.record(core.RateLimited("HTTP 403"))
    assert b.record(_http_error(500)) is False and b.count == 0   # a non-throttle failure
    assert not b.tripped


def test_breaker_default_limit_is_three():
    assert core.ThrottleBreaker().limit == core.DEFAULT_MAX_THROTTLED == 3


def test_skip_entry_shape():
    b = core.ThrottleBreaker(2)
    b.record(core.RateLimited("HTTP 403"))
    b.record(core.RateLimited("HTTP 403"))
    e = b.skip_entry("dwr_cdss", ["A", "B", "C"], advice="re-run with --no-fresh")
    assert list(e) == ["source", "url", "error", "skipped", "at"]
    assert e["source"] == "dwr_cdss" and e["url"] is None and e["skipped"] == ["A", "B", "C"]
    assert e["error"] == ("skipped_after_throttle: 3 request(s) not made after 2 consecutive "
                          "throttled requests (re-run with --no-fresh)")
    assert e["at"].endswith("+00:00")
    assert core.is_skip_entry(e)
    assert not core.is_skip_entry({"error": "RateLimited: HTTP 403"})
    custom = b.skip_entry("s", ["x"], advice="a", what="artifact(s) not requested", at="T")
    assert custom["error"].startswith("skipped_after_throttle: 1 artifact(s) not requested after")
    assert custom["at"] == "T"


def test_retry_after_pause_asks_again_and_returns_what_still_fails():
    slept, asked = [], []

    def attempt(item):
        asked.append(item)
        if item == "b" or (item == "a" and asked.count("a") < 2):
            raise ValueError(item)

    left = core.retry_after_pause([("a", None), ("b", None)], attempt, pauses=(1, 2),
                                  sleep=slept.append)
    assert [i for i, _ in left] == ["b"] and str(left[0][1]) == "b"
    assert slept == [1, 2] and asked == ["a", "b", "a", "b"]


def test_retry_after_pause_stops_asking_a_refusing_scope():
    asked = []

    def attempt(item):
        asked.append(item)
        if item.startswith("x"):
            raise core.RateLimited("HTTP 403")

    failed = [(i, "first") for i in ("x1", "x2", "x3", "x4", "y1")]
    left = core.retry_after_pause(failed, attempt, pauses=(0,), scope=lambda i: i[0],
                                  sleep=lambda s: None)
    assert asked == ["x1", "x2", "x3", "y1"]          # x4 is not asked; y is unaffected
    assert [i for i, _ in left] == ["x1", "x2", "x3", "x4"] and left[-1][1] == "first"


def test_retry_after_pause_does_not_sleep_when_nothing_failed():
    slept = []
    assert core.retry_after_pause([], lambda i: None, sleep=slept.append) == []
    assert slept == []
