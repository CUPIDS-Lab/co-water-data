"""Request contract: the CDSS key never goes in a URL; the monthly window stays
inside DWR's two-year ``min-modified`` limit; history is one request per well."""
import datetime as dt
from urllib.parse import parse_qs, urlparse

from groundwater import sources


def test_urls_carry_no_key_and_page():
    q = parse_qs(urlparse(sources.url("wells", {"division": 3}, page_index=2)).query)
    assert q["division"] == ["3"] and q["pageIndex"] == ["2"] and q["pageSize"] == ["50000"]
    assert not {"apiKey", "apikey", "Token"} & set(q)
    # measurement pages are smaller: a 50,000-row page outlasts the proxy timeout
    assert parse_qs(urlparse(sources.url("levels", {"wellId": 1})).query)["pageSize"] == ["10000"]


def test_recent_window_is_inside_two_years():
    since = sources.recent_since(dt.date(2026, 12, 9))
    assert since == "12/19/2024"
    month, day, year = (int(x) for x in since.split("/"))
    assert dt.date(2026, 12, 9) - dt.date(year, month, day) < dt.timedelta(730)


def test_discover_monthly_and_history():
    arts = sources.discover("2026-12-09", since="10/01/2026", today=dt.date(2026, 12, 9))
    assert [a.table for a in arts].count("wells") == 7 and [a.table for a in arts].count("log_wells") == 7
    windows = [a.params for a in arts if a.table == "levels"]
    assert windows == [p for p in (a.params for a in arts if a.table == "picks")]
    # 30-day windows from since through today, each one's end the next one's start
    assert windows == [{"min-modified": "10/01/2026", "max-modified": "10/31/2026"},
                       {"min-modified": "10/31/2026", "max-modified": "11/30/2026"},
                       {"min-modified": "11/30/2026", "max-modified": "12/10/2026"}]
    assert len(sources.discover("v", today=dt.date(2026, 12, 9))) == 14 + 2 * 25
    hist = sources.discover_history("2026-12-09", [1, 2], [9])
    assert [(a.table, a.params) for a in hist] == [("levels", {"wellId": 1}),
                                                   ("levels", {"wellId": 2}),
                                                   ("picks", {"wellId": 9})]
    assert hist[0].local_path.name == "well1_p001.json"
