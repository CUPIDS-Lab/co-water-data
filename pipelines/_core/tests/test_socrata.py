"""Socrata SODA reads (issues #101, #102): explicit $select, paging, metadata."""
from urllib.parse import parse_qs, urlparse

import pytest

from co_pipeline_core import personal_info, socrata


class _Resp:
    def __init__(self, body, status=200):
        self._body, self.status_code = body, status

    def json(self):
        return self._body


class _Sess:
    """Serves ``rows`` in pages according to the $limit/$offset of each request."""

    def __init__(self, rows, status=200):
        self.rows, self.status, self.urls = rows, status, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        q = parse_qs(urlparse(url).query)
        lim, off = int(q["$limit"][0]), int(q["$offset"][0])
        return _Resp(self.rows[off:off + lim], self.status)


def test_resource_url_selects_named_columns_and_orders_stably():
    url = socrata.resource_url("gs59-iraj", ["basin", "report_year", "swsi"], limit=10, offset=20)
    assert url.startswith("https://data.colorado.gov/resource/gs59-iraj.json?")
    q = parse_qs(urlparse(url).query)
    assert q["$select"] == ["basin,report_year,swsi"]
    assert q["$order"] == [":id"] and q["$limit"] == ["10"] and q["$offset"] == ["20"]
    assert "app_token" not in url.lower()


def test_resource_url_refuses_personal_columns_in_socrata_spelling():
    for bad in (["damid", "primary_name"], ["plan_id", "address"], ["damid", "location"]):
        with pytest.raises(personal_info.PersonalInfoError):
            socrata.resource_url("x", bad, mixed=True)
    with pytest.raises(personal_info.PersonalInfoError):   # not wells: needs mixed=True
        socrata.resource_url("x", ["damid", "utm_x"])
    assert "utm_x" in socrata.resource_url("x", ["damid", "utm_x"], mixed=True)


def test_fetch_rows_pages_until_a_short_page():
    rows = [{"a": str(i)} for i in range(5)]
    sess = _Sess(rows)
    got, urls = socrata.fetch_rows(sess, "x", ["a"], page_size=2)
    assert got == rows and len(urls) == 3 == len(sess.urls)


def test_fetch_rows_rejects_unselected_columns_and_errors():
    with pytest.raises(ValueError, match="unselected"):
        socrata.fetch_rows(_Sess([{"a": "1", "primary_name": "X"}]), "x", ["a"])
    with pytest.raises(RuntimeError, match="HTTP 404"):
        socrata.fetch_rows(_Sess([], status=404), "x", ["a"])


def test_metadata_keeps_provenance_fields_and_drops_attribution():
    view = {"id": "m6vb-k9fw", "name": "DWR Dam Safety Active Design Review",
            "rowsUpdatedAt": 1796713436, "license": {"name": "Public Domain"},
            "licenseId": "PUBLIC_DOMAIN", "attribution": "DNR",
            "attributionLink": "https://example.invalid/someone"}
    meta = socrata.metadata_fields(view)
    assert meta == {"id": "m6vb-k9fw", "name": "DWR Dam Safety Active Design Review",
                    "rows_updated_at": "2026-12-08T07:03:56Z", "license": "Public Domain",
                    "license_id": "PUBLIC_DOMAIN"}
    assert socrata.epoch_to_iso(None) == ""
