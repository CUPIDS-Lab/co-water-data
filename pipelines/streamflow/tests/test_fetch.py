"""Fetch: progress rendering and USGS OGC pagination — no network, no side effects."""
from streamflow import fetch


def test_progress_messages_render():
    assert "fetching" in fetch._progress_message(
        {"phase": "start", "total": 10, "sources": ["usgs_nwis", "dwr_cdss"]})
    assert "usgs_nwis" in fetch._progress_message(
        {"phase": "source", "source": "usgs_nwis", "count": 5})
    tick = fetch._progress_message(
        {"phase": "tick", "done": 5, "total": 10, "fetched": 4,
         "no_data": 1, "errors": 0, "site": "Cameo"})
    assert "5/10" in tick and "50%" in tick and "Cameo" in tick
    assert "fetched" in fetch._progress_message(
        {"phase": "done", "fetched": 8, "no_data": 2, "errors": 0})


def test_callable_emitter_receives_raw_events():
    seen = []
    emit = fetch._make_emitter(seen.append)
    emit({"phase": "start", "total": 1, "sources": ["usgs_nwis"]})
    assert seen and seen[0]["phase"] == "start"


def test_falsy_progress_is_silent():
    emit = fetch._make_emitter(False)
    assert emit({"phase": "start", "total": 1, "sources": []}) is None


# ── USGS OGC API pagination (#74) — offline, with a fake session ─────────────
import pytest  # noqa: E402

BASE = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items"


class _Resp:
    def __init__(self, status=200, payload=None):
        self.status_code, self._payload = status, payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _Sess:
    """Serves canned responses by URL and records what was requested."""

    def __init__(self, pages):
        self.pages, self.seen = pages, []

    def get(self, url, timeout=None):
        self.seen.append(url)
        return self.pages[url]


def _page(times, nxt=None):
    links = [{"rel": "next", "href": nxt}] if nxt else []
    return {"features": [{"properties": {"time": t}} for t in times], "links": links}


@pytest.fixture(autouse=False)
def no_sleep(monkeypatch):
    from streamflow import config
    monkeypatch.setattr(config, "RATE_LIMIT_SECONDS", 0)
    monkeypatch.setattr(config, "MAX_RETRIES", 1)


def test_ogc_pages_are_merged_into_one_series(no_sleep):
    p1, p2 = f"{BASE}?limit=2", f"{BASE}?cursor=abc"
    sess = _Sess({p1: _Resp(200, _page(["1900-01-01", "1900-01-02"], p2)),
                  p2: _Resp(200, _page(["1900-01-03"]))})
    merged = fetch.collect_ogc_pages(sess, p1)
    assert [f["properties"]["time"] for f in merged["features"]] == [
        "1900-01-01", "1900-01-02", "1900-01-03"]
    assert merged["pages"] == 2 and merged["numberReturned"] == 3
    assert sess.seen == [p1, p2]


def test_ogc_failed_page_raises_instead_of_truncating(no_sleep):
    p1, p2 = f"{BASE}?limit=2", f"{BASE}?cursor=abc"
    sess = _Sess({p1: _Resp(200, _page(["1900-01-01"], p2)), p2: _Resp(400)})
    with pytest.raises(RuntimeError):
        fetch.collect_ogc_pages(sess, p1)


def test_ogc_pagination_never_leaves_the_host(no_sleep):
    """The optional API key rides on the session; a cursor to another host is refused."""
    p1 = f"{BASE}?limit=2"
    sess = _Sess({p1: _Resp(200, _page(["1900-01-01"], "https://elsewhere.example/x"))})
    with pytest.raises(RuntimeError, match="pagination left"):
        fetch.collect_ogc_pages(sess, p1)


def test_ogc_404_is_no_data(no_sleep):
    p1 = f"{BASE}?limit=2"
    assert fetch.collect_ogc_pages(_Sess({p1: _Resp(404)}), p1) is None
