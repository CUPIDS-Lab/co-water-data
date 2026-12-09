"""What to download: one ``Request`` per REST call (before paging).

Planning is offline: URLs come from ``sources.yaml`` and the committed series seed.
Every column list passes ``co_pipeline_core.personal_info.check_fields`` (issue #93)
as a *mixed* dataset (station names are kept for gages, ditches and reservoirs and
blanked on well-type stations by ``privacy``).
"""
from __future__ import annotations

import datetime as _dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from co_pipeline_core import personal_info

from dwr_telemetry import config

ARCHIVE_ENDPOINTS = ("dischargemeasurements", "ratingtables", "shiftcurves")


@dataclass
class Request:
    """One REST request (page 1; ``fetch`` follows further pages)."""

    endpoint: str        # key in sources.yaml ``endpoints``
    name: str            # file stem under data/original/dwr_rest/<endpoint>/
    url: str
    fields: list[str]
    license: str
    params: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)     # planner notes (hourly batches, #153)

    @property
    def local_path(self) -> Path:
        return config.REST_DIR / self.endpoint / f"{self.name}.json"

    def page_url(self, page: int) -> str:
        return self.url if page == 1 else f"{self.url}&pageIndex={page}"

    def page_path(self, page: int) -> Path:
        p = self.local_path
        return p if page == 1 else p.with_name(f"{self.name}-p{page:03d}.json")


def endpoint_fields(cfg: dict, endpoint: str) -> list[str]:
    """The ``fields=`` list of an endpoint, checked against the personal-information rule."""
    return personal_info.check_fields(cfg["endpoints"][endpoint]["fields"], mixed=True)


def rest_url(base_url: str, path: str, params: dict) -> str:
    return f"{base_url.rstrip('/')}/{path.strip('/')}/?{urlencode(params, safe=',/')}"


def _request(cfg: dict, endpoint: str, name: str, filters: dict) -> Request:
    spec = cfg["endpoints"][endpoint]
    fields = endpoint_fields(cfg, endpoint)
    params = {"format": "json", **filters, "fields": ",".join(fields),
              "pageSize": cfg["page_size"]}
    return Request(endpoint=endpoint, name=name, url=rest_url(cfg["base_url"], spec["path"], params),
                   fields=fields, license=cfg["license"], params=filters)


def plan_inventory(cfg: dict | None = None) -> Request:
    """The series inventory (one request)."""
    cfg = cfg or config.load_sources_config()
    return _request(cfg, "datatypes", "inventory", {})


def plan_daily(series: pd.DataFrame, start: _dt.date, end: _dt.date,
               cfg: dict | None = None) -> list[Request]:
    """Daily values of the in-scope ``series`` (columns ``abbrev``, ``parameter``).

    Stations are batched ``abbrev_batch`` at a time, sorted; each request asks for the
    union of its stations' parameters (the API returns every requested parameter at
    every requested station, so ``clean`` keeps only in-scope pairs)."""
    cfg = cfg or config.load_sources_config()
    fmt = cfg["endpoints"]["daily"]["date_format"]
    by_station = series.groupby("abbrev")["parameter"].apply(lambda s: sorted(set(s)))
    stations = sorted(by_station.index)
    size = int(cfg["abbrev_batch"])
    reqs = []
    for i in range(0, len(stations), size):
        batch = stations[i:i + size]
        params = sorted({p for a in batch for p in by_station[a]})
        reqs.append(_request(cfg, "daily", f"batch-{i // size + 1:03d}", {
            "abbrev": ",".join(batch), "parameter": ",".join(params),
            "startDate": start.strftime(fmt), "endDate": end.strftime(fmt)}))
    return reqs


def _water_year_start(day: _dt.date) -> _dt.date:
    return _dt.date(water_year(day) - 1, 10, 1)


def plan_backfill(series: pd.DataFrame, end: _dt.date, *, years: int | None = None,
                  since: _dt.date | None = None, cfg: dict | None = None) -> list[Request]:
    """Full-history daily values (#153): each station batch from the water year of its
    earliest ``parameterPorStart`` to ``end``, in non-overlapping windows of ``years``
    water years (``backfill_years`` in sources.yaml).

    Batches and parameter unions are those of :func:`plan_daily`, so a station's rows
    never come from two requests of one window. Short windows keep each request
    answerable (DWR's response time grows with the window) and make the pull
    resumable page by page with ``--no-fresh``. ``since`` (optional) is a floor: no
    window starts before it, for a partial backfill."""
    cfg = cfg or config.load_sources_config()
    years = int(years or cfg.get("backfill_years", 5))
    fmt = cfg["endpoints"]["daily"]["date_format"]
    por = pd.to_datetime(series["parameterPorStart"].astype("string").str.slice(0, 10),
                         errors="coerce")
    first_by_station = por.groupby(series["abbrev"]).min()
    by_station = series.groupby("abbrev")["parameter"].apply(lambda s: sorted(set(s)))
    stations = sorted(by_station.index)
    size = int(cfg["abbrev_batch"])
    reqs = []
    for i in range(0, len(stations), size):
        batch = stations[i:i + size]
        params = sorted({p for a in batch for p in by_station[a]})
        firsts = first_by_station.reindex(batch).dropna()
        first = firsts.min().date() if len(firsts) else end
        if since is not None:
            first = max(first, since)
        lo = _water_year_start(first)
        while lo <= end:
            hi = min(_dt.date(lo.year + years, 9, 30), end)
            reqs.append(_request(cfg, "daily", f"backfill-{i // size + 1:03d}-wy{lo.year + 1}", {
                "abbrev": ",".join(batch), "parameter": ",".join(params),
                "startDate": max(lo, first).strftime(fmt), "endDate": hi.strftime(fmt)}))
            if hi >= end:
                break
            lo = _dt.date(hi.year, 10, 1)
    return reqs


def plan_archive(endpoints: Iterable[str] = ARCHIVE_ENDPOINTS,
                 cfg: dict | None = None) -> list[Request]:
    """The one-time archive snapshots: every row of each endpoint, page by page."""
    cfg = cfg or config.load_sources_config()
    return [_request(cfg, ep, "all", {}) for ep in endpoints]


# ── date windows ─────────────────────────────────────────────────────────────
def water_year(day: _dt.date) -> int:
    """Colorado water year: October 1 to September 30, named for the year it ends."""
    return day.year + 1 if day.month >= 10 else day.year


def default_window(today: _dt.date, *, keyed: bool, anonymous_days: int) -> tuple[_dt.date, _dt.date]:
    """Keyed: from the start of the previous water year to today. Anonymous: the last
    ``anonymous_days`` days (the anonymous allowance is 600,000 rows a day)."""
    if keyed:
        return _dt.date(water_year(today) - 2, 10, 1), today
    return today - _dt.timedelta(days=anonymous_days - 1), today
