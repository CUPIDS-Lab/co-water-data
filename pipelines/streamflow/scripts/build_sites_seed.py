#!/usr/bin/env python3
"""Regenerate the gage seed `data/lookups/sites.csv` by enumeration (#76).

The seed lists every Colorado station with a daily-discharge record from both
sources, each with a `scope` (`in` / `deferred:<reason>` / `out:<reason>`) and a
`status` (`active` / `discontinued`). The rule itself lives in
`streamflow.scope` (pure, unit-tested); this script only fetches the catalogs:

1. USGS Water Data OGC API `time-series-metadata`: every daily-mean discharge
   series (00060/00003) in a Colorado bounding box -> the candidate gages and their
   period of record.
2. USGS `monitoring-locations` for those gages (in batches): name, coordinates,
   altitude, county, site type and hydrologic unit; only `state_code=08` is kept.
3. CDSS `surfacewaterstations` (one call): every DWR-served station, with its
   operator (`dataSource`), USGS cross-link, coordinates, period of record and
   DWR division / water district (#122).
4. CDSS `telemetrystation` (one call): DWR's own `stationType` for active stations
   (Stream Gage / Diversion Structure / Storage Structure), used to classify
   stations USGS does not type.
5. `data/lookups/station_class_review.csv`: hand-reviewed classes that override 2-4.

Both CDSS calls name their columns with `fields=` (`scope.DWR_STATION_FIELDS`,
`scope.DWR_TELEMETRY_FIELDS`; GOVERNANCE.md rule 1). Four CDSS calls at most and about ten USGS calls; no key is needed. Set
CDSS_API_KEY (sent only to dwr.state.co.us, as the `Token` header) or
USGS_API_KEY (sent only to api.waterdata.usgs.gov, as `X-Api-Key`) to raise the
rate limits. Set CO_WATER_CONTACT to add a contact to the User-Agent.

CDSS lists some stations with no `abbrev` (almost all are USGS gages DWR lists
without serving them). The daily endpoint is keyed by `abbrev`, so they cannot be
pulled from CDSS; the USGS record covers them. The script reports their count.

`--raw-dir DIR` saves each catalog response there (and reuses a saved one instead
of fetching it again), so a build can be repeated or audited from the exact
catalogs it used, and so a build does not spend the anonymous CDSS daily limit twice.

Run: uv run python scripts/build_sites_seed.py [--out PATH] [--as-of YYYY-MM-DD] [--raw-dir DIR]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PIPELINE / "src"))
sys.path.insert(0, str(PIPELINE.parent / "_core" / "src"))

import pandas as pd

from streamflow import config, scope

_contact = os.environ.get("CO_WATER_CONTACT", "").strip()
UA = ("co-water-data/streamflow (research data pipeline; https://github.com/CUPIDS-Lab/co-water-data"
      + (f"; {_contact}" if _contact else "") + ")")
USGS_HOST, CDSS_HOST = "api.waterdata.usgs.gov", "dwr.state.co.us"
OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
CDSS = "https://dwr.state.co.us/Rest/GET/api/v2"
CO_BBOX = "-109.1,36.9,-102.0,41.05"     # Colorado plus a margin; state_code filters after
BATCH = 150                               # monitoring-location ids per request
REVIEW_CSV = config.LOOKUPS / "station_class_review.csv"


def get_json(url: str) -> dict:
    headers = {"User-Agent": UA}
    host = urllib.parse.urlparse(url).hostname
    if host == USGS_HOST and config.USGS_API_KEY:
        headers["X-Api-Key"] = config.USGS_API_KEY          # only ever sent to USGS
    if host == CDSS_HOST and config.CDSS_API_KEY:
        headers["Token"] = config.CDSS_API_KEY              # only ever sent to CDSS
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        time.sleep(5 * 2 ** attempt)
    raise RuntimeError("unreachable")


def ogc_features(url: str) -> list[dict]:
    """GET an OGC API Features query, following the `next` cursor."""
    feats: list[dict] = []
    while url:
        page = get_json(url)
        feats.extend(page.get("features", []) or [])
        url = next((ln["href"] for ln in page.get("links", []) if ln.get("rel") == "next"), None)
        time.sleep(0.5)
    return feats


def cdss_results(path: str, fields: list[str]) -> list[dict]:
    """GET a CDSS catalog (named columns only), following its PageNumber/PageCount pages."""
    out, page, count = [], 1, 1
    while page <= count:
        body = get_json(f"{CDSS}/{path}?format=json&pageSize=50000&pageIndex={page}"
                        f"&fields={','.join(fields)}")
        out.extend(body.get("ResultList", []) or [])
        count, page = int(body.get("PageCount") or 1), page + 1
        time.sleep(1)
    return out


def cached(raw_dir: Path | None, name: str, fetch) -> list[dict]:
    """``fetch()`` once, saved as ``raw_dir/name.json``; reuse the file if it exists."""
    path = raw_dir / f"{name}.json" if raw_dir else None
    if path and path.exists():
        print(f"  {name}: reusing {path}")
        return json.loads(path.read_text())
    data = fetch()
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=config.SITES_CSV)
    ap.add_argument("--as-of", type=dt.date.fromisoformat, default=dt.date.today(),
                    help="date the active/discontinued status is measured from (default today)")
    ap.add_argument("--raw-dir", type=Path, default=None,
                    help="save the catalog responses here, and reuse ones already saved")
    args = ap.parse_args()
    raw = args.raw_dir

    series = cached(raw, "usgs_series", lambda: ogc_features(
        f"{OGC}/time-series-metadata/items?" + urllib.parse.urlencode({
            "f": "json", "skipGeometry": "true", "limit": 10000, "bbox": CO_BBOX,
            "parameter_code": "00060", "statistic_id": "00003",
            "computation_period_identifier": "Daily"})))
    ids = sorted({str(f["properties"]["monitoring_location_id"]) for f in series})
    print(f"USGS: {len(series)} daily discharge series at {len(ids)} locations in the box")

    def locations_fetch() -> list[dict]:
        out: list[dict] = []
        for i in range(0, len(ids), BATCH):
            out += ogc_features(f"{OGC}/monitoring-locations/items?" + urllib.parse.urlencode(
                {"f": "json", "limit": 1000, "id": ",".join(ids[i:i + BATCH])}))
        return out

    locations = cached(raw, "usgs_locations", locations_fetch)
    stations = cached(raw, "dwr_stations",
                      lambda: cdss_results("surfacewater/surfacewaterstations/",
                                           scope.DWR_STATION_FIELDS))
    telemetry = cached(raw, "dwr_telemetry",
                       lambda: cdss_results("telemetrystations/telemetrystation/",
                                            scope.DWR_TELEMETRY_FIELDS))
    no_abbrev = [r for r in stations if not r.get("abbrev")]
    print(f"CDSS: {len(stations)} surface-water stations ({len(no_abbrev)} without an abbrev, "
          f"{sum(r.get('dataSource') == 'USGS' for r in no_abbrev)} of them USGS gages; not listed), "
          f"{len(telemetry)} telemetry stations")

    review = pd.read_csv(REVIEW_CSV, dtype=str) if REVIEW_CSV.exists() else None
    seed = scope.build_seed(locations, series, stations, telemetry, review, as_of=args.as_of)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    seed.to_csv(args.out, index=False, lineterminator="\n")

    print(f"wrote {args.out.name}: {len(seed)} rows "
          f"({(seed.source == 'usgs_nwis').sum()} usgs + {(seed.source == 'dwr_cdss').sum()} dwr)")
    print(scope.summarize(seed).to_string(index=False))
    if review is not None:
        missing = set(zip(review.source, review.site_id)) - set(zip(seed.source, seed.site_id))
        if missing:
            print(f"warning: {len(missing)} reviewed station(s) not in the catalogs: {sorted(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
