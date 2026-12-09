"""The permit action history (#140): partitioning, window splitting, the
person-free fetch list, parsing a trimmed real response, and the receipt check."""
import datetime as dt
import json
from itertools import pairwise
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest
from co_pipeline_core import personal_info

from well_permits import audit, clean, config, fetch, sources

FIXTURE = "dwr_permitaction_div6_permit-issued_sample.json"


def test_action_fetch_list_is_person_free_and_named_in_every_url():
    personal_info.check_fields(sources.ACTION_FIELDS)
    assert "actionComment" not in sources.ACTION_FIELDS
    w = sources.ActionWindow(6, "Well Inspected, Key Phase", dt.date(1850, 1, 1), dt.date(2026, 12, 10))
    url = sources.action_url(w, page_index=2)
    q = parse_qs(urlparse(url).query)
    assert q["fields"] == [",".join(sources.ACTION_FIELDS)]
    assert q["division"] == ["6"] and q["actionName"] == ["Well Inspected, Key Phase"]
    assert q["min-actionDate"] == ["01/01/1850"] and q["max-actionDate"] == ["12/10/2026"]
    assert q["pageIndex"] == ["2"] and "%20" in url
    assert not {"apiKey", "apikey", "Token"} & set(q)


def test_windows_are_division_by_action_name_without_owner_changes():
    windows = sources.action_windows("2026-12-09")
    names = {w.action for w in windows}
    assert len(windows) == 7 * len(names) and len(names) == len(sources.all_action_names()) - 1
    assert "Change in Owner Name / Mailing Address" not in names
    assert {w.end for w in windows} == {dt.date(2026, 12, 10)}   # includes the snapshot day
    assert len(sources.action_windows("2026-12-09", divisions=[6])) == len(names)


def test_halves_are_contiguous_and_cover_the_window():
    w = sources.ActionWindow(1, "Permit Issued", dt.date(1850, 1, 1), dt.date(2026, 12, 10))
    a, b = w.halves()
    assert a.start == w.start and b.end == w.end
    assert b.start - a.end == dt.timedelta(days=1) and a.days + b.days == w.days
    path = sources.action_page_path(b, "2026-12-09", 3)
    assert sources.parse_action_path(path) == (b, 3)


def test_parse_collapses_contact_duplicates_and_keeps_the_local_date(tmp_path, fixtures_dir):
    path = tmp_path / "div6_permit-issued_18500101-20261210_p001.json"
    path.write_text((fixtures_dir / FIXTURE).read_text())
    from well_permits.parsers import dwr_action

    raw = dwr_action.parse(path, sources.ACTION_FIELDS)
    assert len(raw) == 8 and (raw["division"] == 6).all()
    actions = clean.build_actions(raw, "2026-12-09", "r1")
    assert len(actions) == 6 and actions["receipt"].is_unique
    # 2026-12-09T04:55:32.737-07:00 stays on the 9th (UTC would also say the 9th;
    # an evening action would not), and the time of day is not published.
    assert actions.set_index("receipt").loc["04007902", "actionDate"] == "2026-12-09"
    personal_info.check_fields(actions.columns)


def _mdy(text: str) -> dt.date:
    m, d, y = (int(x) for x in text.split("/"))
    return dt.date(y, m, d)


class _Resp:
    def __init__(self, status: int, payload=None):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeDWR:
    """Answers a window of up to ``max_days`` days with one row per call; HTTP 500
    for anything wider (the way DWR fails on a large window)."""

    def __init__(self, max_days: int, status: int | None = None):
        self.max_days, self.status, self.urls = max_days, status, []

    def get(self, url, timeout):
        self.urls.append(url)
        if self.status:
            return _Resp(self.status)
        q = parse_qs(urlparse(url).query)
        start, end = (_mdy(q["min-actionDate"][0]), _mdy(q["max-actionDate"][0]))
        if (end - start).days + 1 > self.max_days:
            return _Resp(500)
        row = {"receipt": "0000001", "permit": "1-", "actionName": q["actionName"][0],
               "actionDate": f"{start:%Y-%m-%d}T00:00:00-07:00"}
        return _Resp(200, {"PageNumber": 1, "PageCount": 1, "ResultCount": 1, "ResultList": [row]})


def _one_window(monkeypatch, days: int):
    start = dt.date(2026, 1, 1)
    w = sources.ActionWindow(6, "Permit Issued", start, start + dt.timedelta(days=days - 1))
    monkeypatch.setattr(sources, "action_windows", lambda vintage, divisions=None: [w])
    monkeypatch.setattr(config, "RATE_LIMIT_SECONDS", 0)
    monkeypatch.setattr(config, "MAX_RETRIES", 1)
    return w


def test_a_window_dwr_cannot_answer_is_split_until_it_can(sandbox, monkeypatch):
    _one_window(monkeypatch, days=365)
    fake = _FakeDWR(max_days=100)
    saved, errors = fetch.fetch_actions("2026-12-09", sess=fake, log=lambda *_: None)
    assert not errors
    windows = sorted((sources.parse_action_path(p)[0] for p in saved), key=lambda w: w.start)
    assert sum(w.days for w in windows) == 365 and all(w.days <= 100 for w in windows)
    assert all(a.end + dt.timedelta(days=1) == b.start for a, b in pairwise(windows))
    # 1 + 2 + 4 failed or answered windows: 365 -> 183/182 -> 92/91/91/91
    assert len(fake.urls) == 7 and len(saved) == 4


def test_minimum_window_failure_is_logged_not_looped(sandbox, monkeypatch):
    _one_window(monkeypatch, days=20)                # already below min_window_days
    saved, errors = fetch.fetch_actions("2026-12-09", sess=_FakeDWR(max_days=5),
                                        log=lambda *_: None)
    assert saved == [] and len(errors) == 1 and "minimum window" in errors[0]["error"]


def test_the_daily_limit_stops_the_sweep(sandbox, monkeypatch):
    _one_window(monkeypatch, days=10)
    fake = _FakeDWR(max_days=1000, status=403)
    saved, errors = fetch.fetch_actions("2026-12-09", sess=fake, log=lambda *_: None)
    assert saved == [] and len(fake.urls) == 1 and "sweep stopped" in errors[0]["error"]


def test_reconcile_counts_actions_without_a_permit(fixtures_dir):
    rows = json.loads((fixtures_dir / FIXTURE).read_text())["ResultList"]
    actions = pd.DataFrame(rows).drop_duplicates()
    permits = pd.DataFrame({"receipt": ["00000001", "00000002", "00000003", "00000009", "X"]})
    r = audit.reconcile_actions(actions, permits)
    assert (r["rows"], r["missing_rows"], r["examples"]) == (6, 2, ["04002469", "04007902"])
    assert r["permits_without_action"] == 1


@pytest.mark.parametrize("name", sources.all_action_names())
def test_every_reference_action_name_round_trips_through_a_file_name(name):
    w = sources.ActionWindow(3, name, dt.date(2000, 1, 1), dt.date(2000, 12, 31))
    assert sources.parse_action_path(sources.action_page_path(w, "2026-12-09", 1))[0] == w
