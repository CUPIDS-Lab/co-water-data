#!/usr/bin/env python3
"""Regenerate the curated gage seed `data/lookups/sites.csv` (reproducible).

Curated major-river USGS gages across Colorado's basins; official names,
coordinates, elevation, county and period of record come from the USGS Water Data
OGC API (`monitoring-locations` + `time-series-metadata`; the WaterServices site
service it replaced is decommissioned 2027-02-22, #74). Each gage's DWR mirror
(abbrev) — plus the DWR record's own coordinates, county and POR — is resolved live
via the CDSS `usgsSiteId` cross-link. Stdlib-only so it runs without the package env.

Run: python scripts/build_sites_seed.py [--out PATH]
Set CO_WATER_CONTACT (e.g. an email) to add a contact to the User-Agent; set
USGS_API_KEY for a higher USGS rate limit (sent as a header, only to USGS).

Checked 2026-12-09: against the committed seed, the OGC-based build reproduces every
row's name, coordinates, elevation and county; only end_date (snapshot date) moves.

Station-metadata columns (lat/long/elevation_ft/county/start_date/end_date) are
sidecar metadata about each gage; the processed output joins back to this seed by
(source, site_id). DWR's surfacewaterstations record carries no elevation, so each
DWR mirror borrows `elevation_ft` from the USGS gage it re-serves (same physical
gage). See docs/data-dictionary.md ("Station metadata").
"""
import argparse, csv, json, os, re, time, urllib.parse, urllib.request
from pathlib import Path

_contact = os.environ.get("CO_WATER_CONTACT", "").strip()
UA = ("co-water-data/streamflow (CUPIDS Lab; https://github.com/CUPIDS-Lab/co-water-data"
      + (f"; {_contact}" if _contact else "") + ")")
USGS_API_KEY = os.environ.get("USGS_API_KEY", "").strip()
OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
_ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
_ap.add_argument("--out", type=Path,
                 default=Path(__file__).resolve().parent.parent / "data" / "lookups" / "sites.csv")
OUT = _ap.parse_args().out
COLUMNS = ["source", "site_id", "site_name", "basin", "usgs_site_no",
           "latitude", "longitude", "elevation_ft", "county", "start_date",
           "end_date", "notes"]

# Optional CDSS API key (raises rate limits / avoids the 403 throttle) from the
# git-ignored dwr_api.json at the pipeline root. Keyless still works but throttles.
def _cdss_key():
    p = Path(__file__).resolve().parent.parent / "dwr_api.json"
    try:
        if p.exists():
            d = json.loads(p.read_text())
            return d.get("CDSS_API_KEY") or d.get("api_key") or d.get("apiKey") or ""
    except Exception:
        pass
    return ""

CDSS_KEY = _cdss_key()

# (usgs_site_no, basin) — curated mainstem gages, all 8 Colorado basins.
CURATED = [
    ("09058000","Colorado"),("09070500","Colorado"),("09095500","Colorado"),
    ("09163500","Colorado"),("09057500","Colorado"),("09070000","Colorado"),
    ("09085000","Colorado"),
    ("09114500","Gunnison"),("09128000","Gunnison"),("09152500","Gunnison"),
    ("09147500","Gunnison"),
    ("09165000","Dolores-San Miguel"),("09169500","Dolores-San Miguel"),
    ("09172500","Dolores-San Miguel"),
    ("09342500","San Juan"),("09361500","San Juan"),
    ("09304500","White"),
    ("09239500","Yampa-Green"),("09251000","Yampa-Green"),("09260000","Yampa-Green"),
    ("08220000","Rio Grande"),("08251500","Rio Grande"),("08246500","Rio Grande"),
    ("06714000","South Platte"),("06754000","South Platte"),("06764000","South Platte"),
    ("06752000","South Platte"),("06738000","South Platte"),
    ("07091200","Arkansas"),("07094500","Arkansas"),("07099970","Arkansas"),
    ("07124000","Arkansas"),("07106500","Arkansas"),
]

def get(url):
    headers = {"User-Agent": UA}
    if USGS_API_KEY and urllib.parse.urlparse(url).netloc == "api.waterdata.usgs.gov":
        headers["X-Api-Key"] = USGS_API_KEY        # only ever sent to USGS
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.status, r.read().decode("utf-8", "replace")


