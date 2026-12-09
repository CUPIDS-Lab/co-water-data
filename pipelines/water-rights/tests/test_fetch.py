"""Fetch: paging, minimization before write, CDSS status codes, Token header."""
import json

import pytest
import requests

from water_rights import config, fetch


class FakeResp:
    def __init__(self, status, payload=None):
        self.status_code, self._payload, self.text = status, payload, json.dumps(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, responses):
        self.responses, self.urls = list(responses), []

    def get(self, url, timeout=None):
        self.urls.append(url)
        return self.responses.pop(0)


def _art(tmp_data, slug="dwr_netamount"):
    src = config.get_sources()[slug]
    return src, next(src.discover(water_districts=[6], vintage="2026-12-09"))


def test_walks_pages_and_minimizes_before_writing(tmp_data, net_payload):
    rows = net_payload["ResultList"]
    p1 = {**net_payload, "PageCount": 2, "ResultList": rows[:4]}
    p2 = {**net_payload, "PageCount": 2, "PageNumber": 2, "ResultList": rows[4:]}
    sess = FakeSession([FakeResp(200, p1), FakeResp(200, p2)])
    src, art = _art(tmp_data)
    pages = fetch.fetch_artifact(sess, art, src.fields(), sleep=0)
    assert [p.name for p in pages] == ["district06_p001.json", "district06_p002.json"]
    assert sess.urls[1].endswith("&pageIndex=2")
    saved = json.loads(pages[1].read_text())["ResultList"]
    well = next(r for r in saved if r["wdid"] == "0603342")
    assert well["structureName"] is None and well["latitude"] == 40.01


def test_404_is_zero_records(tmp_data):
    src, art = _art(tmp_data)
    assert fetch.fetch_artifact(FakeSession([FakeResp(404)]), art, src.fields(), sleep=0) == []


def test_403_stops_the_run(tmp_data):
    src, art = _art(tmp_data)
    with pytest.raises(fetch.DailyLimitExceeded):
        fetch.fetch_artifact(FakeSession([FakeResp(403, "limit")]), art, src.fields(), sleep=0)
    sess = FakeSession([FakeResp(403, "limit")] * 4)
    fetch.fetch_all(water_districts=[6], progress=False, sess=sess)
    assert len(sess.urls) == 1                          # no further calls after a 403
    errs = json.loads((config.AUDIT / "fetch_errors.json").read_text())
    assert "DailyLimitExceeded" in errs[0]["error"]


def test_token_header_only_to_cdss():
    sess = fetch._session(api_key="dummy-key")
    cdss = sess.prepare_request(requests.Request("GET", "https://dwr.state.co.us/Rest/GET/api/v2/x"))
    other = sess.prepare_request(requests.Request("GET", "https://example.org/x"))
    assert cdss.headers["Token"] == "dummy-key" and "Token" not in other.headers
    assert "dummy-key" not in cdss.url
    assert "Token" not in fetch._session(api_key="").prepare_request(
        requests.Request("GET", "https://dwr.state.co.us/x")).headers


def test_user_agent_is_generic():
    ua = fetch._session(api_key="").headers["User-Agent"]
    assert "@" not in ua and "co-water-data" in ua


def test_progress_messages_render():
    assert "partition" in fetch._progress_message({"phase": "start", "total": 2,
                                                   "sources": ["dwr_netamount"]})
    tick = fetch._progress_message({"phase": "tick", "done": 1, "total": 2, "pages": 3,
                                    "errors": 0, "partition": "division1"})
    assert "1/2" in tick and "50%" in tick and "division1" in tick
