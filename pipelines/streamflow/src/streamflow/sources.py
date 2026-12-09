"""Source registry: the contract every streamflow source obeys.

Two sources, multi-source from day one (issue #10) — mirroring the
``reservoir-storage`` pipeline's state + federal split:

- ``usgs_nwis`` — USGS National Water Information System daily values (federal;
  the national streamflow record, deepest history), retrieved through the USGS
  Water Data OGC API since WaterServices is decommissioned 2027-02-22 (#74).
- ``dwr_cdss`` — CO DWR / CDSS surface-water daily time series (state).

The ``discover`` / ``ingest`` split (BoulderPublicData convention): ``discover``
is online — it asks "what time series are available?" and yields one
:class:`Artifact` per (gage × variable) request, with the fully-built API URL.
``fetch.py`` performs the downloads. ``ingest`` is offline — it reads a saved
response from ``data/original/`` and dispatches to the matching parser.

⚠️ OVERLAP, not redundancy: DWR frequently re-serves the USGS gage (its
``dataSource`` is literally ``USGS``). The same physical gage therefore appears
under BOTH source slugs, joined by ``usgs_site_no`` in ``sites.csv``. ``source``
is in the composite key, so the two stay distinct rows; the concept catalog
caveats how to compare them (``data/lookups/concepts.yaml``).
"""
from __future__ import annotations

import datetime as _dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator
from urllib.parse import urlencode

import pandas as pd

from streamflow import config


def _today_mmddyyyy() -> str:
    return _dt.date.today().strftime("%m/%d/%Y")


@dataclass
class Artifact:
    """One downloadable unit from upstream (here: one API response)."""

    source: str
    vintage: str
    url: str
    local_path: Path
    metadata: dict = field(default_factory=dict)


class Source(ABC):
    name: str            # registry slug; matches data/original/<name>/
    label: str           # human-readable
    license: str         # source's own license (propagated to provenance)

    @abstractmethod
    def discover(self, sites: set[str] | None = None, tier: str = "active", *,
                 since: _dt.date | None = None,
                 divisions: set[str] | None = None) -> Iterator[Artifact]:
        """Enumerate available artifacts upstream. Cheap; builds URLs, no downloads.

        ``sites`` optionally restricts to a subset of ``site_id`` values (the
        sampling hook — a handful of gages for a fast end-to-end run). ``tier``
        (``active``, the default / ``discontinued`` / ``all``) picks the refresh
        tier when no ``sites`` are given; see :meth:`_stations`. ``divisions``
        keeps the stations in those DWR water divisions (the backfill batches, #128).

        ``since`` asks for a recent window instead of the full period of record
        (the monthly refresh, #128). A windowed artifact is saved under its own
        file name (``…_since<YYYYMMDD>.json``), so it never stands in for a saved
        full-history file or the other way round."""

    @abstractmethod
    def ingest(self, artifact: Artifact) -> pd.DataFrame:
        """Read the local saved response and return a canonical-schema frame."""

    # shared helper -----------------------------------------------------------
    def _stations(self, sites: set[str] | None = None, tier: str = "active",
                  divisions: set[str] | None = None) -> pd.DataFrame:
        """This source's gages from the seed (``data/lookups/sites.csv``).

        Without ``sites``: the gages whose ``scope`` is ``in`` (the #76 rule; see
        ``streamflow.scope``), narrowed to one refresh ``tier`` — ``active`` (the
        monthly refresh), ``discontinued`` (the one-off historical extract) or
        ``all``.

        With ``sites``: exactly those gages, whatever their scope or tier, so an
        explicit request for a deferred or discontinued station is honored.
        ``sites`` matches ``site_id`` OR ``usgs_site_no``, so a USGS site number
        selects BOTH that USGS gage and the DWR station cross-linked to it (the two
        sources use different id namespaces: USGS numbers vs DWR abbrevs).

        ``divisions`` then keeps the stations whose DWR ``division`` is listed. Only
        DWR stations carry a division, so it selects no USGS gage."""
        if tier not in TIERS:
            raise ValueError(f"tier must be one of {TIERS}, not {tier!r}")
        seed = pd.read_csv(config.SITES_CSV, dtype=str, keep_default_na=False)
        sub = seed[seed["source"] == self.name]
        if sites:
            keep = sub["site_id"].isin(sites) | sub["usgs_site_no"].isin(sites)
            sub = sub[keep]
        else:
            sub = sub[sub["scope"] == "in"]
            if tier != "all":
                sub = sub[sub["status"] == tier]
        if divisions:
            sub = sub[sub["division"].isin(divisions)]
        return sub.copy()


def _suffix(since: _dt.date | None) -> str:
    """File-name suffix of a windowed artifact (empty for the full period of record)."""
    return f"_since{since:%Y%m%d}" if since else ""


#: Refresh tiers (the seed's ``status`` values, plus ``all``).
TIERS = ("active", "discontinued", "all")


