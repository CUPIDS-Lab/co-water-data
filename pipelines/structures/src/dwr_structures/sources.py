"""What to download: one ``Request`` per REST call (before paging).

Planning is cheap and offline: it builds URLs from ``sources.yaml`` and a scope
(divisions or districts for the structures list; a WDID list for water classes and
diversion records; telemetry abbreviations for the cross-check). ``fetch.py``
downloads each request, following ``PageCount`` when a response spans pages;
``parsers.py`` reads the saved pages offline.

Every column list passes through ``co_pipeline_core.personal_info.check_fields``
(issue #93) before a URL is built, so a person-identifying column can never be
requested. The lists are checked as a *mixed* dataset: ``structureName`` and the UTM
coordinates are allowed because ``clean.py`` blanks them on well rows.
"""
from __future__ import annotations

import datetime as _dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from co_pipeline_core import personal_info

from dwr_structures import config

#: The seven water divisions (the statewide structures list is partitioned by these).
DIVISIONS = (1, 2, 3, 4, 5, 6, 7)


@dataclass
class Request:
    """One REST request (page 1; ``fetch`` follows further pages)."""

    endpoint: str        # key in sources.yaml ``endpoints``
    name: str            # file stem under data/original/dwr_rest/<endpoint>/
    url: str
    fields: list[str]
    license: str
    params: dict = field(default_factory=dict)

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


def _batches(items: list[str], size: int) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _fmt(cfg: dict, endpoint: str, day: _dt.date) -> str:
    return day.strftime(cfg["endpoints"][endpoint]["date_format"])


def plan_structures(cfg: dict | None = None, *, divisions: Iterable[int] | None = None,
                    water_districts: Iterable[int] | None = None) -> list[Request]:
    """The structures master list: one request per division (default: all seven),
    or one per water district when ``water_districts`` is given."""
    cfg = cfg or config.load_sources_config()
    if water_districts:
        return [_request(cfg, "structures", f"district-{d:02d}", {"waterDistrict": d})
                for d in sorted(set(water_districts))]
    return [_request(cfg, "structures", f"division-{d}", {"division": d})
            for d in sorted(set(divisions or DIVISIONS))]


def plan_by_wdid(endpoint: str, wdids: Iterable[str], cfg: dict | None = None, *,
                 start: _dt.date | None = None, end: _dt.date | None = None) -> list[Request]:
    """Water classes or diversion records for ``wdids``, ``wdid_batch`` WDIDs a request.

    ``start`` / ``end`` bound ``dataMeasDate`` (``min-dataMeasDate`` /
    ``max-dataMeasDate``) on the monthly and daily endpoints."""
    cfg = cfg or config.load_sources_config()
    ids = sorted({w.strip() for w in wdids if w and w.strip()})
    reqs = []
    for i, batch in enumerate(_batches(ids, int(cfg["wdid_batch"])), start=1):
        filters: dict = {"wdid": ",".join(batch)}
        if start:
            filters["min-dataMeasDate"] = _fmt(cfg, endpoint, start)
        if end:
            filters["max-dataMeasDate"] = _fmt(cfg, endpoint, end)
        reqs.append(_request(cfg, endpoint, f"batch-{i:03d}", filters))
    return reqs


def plan_telemetry(abbrevs: Iterable[str], start: _dt.date, end: _dt.date,
                   cfg: dict | None = None) -> list[Request]:
    """Daily telemetry discharge for the cross-check, ``abbrev_batch`` stations a request."""
    cfg = cfg or config.load_sources_config()
    spec = cfg["endpoints"]["telemetryday"]
    ids = sorted({a.strip() for a in abbrevs if a and a.strip()})
    return [_request(cfg, "telemetryday", f"batch-{i:03d}", {
                "abbrev": ",".join(batch), "parameter": spec["parameter"],
                "startDate": _fmt(cfg, "telemetryday", start),
                "endDate": _fmt(cfg, "telemetryday", end)})
            for i, batch in enumerate(_batches(ids, int(cfg["abbrev_batch"])), start=1)]


def plan_stations(cfg: dict | None = None) -> Request:
    """The telemetry station list the conveyance seed is built from (one request)."""
    cfg = cfg or config.load_sources_config()
    return _request(cfg, "telemetrystation", "stations", {})


# ── date windows ─────────────────────────────────────────────────────────────
def water_year(day: _dt.date) -> int:
    """Colorado water year: October 1 to September 30, named for the year it ends."""
    return day.year + 1 if day.month >= 10 else day.year


def water_year_bounds(wy: int) -> tuple[_dt.date, _dt.date]:
    return _dt.date(wy - 1, 10, 1), _dt.date(wy, 9, 30)


def last_complete_water_year(today: _dt.date | None = None) -> int:
    today = today or _dt.datetime.now(_dt.UTC).date()
    return water_year(today) - 1
