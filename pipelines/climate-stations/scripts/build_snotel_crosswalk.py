#!/usr/bin/env python3
"""Regenerate `data/lookups/snotel_crosswalk.csv` (issue #80).

Matches every CDSS climate station with dataSource = NRCS to the NRCS AWDB station
(SNOTEL or snow course) that the snowpack pipeline (#11) pulls directly. The
matching rules and distance thresholds live in `climate_stations.crosswalk`.
Stdlib-only, like the seed builders, so it runs without the package env.

  python scripts/build_snotel_crosswalk.py
  python scripts/build_snotel_crosswalk.py --cdss-catalog catalog.json --awdb sntl.json snow.json

The CDSS catalog is one request (about 5.6 MB). Anonymous DWR access works but
shares a daily limit; a CDSS key in $CDSS_API_KEY or a git-ignored dwr_api.json is
sent in the `Token` header, only to dwr.state.co.us. AWDB needs no key. The
--cdss-catalog / --awdb options rebuild from saved responses instead.
"""
import argparse
import csv
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from climate_stations import crosswalk  # stdlib-only module, importable without the env

UA = "co-water-data/1.0 (research data pipeline; https://github.com/CUPIDS-Lab/co-water-data)"
CDSS = ("https://dwr.state.co.us/Rest/GET/api/v2/climatedata/climatestations/"
        "?format=json&pageSize=50000&pageIndex=1")
AWDB = ("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/stations"
        "?stationTriplets=*:CO:{network}&activeOnly=false")
OUT = ROOT / "data" / "lookups" / "snotel_crosswalk.csv"
CLIMATE_SEED = ROOT / "data" / "lookups" / "stations.csv"
SNOWPACK_SEED = ROOT.parent / "snowpack" / "data" / "lookups" / "sites.csv"


def _cdss_key():
    key = os.environ.get("CDSS_API_KEY", "")
    p = ROOT / "dwr_api.json"
    if not key and p.exists():
        try:
            key = json.loads(p.read_text()).get("CDSS_API_KEY", "")
        except (ValueError, AttributeError):
            key = ""
    return key


def get_json(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=180) as r:
        body = r.read().decode("utf-8", "replace")
    data = json.loads(body)
    if isinstance(data, str):  # DWR reports limits as a JSON string body
        raise SystemExit(f"CDSS refused the request: {data}")
    return data


def load_json(path):
    return json.loads(Path(path).read_text())


def seed_column(path, column):
    if not path.exists():
        return set()
    with open(path, newline="") as fh:
        return {row[column] for row in csv.DictReader(fh) if row.get(column)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cdss-catalog", help="saved CDSS climatestations JSON response")
    ap.add_argument("--awdb", nargs="+", help="saved AWDB stations JSON response(s)")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    if args.cdss_catalog:
        catalog = load_json(args.cdss_catalog)
    else:
        key = _cdss_key()
        catalog = get_json(CDSS, {"Token": key} if key else None)
    catalog = catalog.get("ResultList", []) if isinstance(catalog, dict) else catalog

    if args.awdb:
        awdb = [s for p in args.awdb for s in load_json(p)]
    else:
        awdb = [s for net in ("SNTL", "SNOW") for s in get_json(AWDB.format(network=net))]

    rows = crosswalk.build_crosswalk(
        catalog, awdb,
        snowpack_seed=seed_column(SNOWPACK_SEED, "site_id"),
        climate_seed=seed_column(CLIMATE_SEED, "site_id"))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=crosswalk.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    methods = {}
    for r in rows:
        methods[r["match_method"]] = methods.get(r["match_method"], 0) + 1
    nets = {}
    for r in rows:
        nets[r["awdb_network"] or "-"] = nets.get(r["awdb_network"] or "-", 0) + 1
    only = crosswalk.awdb_unmatched(rows, awdb)
    print(f"CDSS NRCS stations: {len(rows)} · by AWDB network {nets} · by method {methods}")
    print(f"AWDB CO stations with no CDSS record: {len(only)} "
          f"({sum(s.get('networkCode') == 'SNTL' for s in only)} SNOTEL, "
          f"{sum(s.get('networkCode') == 'SNOW' for s in only)} snow courses)")
    print(f"wrote {out}: {len(rows)} rows")


if __name__ == "__main__":
    main()
