"""The four DWR groundwater endpoints and the person-free column lists they are
fetched with.

Every request names its columns (``fields=``), so ``wellName`` (often the owner's
surname), ``contact``, the precise-location columns (section, quarters, footage
from section lines, the Bureau of Reclamation ``locationNumber``) and free-text
``comment`` never reach ``data/original/`` or the requests cache
(``GOVERNANCE.md`` §Personal information in public agency records, rule 1). Each
list is wrapped in ``personal_info.check_fields``, so importing this module fails if
someone adds a dropped column.

- ``wells`` — ``waterlevels/wells``: one row per water-level well (about 23,000),
  with its period of record and latest level. Paged per water division.
- ``levels`` — ``waterlevels/wellmeasurements``: one row per measurement. Only
  ``wellId`` or ``modified`` can filter it, and ``min-modified`` must be within two
  years, so the monthly run takes "modified in the last ``recent_days``" and the
  full history is one request per well (``--mode history``).
- ``log_wells`` — ``geophysicallogs/wells``: wells with a geophysical log (about
  6,100). Paged per water division.
- ``picks`` — ``geophysicallogs/geoplogpicks``: aquifer tops and bases picked from
  the logs. Same filter limits as ``levels``.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from co_pipeline_core import personal_info

from groundwater import config

#: ``waterlevels/wells`` columns. Left out: ``wellName``, ``contact``, ``section``,
#: ``q160``/``q40``/``q10``, ``coordinatesNs``/``coordinatesEw`` and directions,
#: ``locationNumber``.
WELL_FIELDS: list[str] = personal_info.check_fields([
    "wellId", "wdid", "receipt", "permit", "usgsSiteId",
    "division", "waterDistrict", "county", "designatedBasin", "managementDistrict",
    "publicationName", "dataSource", "measurementBy", "aquifers",
    "wellDepth", "elevation", "elevationAccuracy", "topPerforatedCasing",
    "bottomPerforatedCasing", "baseOfGrout",
    "pm", "township", "range", "latitude", "longitude", "locationAccuracy",
    "porStart", "porEnd", "porCount", "measurementDate", "waterLevelDepth",
    "waterLevelElevation", "modified", "moreInformation",
])

#: ``waterlevels/wellmeasurements`` columns. Left out: ``wellName``; the well's
#: division, district and county are on ``wells``.
LEVEL_FIELDS: list[str] = personal_info.check_fields([
    "wellId", "measurementDate", "depthToWater", "measuringPointAboveLandSurface",
    "depthWaterBelowLandSurface", "elevationOfWater", "delta", "dataSource",
    "published", "publication", "modified",
])

#: ``geophysicallogs/wells`` columns. Left out: ``wellName``, ``section``,
#: ``q160``/``q40``/``q10``, ``coordsns``/``coordsew`` and directions, ``locnum``.
LOG_WELL_FIELDS: list[str] = personal_info.check_fields([
    "wellId", "wdid", "receipt", "permit", "ecmcId",
    "division", "waterDistrict", "county", "designatedBasin", "managementDistrict",
    "pm", "township", "range", "latitude", "longitude", "locationAccuracy",
    "elevation", "elevationAccuracy", "wellDepth", "topPerforatedCasing",
    "bottomPerforatedCasing", "baseOfGrout",
    "logType", "logDate", "logTop", "logBottom", "logSwl", "aquiferPicks",
    "modified", "moreInformation",
])

#: ``geophysicallogs/geoplogpicks`` columns. Left out: ``wellName`` and the
#: free-text ``comment``.
PICK_FIELDS: list[str] = personal_info.check_fields([
    "wellId", "aquifer", "gLogTopDepth", "gLogBaseDepth", "gLogTopElev",
    "gLogBaseElev", "gLogThickness", "modified",
])

FIELDS = {"wells": WELL_FIELDS, "levels": LEVEL_FIELDS,
          "log_wells": LOG_WELL_FIELDS, "picks": PICK_FIELDS}
SOURCE_SLUG = {"wells": "dwr_gw_wells", "levels": "dwr_gw_levels",
               "log_wells": "dwr_gw_log_wells", "picks": "dwr_gw_log_picks"}
LICENSE = "Public / 'as-is' (Colorado DWR; State of Colorado Terms of Service)"


@dataclass
class Artifact:
    """One request (first page); ``fetch`` walks the rest. ``key`` names the file."""

    table: str
    vintage: str
    params: dict
    key: str
    metadata: dict = field(default_factory=dict)

    @property
    def source(self) -> str:
        return SOURCE_SLUG[self.table]

    @property
    def url(self) -> str:
        return url(self.table, self.params)

    def page_path(self, page: int) -> Path:
        return config.ORIGINAL / self.source / self.vintage / f"{self.key}_p{page:03d}.json"

    @property
    def local_path(self) -> Path:
        return self.page_path(1)


def url(table: str, params: dict, *, page_index: int = 1, page_size: int | None = None) -> str:
    """A DWR REST URL with the table's person-free ``fields=``. No API key in the URL:
    the shared session sends it in the ``Token`` header."""
    cfg = config.load_sources_config()
    q = {"format": "json", **params, "pageSize": page_size or cfg.get("page_sizes", {}).get(table, cfg["page_size"]),
         "pageIndex": page_index,
         "fields": ",".join(personal_info.check_fields(FIELDS[table]))}
    return f"{cfg['base_url'].rstrip('/')}/{cfg['endpoints'][table]}?{urlencode(q)}"


def recent_since(today: _dt.date | None = None) -> str:
    """``min-modified`` for the monthly run (MM/DD/YYYY, inside DWR's two-year limit)."""
    today = today or _dt.datetime.now(_dt.UTC).date()
    days = config.load_sources_config()["recent_days"]
    return (today - _dt.timedelta(days=days)).strftime("%m/%d/%Y")


def _mdy(text: str) -> _dt.date:
    month, day, year = (int(x) for x in text.split("/"))
    return _dt.date(year, month, day)


def modified_windows(since: str, today: _dt.date | None = None) -> list[tuple[str, str]]:
    """``since`` → today in ``window_days`` steps, as (min-modified, max-modified).

    DWR answers a one-month window in seconds but a two-year one in minutes or not
    at all (checked 2026-12-09), so the monthly pull asks one window at a time.
    Adjacent windows share their boundary day; ``clean`` keeps one row per key."""
    step = _dt.timedelta(days=config.load_sources_config()["window_days"])
    start = _mdy(since)
    end = (today or _dt.datetime.now(_dt.UTC).date()) + _dt.timedelta(days=1)
    out = []
    while start < end:
        stop = min(start + step, end)
        out.append((start.strftime("%m/%d/%Y"), stop.strftime("%m/%d/%Y")))
        start = stop
    return out


def discover(vintage: str, *, divisions: list[int] | None = None,
             since: str | None = None, today: _dt.date | None = None) -> list[Artifact]:
    """The monthly set: wells and log wells per division, plus levels and picks
    modified since ``since``, one window at a time. Cheap: builds requests, no I/O."""
    cfg = config.load_sources_config()
    since = since or recent_since(today)
    arts = []
    for table in ("wells", "log_wells"):
        for div in divisions or cfg["divisions"]:
            arts.append(Artifact(table, vintage, {"division": div}, f"div{div}"))
    for lo, hi in modified_windows(since, today):
        key = "mod" + _mdy(lo).strftime("%Y%m%d")
        for table in ("levels", "picks"):
            arts.append(Artifact(table, vintage, {"min-modified": lo, "max-modified": hi}, key))
    return arts


def discover_history(vintage: str, well_ids: list[int], log_well_ids: list[int]) -> list[Artifact]:
    """One request per well for the full level history, and per log well for picks."""
    return ([Artifact("levels", vintage, {"wellId": w}, f"well{w}") for w in well_ids]
            + [Artifact("picks", vintage, {"wellId": w}, f"well{w}") for w in log_well_ids])
