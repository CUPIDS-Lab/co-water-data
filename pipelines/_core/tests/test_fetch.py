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
