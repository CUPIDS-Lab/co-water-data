"""Fetch conventions: paging, 404 = zero records, 403 = stop, error pages rejected."""
import json

import pytest

from dwr_structures import config, fetch, sources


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
    req = sources.plan_structures(divisions=[1])[0]
    sess = FakeSession({"pageIndex=2": FakeResp(200, _page(2, 2, [{"wdid": "0100502"}])),
                        "division=1": FakeResp(200, _page(1, 2, [{"wdid": "0100501"}]))})
    manifest = {}
    assert fetch.fetch_request(sess, req, manifest) == 2
    assert len(sess.calls) == 2 and req.page_path(2).exists()
    assert {m["page"] for m in manifest.values()} == {1, 2}
    # a second run reuses the saved pages
    assert fetch.fetch_request(FakeSession({}), req, manifest) == 2


def test_404_is_zero_records_and_403_stops_the_run(sandbox, monkeypatch):
    reqs = sources.plan_by_wdid("divrecyear", ["0100501"]) + \
        sources.plan_by_wdid("divrecmonth", ["0100501"]) + \
        sources.plan_by_wdid("divrecday", ["0100501"])
    sess = FakeSession({"divrecmonth": FakeResp(403, b'"Error: Exceeded Daily Data Limit"')})
    monkeypatch.setattr(fetch, "session", lambda: sess)
    res = fetch.fetch_all(reqs, log=lambda *_: None)
    assert [z["endpoint"] for z in res["zero"]] == ["divrecyear"]
    assert res["limit_reached"] and res["skipped"] == ["divrecday/batch-001"]
    assert len(sess.calls) == 2                  # nothing requested after the 403
    assert (config.AUDIT / "fetch_log.json").exists()


def test_well_rows_are_minimized_before_the_page_is_written(sandbox):
    well = {"wdid": "0400999", "structureName": "SMITH WELL 1", "associatedAkas": "SMITH",
            "structureType": "WELL", "utmX": 480588.5, "utmY": 4474773.7,
            "latdecdeg": 40.423373, "longdecdeg": -105.228838}
    ditch = {**well, "wdid": "0400998", "structureName": "BIG DITCH", "associatedAkas": "BIG D",
             "structureType": "DITCH"}
    req = sources.plan_structures(divisions=[1])[0]
    sess = FakeSession({"division=1": FakeResp(200, _page(1, 1, [well, ditch]))})
    fetch.fetch_request(sess, req, {})
    saved = json.loads(req.local_path.read_text())["ResultList"]
    assert "SMITH" not in req.local_path.read_text()
    assert saved[0]["structureName"] is None and saved[0]["utmX"] is None
    assert (saved[0]["latdecdeg"], saved[0]["longdecdeg"]) == (40.42, -105.23)
    assert saved[1] == ditch                     # non-well rows untouched


def test_session_keeps_no_disk_cache_and_key_only_in_header(sandbox):
    sess = fetch.session(api_key="dummy-key")
    assert not hasattr(sess, "cache")
    prepared = sess.prepare_request(
        __import__("requests").Request("GET", "https://dwr.state.co.us/Rest/GET/api/v2/x"))
    assert prepared.headers["Token"] == "dummy-key" and "dummy-key" not in prepared.url
    other = sess.prepare_request(__import__("requests").Request("GET", "https://example.org/"))
    assert "Token" not in other.headers