def get_features(url):
    """GET an OGC API Features query, following the `next` cursor."""
    feats = []
    while url:
        _, body = get(url)
        page = json.loads(body)
        feats.extend(page.get("features", []) or [])
        url = next((ln["href"] for ln in page.get("links", []) if ln.get("rel") == "next"), None)
    return feats


ids = ",".join(f"USGS-{s}" for s, _ in CURATED)

# 1) monitoring-locations: name, coordinates, elevation (vertical_datum), county.
usgs = {}
for f in get_features(f"{OGC}/monitoring-locations/items?" + urllib.parse.urlencode(
        {"f": "json", "id": ids, "limit": 1000})):
    p = f.get("properties", {}) or {}
    no = p.get("monitoring_location_number") or str(f.get("id", "")).removeprefix("USGS-")
    lon, lat = ((f.get("geometry") or {}).get("coordinates") or ["", ""])[:2]
    usgs[no] = {
        "name": re.sub(r"\s+", " ", p.get("monitoring_location_name") or "").strip(),
        "lat": lat, "lon": lon,
        "alt": "" if p.get("altitude") is None else p["altitude"],
        "county": (p.get("county_name") or "").removesuffix(" County").strip(),
    }

# 2) time-series-metadata: daily-mean discharge period of record (begin / end).
for f in get_features(f"{OGC}/time-series-metadata/items?" + urllib.parse.urlencode(
        {"f": "json", "skipGeometry": "true", "limit": 1000, "monitoring_location_id": ids,
         "parameter_code": "00060", "statistic_id": "00003",
         "computation_period_identifier": "Daily"})):
    p = f.get("properties", {}) or {}
    no = str(p.get("monitoring_location_id", "")).removeprefix("USGS-")
    b, e = (p.get("begin") or "")[:10], (p.get("end") or "")[:10]
    if no in usgs:
        cur = usgs[no]
        cur["start"] = min(x for x in [cur.get("start"), b] if x) if (cur.get("start") or b) else ""
        cur["end"] = max(x for x in [cur.get("end"), e] if x) if (cur.get("end") or e) else ""

# 3) DWR mirror per gage (abbrev + the DWR record's own coordinates/county/POR).
dwr = {}
for no, _ in CURATED:
    try:
        u = ("https://dwr.state.co.us/Rest/GET/api/v2/surfacewater/"
             "surfacewaterstations/?format=json&usgsSiteId=" + no)
        if CDSS_KEY:
            u += "&apiKey=" + urllib.parse.quote(CDSS_KEY, safe="")
        st, body = get(u)
        if st == 200:
            rl = json.loads(body).get("ResultList", []) or []
            if rl:
                r = rl[0]
                dwr[no] = {
                    "abbrev": r.get("abbrev"),
                    "name": re.sub(r"\s+", " ", (r.get("stationName") or "")).strip(),
                    "lat": r.get("latitude") or "",
                    "lon": r.get("longitude") or "",
                    "county": (r.get("county") or "").strip().title(),
                    "start": (r.get("startDate") or "")[:10],
                    "end": (r.get("endDate") or "")[:10],
                }
    except Exception as e:
        print("  DWR err", no, e)
    time.sleep(0.3)

rows = []
for no, basin in CURATED:
    u = usgs.get(no)
    if not u:
        continue
    rows.append(["usgs_nwis", no, u["name"], basin, no, u["lat"], u["lon"],
                 u["alt"], u["county"], u.get("start", ""), u.get("end", ""),
                 "USGS stream gage"])
for no, basin in CURATED:
    d = dwr.get(no)
    if not d or not d.get("abbrev"):
        continue
    # DWR's surfacewaterstations has no elevation -> borrow the USGS gage's altitude
    # (the DWR row re-serves the same physical gage).
    elev = usgs.get(no, {}).get("alt", "")
    rows.append(["dwr_cdss", d["abbrev"], d["name"] or usgs.get(no, {}).get("name", ""),
                 basin, no, d["lat"], d["lon"], elev, d["county"], d["start"],
                 d["end"], f"DWR surface-water station; re-serves USGS {no}"])

with open(OUT, "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(COLUMNS)
    w.writerows(rows)
n_u = sum(r[0] == "usgs_nwis" for r in rows); n_d = sum(r[0] == "dwr_cdss" for r in rows)
n_geo = sum(1 for r in rows if r[5] and r[6])
print(f"wrote {OUT.name}: {len(rows)} rows ({n_u} usgs + {n_d} dwr); {n_geo} with coordinates")
