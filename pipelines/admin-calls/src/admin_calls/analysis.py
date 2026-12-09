"""Call-analysis recipes: how many days was the call on?

The story question behind most uses of this dataset is "how many days a year was
this stream (or this water right) out of priority?" These helpers answer the
stream-level version from the call history. They are recipes, not DWR's
determination — read the caveats in ``docs/call-analysis-recipes.md`` before
publishing a number.

Day counting. A call is "on" for each **local calendar day** from ``set_date`` up to
but not including ``released_date``; a call set and released on the same day counts
one day; a call still in effect counts through ``as_of`` (inclusive). Overlapping
calls on the same stream are merged first, so a day is counted once however many
calls covered it.
"""
from __future__ import annotations

import datetime as _dt

import pandas as pd

#: By default only ``CALL`` records count as curtailment. ``FUTILE CALL`` records
#: mark reaches where curtailing a junior would not deliver water; ``AUTHORIZED
#: DIVERSION`` and ``NONCONSUMPTIVE CALL`` affect particular uses (see the dictionary).
DEFAULT_CALL_TYPES = ("CALL",)
_ONE_DAY = pd.Timedelta(days=1)


def call_intervals(calls: pd.DataFrame, *, as_of: str | _dt.date | None = None,
                   call_types: tuple[str, ...] | None = DEFAULT_CALL_TYPES) -> pd.DataFrame:
    """Each call as a half-open interval of local days ``[start, end)``."""
    df = calls if call_types is None else calls[calls["call_type"].isin(call_types)]
    df = df.copy()
    as_of = pd.Timestamp(as_of or _dt.date.today()).normalize()  # noqa: DTZ011  # local day
    start = pd.to_datetime(df["set_date"])
    end = pd.to_datetime(df["released_date"]).fillna(as_of + _ONE_DAY)
    df["start"] = start
    df["end"] = end.where(end > start, start + _ONE_DAY)   # same-day set/release = 1 day
    return df


def _merge(intervals: list[tuple[pd.Timestamp, pd.Timestamp]]):
    merged: list[list[pd.Timestamp]] = []
    for s, e in sorted(intervals):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


def _days_by_year(merged) -> dict[int, int]:
    out: dict[int, int] = {}
    for s, e in merged:
        for year in range(s.year, (e - _ONE_DAY).year + 1):
            lo = max(s, pd.Timestamp(year, 1, 1))
            hi = min(e, pd.Timestamp(year + 1, 1, 1))
            out[year] = out.get(year, 0) + (hi - lo).days
    return out


def call_days_per_year(calls: pd.DataFrame, *, by: tuple[str, ...] = ("division", "water_source"),
                       as_of: str | _dt.date | None = None,
                       call_types: tuple[str, ...] | None = DEFAULT_CALL_TYPES) -> pd.DataFrame:
    """Days per calendar year with at least one call in effect, per group.

    ``by=("division", "water_source")`` gives "days the call was on" per stream;
    ``by=()`` gives one series for whatever ``calls`` you pass in. Returns columns
    ``[*by, "year", "call_days", "calls_set"]``.
    """
    iv = call_intervals(calls, as_of=as_of, call_types=call_types)
    cols = [*by, "year", "call_days", "calls_set"]
    if iv.empty:
        return pd.DataFrame(columns=cols)
    groups = iv.groupby(list(by), dropna=False) if by else [((), iv)]
    rows = []
    for key, g in groups:
        key = key if isinstance(key, tuple) else (key,)
        set_per_year = g["start"].dt.year.value_counts().to_dict()
        days = _days_by_year(_merge(list(zip(g["start"], g["end"]))))
        for year in sorted(set(days) | set(set_per_year)):
            rows.append((*key, year, days.get(year, 0), int(set_per_year.get(year, 0))))
    return pd.DataFrame(rows, columns=cols)


def days_out_of_priority(calls: pd.DataFrame, *, water_source: str, admin_number: float,
                         as_of: str | _dt.date | None = None) -> pd.DataFrame:
    """Days per year a right with ``admin_number`` on ``water_source`` was junior to
    at least one ``CALL`` on that stream.

    A right is out of priority when a call by a *more senior* right (a smaller admin
    number) is on. This recipe ignores reach: a call curtails only rights upstream of
    the calling structure (and below ``bounding_wdid`` when one is given), so for one
    structure check DWR's own ``analysisservices/callanalysisbywdid`` before
    publishing a count. Returns ``["year", "call_days", "calls_set"]``.
    """
    on_stream = calls[(calls["water_source"] == water_source)
                      & (calls["priority_admin_number"] < admin_number)]
    return call_days_per_year(on_stream, by=(), as_of=as_of)