# ─────────────────────────────────────────────────────────────────────────────
class UsgsNwis(Source):
    """USGS NWIS daily discharge, via the USGS Water Data OGC API.

    The legacy WaterServices ``dv`` service is decommissioned on 2027-02-22 (#74),
    so retrieval uses ``api.waterdata.usgs.gov/ogcapi`` (vintage ``ogcapi``). The
    slug stays ``usgs_nwis`` because the record is the same; only the API changed.
    Raw files saved under the legacy vintage (``current``) still ingest through the
    legacy parser, so an old cache can be rebuilt without re-downloading.
    """

    name = "usgs_nwis"
    label = "USGS National Water Information System (api.waterdata.usgs.gov OGC API)"
    license = "Public domain (U.S. federal — USGS)"

    #: vintage -> parser module under ``streamflow.parsers``
    PARSERS = {"ogcapi": "usgs_waterdata", "current": "usgs_nwis"}

    def discover(self, sites: set[str] | None = None, tier: str = "active", *,
                 since: _dt.date | None = None,
                 divisions: set[str] | None = None) -> Iterator[Artifact]:
        cfg = config.load_sources_config()[self.name]
        vintage = cfg.get("vintage", "ogcapi")
        base = cfg["base_url"].rstrip("/")
        endpoint = cfg["daily_endpoint"].strip("/")      # collections/daily/items
        params_for = cfg["parameters"]                   # {"discharge_cfs": "00060"}
        stat_id = cfg.get("statistic_id", "00003")       # daily mean
        limit = int(cfg.get("page_limit", 50000))
        start, end = cfg.get("start_date") or "", cfg.get("end_date") or ""
        if since:                                        # the monthly recent window (#128)
            start = since.isoformat()
        for _, row in self._stations(sites, tier, divisions).iterrows():
            for variable, param_cd in params_for.items():
                q = {
                    "f": "json",
                    "monitoring_location_id": f"USGS-{row['site_id']}",  # e.g. USGS-09095500
                    "parameter_code": param_cd,          # 00060 = discharge
                    "statistic_id": stat_id,             # 00003 = daily mean
                    "limit": limit,
                    "skipGeometry": "true",              # the point repeats on every row
                }
                if start or end:                         # omitted = full period of record
                    q["time"] = f"{start or '..'}/{end or '..'}"
                url = f"{base}/{endpoint}?{urlencode(q)}"
                local = config.ORIGINAL / self.name / vintage / f"{row['site_id']}_{param_cd}{_suffix(since)}.json"
                yield Artifact(self.name, vintage, url, local,
                               {"site_id": row["site_id"], "site_name": row["site_name"],
                                "variable": variable, "param_cd": param_cd})

    def parser_module_for(self, artifact: Artifact) -> str:
        """The parser for this artifact's vintage (also recorded in provenance)."""
        try:
            return f"streamflow.parsers.{self.PARSERS[artifact.vintage]}"
        except KeyError:
            raise ValueError(f"no usgs_nwis parser for vintage {artifact.vintage!r}; "
                             f"known: {sorted(self.PARSERS)}") from None

    def ingest(self, artifact: Artifact) -> pd.DataFrame:
        import importlib
        parser = importlib.import_module(self.parser_module_for(artifact))
        return parser.parse(artifact.local_path, artifact)


# ─────────────────────────────────────────────────────────────────────────────
class DwrCdss(Source):
    name = "dwr_cdss"
    label = "Colorado DWR / CDSS surface water (HydroBase REST API v2)"
    license = "Public / 'as-is' (Colorado DWR; no warranty, indemnification)"

    def discover(self, sites: set[str] | None = None, tier: str = "active", *,
                 since: _dt.date | None = None,
                 divisions: set[str] | None = None) -> Iterator[Artifact]:
        cfg = config.load_sources_config()[self.name]
        base = cfg["base_url"].rstrip("/")
        endpoint = cfg["timeseries_endpoint"]            # surfacewater/surfacewatertsday/
        params_for = cfg["parameters"]                   # {"discharge_cfs": "Streamflow"}
        page_size = cfg.get("page_size", 50000)
        # FULL HISTORY per gage. Surface-water daily uses min-measDate / max-measDate
        # (MM/DD/YYYY) — NOT startDate/endDate (that endpoint quirk differs from the
        # telemetry endpoint the reservoir pipeline used). CDSS clamps to each
        # station's period of record.
        start = cfg.get("start_date") or "01/01/1900"
        end = cfg.get("end_date") or _today_mmddyyyy()
        if since:                                        # the monthly recent window (#128)
            start = since.strftime("%m/%d/%Y")
        for _, row in self._stations(sites, tier, divisions).iterrows():
            for variable, meas_type in params_for.items():
                q = {
                    "format": "json",
                    "abbrev": row["site_id"],            # CDSS station abbreviation (e.g. CLAFORCO)
                    "measType": meas_type,               # "Streamflow" (confirmed live)
                    "min-measDate": start,               # MM/DD/YYYY
                    "max-measDate": end,
                    "pageSize": page_size,
                }
                # The CDSS key goes in the session's Token header, never in the URL
                # (the URL is recorded as source_url in provenance.csv).
                url = f"{base}/{endpoint}?{urlencode(q)}"
                local = config.ORIGINAL / self.name / "current" / f"{row['site_id']}_{meas_type}{_suffix(since)}.json"
                yield Artifact(self.name, "current", url, local,
                               {"site_id": row["site_id"], "site_name": row["site_name"],
                                "variable": variable, "meas_type": meas_type})

    def ingest(self, artifact: Artifact) -> pd.DataFrame:
        from streamflow.parsers import dwr_cdss
        return dwr_cdss.parse(artifact.local_path, artifact)


# The registry. ``config.get_sources()`` instantiates these.
SOURCES: dict[str, type[Source]] = {
    UsgsNwis.name: UsgsNwis,
    DwrCdss.name: DwrCdss,
}
