"""Call-day recipes: year clipping, overlap merging, open calls, seniority."""
import pandas as pd

from admin_calls import analysis
from admin_calls.parsers import dwr_calls


def _calls(rows):
    base = {"call_type": "CALL", "division": 1, "water_source": "TEST CREEK",
            "priority_admin_number": 10000.0, "released_date": None}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_a_winter_call_is_split_at_the_year_boundary(historical_payload):
    calls = dwr_calls.frame_from_records(historical_payload["ResultList"])
    one = calls[calls["call_number"] == 27720]            # 2020-11-01 → 2021-04-15
    got = analysis.call_days_per_year(one, by=())
    assert got.set_index("year")["call_days"].to_dict() == {2020: 61, 2021: 104}
    assert got.set_index("year")["calls_set"].to_dict() == {2020: 1, 2021: 0}


def test_overlapping_calls_count_each_day_once():
    calls = _calls([
        {"set_date": "2024-06-01", "released_date": "2024-06-11"},   # 10 days
        {"set_date": "2024-06-05", "released_date": "2024-06-15"},   # overlaps → 14 total
        {"set_date": "2024-07-01", "released_date": "2024-07-01"},   # same day = 1
    ])
    got = analysis.call_days_per_year(calls, by=("water_source",))
    assert got["call_days"].tolist() == [15] and got["calls_set"].tolist() == [3]


def test_an_open_call_counts_through_as_of():
    calls = _calls([{"set_date": "2026-12-01"}])
    got = analysis.call_days_per_year(calls, by=(), as_of="2026-12-08")
    assert got["call_days"].tolist() == [8]


def test_only_calls_by_senior_rights_put_a_right_out_of_priority():
    calls = _calls([
        {"set_date": "2024-06-01", "released_date": "2024-06-11", "priority_admin_number": 5000.0},
        {"set_date": "2024-08-01", "released_date": "2024-08-21", "priority_admin_number": 20000.0},
        {"set_date": "2024-09-01", "released_date": "2024-09-05", "call_type": "FUTILE CALL",
         "priority_admin_number": 1000.0},
    ])
    got = analysis.days_out_of_priority(calls, water_source="TEST CREEK", admin_number=10000.0)
    assert got["call_days"].tolist() == [10]                      # junior call + futile call ignored
