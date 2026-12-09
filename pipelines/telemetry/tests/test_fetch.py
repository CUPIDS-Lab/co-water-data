"""Fetch conventions: paging, 404 = zero records, 403 = stop, error pages rejected."""
import datetime as dt
import json

import pandas as pd
import pytest

from dwr_telemetry import config, fetch, sources


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self.content = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.text = self.content.decode()
        self.from_cache = True

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, timeout=None):
        self.calls.append(url)
        for frag, resp in self.routes.items():
            if frag in url:
                return resp
        return FakeResp(404, b"")


def _page(n, pages, rows):
    return {"PageNumber": n, "PageCount": pages, "ResultCount": len(rows), "ResultList": rows}


def test_payload_must_be_a_result_list():
    with pytest.raises(ValueError):
        fetch.check_payload(b"Error: Exceeded Daily Data Limit")
    fetch.check_payload(b'{"ResultCount": 0, "ResultList": []}')


def test_follows_page_count(sandbox):
    req = sources.plan_inventory()
    sess = FakeSession({"pageIndex=2": FakeResp(200, _page(2, 2, [{"abbrev": "B"}])),
                        "datatypes": FakeResp(200, _page(1, 2, [{"abbrev": "A"}]))})
    manifest = {}
    assert fetch.fetch_request(sess, req, manifest) == 2
    assert len(sess.calls) == 2 and req.page_path(2).exists()
    assert {m["page"] for m in manifest.values()} == {1, 2}
    # a second run reuses the saved pages
    assert fetch.fetch_request(FakeSession({}), req, manifest) == 2


def test_404_is_zero_records_and_403_stops_the_run(sandbox, monkeypatch):
    series = pd.DataFrame({"abbrev": [f"S{i:03d}" for i in range(150)], "parameter": "GAGE_HT"})
    reqs = sources.plan_daily(series, dt.date(2026, 12, 1), dt.date(2026, 12, 3))
    sess = FakeSession({"S050": FakeResp(403, b'"Error: Exceeded Daily Data Limit"')})
    monkeypatch.setattr(fetch, "session", lambda: sess)
    res = fetch.fetch_all(reqs, log=lambda *_: None)
    assert [z["request"] for z in res["zero"]] == ["batch-001"]
    assert res["limit_reached"] and res["skipped"] == ["daily/batch-003"]
    assert len(sess.calls) == 2                  # nothing requested after the 403
    assert (config.AUDIT / "fetch_log.json").exists()


def test_well_rows_are_minimized_before_the_page_is_written(sandbox):
    well = {"abbrev": "0106615A", "stationName": "SMITH DOMESTIC WELL", "structureType": "Well",
            "parameter": "WLEVEL", "latdecdeg": 40.284417, "longdecdeg": -103.961222}
    gage = {**well, "abbrev": "RIODELCO", "stationName": "RIO GRANDE AT DEL NORTE",
            "structureType": "Stream Gage"}
    req = sources.plan_inventory()
    sess = FakeSession({"datatypes": FakeResp(200, _page(1, 1, [well, gage]))})
    fetch.fetch_request(sess, req, {})
    saved = json.loads(req.local_path.read_text())["ResultList"]
    assert "SMITH" not in req.local_path.read_text()
    assert saved[0]["stationName"] is None
    assert (saved[0]["latdecdeg"], saved[0]["longdecdeg"]) == (40.28, -103.96)
    assert saved[1] == gage                      # non-well rows untouched


def test_session_keeps_no_disk_cache_and_key_only_in_header(sandbox):
    sess = fetch.session(api_key="dummy-key")
    assert not hasattr(sess, "cache")
    prepared = sess.prepare_request(
        __import__("requests").Request("GET", "https://dwr.state.co.us/Rest/GET/api/v2/x"))
    assert prepared.headers["Token"] == "dummy-key" and "dummy-key" not in prepared.url
    other = sess.prepare_request(__import__("requests").Request("GET", "https://example.org/"))
    assert "Token" not in other.headers
