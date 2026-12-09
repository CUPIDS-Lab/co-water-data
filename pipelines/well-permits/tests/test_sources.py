"""URL contract: the CDSS key never goes in a URL; pages and divisions are addressed."""
from urllib.parse import parse_qs, urlparse

import pytest

from well_permits import fetch, sources


def test_rest_url_pages_by_receipt_prefix_without_a_key():
    q = parse_qs(urlparse(sources.rest_url("dwr_wellpermit", prefix="9", page_index=3)).query)
    assert q["receipt"] == ["9*"] and q["pageIndex"] == ["3"] and q["pageSize"] == ["50000"]
    assert "division" not in q
    assert not {"apiKey", "apikey", "Token"} & set(q)
    with pytest.raises(ValueError):
        sources.rest_url("dwr_wellpermit", prefix="9", division=1)


def test_discover_covers_every_receipt_prefix_plus_socrata():
    arts = sources.discover("2026-12-09")
    rest = [a for a in arts if a.source == "dwr_wellpermit"]
    prefixes = "".join(a.metadata["prefix"] for a in rest)
    assert prefixes == "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"   # C and U are in use
    assert all(a.local_path.name.endswith("_p001.json") for a in rest)
    assert [a.source for a in arts if a.source != "dwr_wellpermit"] == ["gwc_final_permits"]
    assert len(sources.discover("2026-12-09", prefixes="0", sources=["dwr_wellpermit"])) == 1


def test_pages_needed_reads_pagecount():
    assert fetch.pages_needed({"PageCount": 7}, 50000) == 7
    assert fetch.pages_needed({}, 50000) == 1
