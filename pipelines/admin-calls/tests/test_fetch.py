"""Fetch plumbing: the Token header, paging, 404, progress — no network."""
import json

import requests

from admin_calls import config, fetch
from admin_calls.sources import Artifact


def test_token_header_goes_only_to_dwr():
    sess = fetch.session(api_key="k123")
    to_dwr = sess.prepare_request(requests.Request(
        "GET", "https://dwr.state.co.us/Rest/GET/api/v2/administrativecalls/active/"))
    elsewhere = sess.prepare_request(requests.Request("GET", "https://example.org/"))
    assert to_dwr.headers.get("Token") == "k123"
    assert "Token" not in elsewhere.headers
    assert "co-water-data" in to_dwr.headers["User-Agent"]


def test_no_key_no_token_header():
    sess = fetch.session(api_key="")
    req = sess.prepare_request(requests.Request("GET", "https://dwr.state.co.us/x"))
    assert "Token" not in req.headers


def test_fetch_follows_pages_and_treats_404_as_no_data(tmp_path, monkeypatch, fake_session,
                                                       fake_response, historical_payload):
    monkeypatch.setattr(config, "RATE_LIMIT_SECONDS", 0)
    rows = historical_payload["ResultList"]
    page = lambda rs: json.dumps({**historical_payload, "PageCount": 2, "ResultList": rs}).encode()
    sess = fake_session([fake_response(200, page(rows[:3])), fake_response(200, page(rows[3:]))])
    art = Artifact("dwr_calls_historical", "current", "https://dwr.state.co.us/a?format=json",
                   tmp_path / "h.json")
    assert fetch.fetch_artifact(sess, art) == art.local_path
    assert (tmp_path / "h_p2.json").exists()
    assert sess.urls[1].endswith("&pageIndex=2")

    gone = Artifact("dwr_calls_active", "current", "u", tmp_path / "a.json")
    assert fetch.fetch_artifact(fake_session([fake_response(404)]), gone) is None


def test_the_snapshot_request_bypasses_the_http_cache(fake_session, fake_response):
    import contextlib

    class Cached(fake_session):
        disabled = False

        @contextlib.contextmanager
        def cache_disabled(self):
            Cached.disabled = True
            yield

    resp = fetch.live_get(Cached([fake_response(200, b"{}")]), "https://dwr.state.co.us/x")
    assert resp.status_code == 200 and Cached.disabled


def test_progress_messages_render():
    assert "2 endpoint" in fetch._progress_message(
        {"phase": "start", "total": 2, "sources": ["dwr_calls_historical", "dwr_calls_active"]})
    assert "fetched 2" in fetch._progress_message(
        {"phase": "done", "fetched": 2, "no_data": 0, "errors": 0})
