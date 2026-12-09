#!/usr/bin/env python3
"""Build the reservoir capacity seed `data/lookups/reservoir_capacities.csv` (#134).

One row per reservoir in `data/lookups/reservoirs.csv`, with the storage capacity
of the dam that impounds it, from two public, authoritative registers:

* **CO DWR Dam Safety** (`damsafety/damsafetydaminfojd`, jurisdictional dams, one
  CDSS REST call): the State's dam id, dam name, `normalStorage` (acre-ft at the
  normal pool), and the dam's National Inventory of Dams (NID) number. Federal dams
  in Colorado (Blue Mesa, Granby, Pueblo, ...) are in it too.
* **USACE National Inventory of Dams** (`https://nid.sec.usace.army.mil/api/dams/
  <NID ID>/inventory`, one call per dam, no key): `maxStorage`, the storage below
  the maximum attainable water surface **including surcharge (flood) storage**,
  and `normalStorage`.

`capacity_af` is the NID `maxStorage`: the most water the reservoir can physically
hold with the dam intact (where NID leaves `maxStorage` blank, its `nidStorage`,
which NID defines as the larger of the maximum and normal storage). `reservoir.screen` removes storage values above it (plus
a margin, see `screen.CAPACITY_TOLERANCE`). The normal-pool storage is recorded for
context but is not a ceiling: flood-control reservoirs (Bear Creek, Chatfield,
Cherry Creek) hold far more than their normal pool during a flood.

Matching a reservoir to its dam:

1. `DAM_OVERRIDES` below (reviewed by hand; each line says why).
2. DWR reservoirs: the CDSS telemetry station's `wdid` equals the dam record's
   `wdid` (active dams only; the largest normal storage when a reservoir has
   several dams or dikes).
3. Otherwise the reservoir gets no capacity and is not screened by capacity.

Every match was checked against the observed storage of the 2026-12-09 keyed
build (the largest reading of each series against `capacity_af`); see
`docs/data-dictionary.md`. Only dam ids, dam names and storage figures are
recorded: the CDSS requests name their columns, so Dam Safety owner and contact
fields are never downloaded (issue #93).

Idempotent: re-running rewrites the file from the current registers (the
`retrieved` column records the date). Stdlib only.
Run: python scripts/build_reservoir_capacities.py [--cdss-dir DIR]
(`CDSS_API_KEY`, if set, is sent in the CDSS `Token` header; the two CDSS calls
work without it.)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "co-water-data/1.0 (research data pipeline; https://github.com/CUPIDS-Lab/co-water-data)"
ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "lookups" / "reservoirs.csv"
OUT = ROOT / "data" / "lookups" / "reservoir_capacities.csv"
CDSS = "https://dwr.state.co.us/Rest/GET/api/v2"
NID = "https://nid.sec.usace.army.mil/api/dams/{nid_id}/inventory"

# Reviewed matches: reservoir_id -> ("dwr", Dam Safety dam id) or ("nid", NID id).
# Used where the telemetry WDID is absent from, or wrong in, the Dam Safety list.
DAM_OVERRIDES: dict[str, tuple[str, str]] = {
    # DWR stations whose WDID is not on a Dam Safety record (matched by name and
    # location: the dam is within 1 km of the station unless noted).
    "0803405C": ("dwr", "075310"),   # MAIN (Big Osner)
    "0803406B": ("dwr", "075309"),   # EAST (Little Osner)
    "0803407B": ("dwr", "075311"),   # SMITH
    "70RRESCO": ("dwr", "010737"),   # 70 RANCH
    "ADORESCO": ("dwr", "170101"),   # ADOBE CREEK (Blue Lake); station 4.7 km up the lake
    "BASRESCO": ("dwr", "300151"),   # RIDGES BASIN (Lake Nighthorse)
    "BCRRESCO": ("dwr", "090112"),   # BEAR CREEK (USACE flood-control dam)
    "BERRESCO": ("dwr", "090102"),   # BEERS SISTERS LAKE
    "BRERESCO": ("dwr", "170113"),   # BRETT GRAY
    "BVRWP2CO": ("dwr", "120101"),   # BRUSH HOLLOW
    "CARTERCO": ("dwr", "040106"),   # CARTER LAKE DAM #1
    "CLRRESCO": ("dwr", "110102"),   # CLEAR CREEK
    "COTRESCO": ("dwr", "110122"),   # COTTONWOOD LAKE (Chaffee County)
    "CTWRESCO": ("dwr", "090110"),   # CARMODY (other names: Cottonwood Lake, Kendrick Lake #1)
    "FLARESCO": ("dwr", "040124"),   # FLATIRON
    "GEOLAKCO": ("dwr", "070132"),   # GEORGETOWN
    "GRARESCO": ("dwr", "510108"),   # GRANBY
    "GROSRECO": ("dwr", "060211"),   # GROSS
    "GUARESCO": ("dwr", "070318"),   # GUANELLA
    "HOLRESCO": ("dwr", "170136"),   # HOLBROOK
    "IDSRESCO": ("dwr", "070111"),   # IDAHO SPRINGS
    "JBRRESCO": ("dwr", "070313"),   # WESTMINSTER LAKE (Jim Baker Reservoir; same point)
    "KENRESCO": ("dwr", "095223"),   # KENDRICK
    "LAKMINCO": ("dwr", "140134"),   # LAKE MINNEQUA
    "LBBRESCO": ("dwr", "070102"),   # LOWER BEAVER BROOK
    "LEVRESCO": ("dwr", "060131"),   # LEGGETT & HILLCREST (Valmont; shared storage)
    "LONRESCO": ("dwr", "330107"),   # LONG HOLLOW
    "MARYLACO": ("dwr", "040204"),   # MARYS LAKE #1 (C-BT)
    "MCPRESCO": ("dwr", "710106"),   # MCPHEE RESERVOIR
    "MTELFBCO": ("dwr", "110203"),   # MOUNT ELBERT FOREBAY
    "NSARESCO": ("dwr", "110115"),   # NORTH FORK (Chaffee County)
    "OHVRRSCO": ("dwr", "110113"),   # O HAVER LAKE
    "PINRESCO": ("dwr", "040207"),   # RATTLESNAKE (Pinewood Lake's dam, C-BT)
    "RHSRESCO": ("dwr", "080450"),   # RUETER HESS
    "RIORESCO": ("dwr", "200137"),   # RIO GRANDE
    "SHLAKECO": ("dwr", "020636"),   # COAL RIDGE WASTE DAM #2 (Sand Hill Lake; larger of 2)
    "SKGRESCO": ("dwr", "120215"),   # SKAGUAY
    "SPIRESCO": ("dwr", "230304"),   # SPINNEY MOUNTAIN
    "STRRESCO": ("dwr", "080401"),   # STRONTIA SPRINGS
    "TURQLACO": ("dwr", "110121"),   # SUGARLOAF (Turquoise Lake)
    "UBBRESCO": ("dwr", "070103"),   # UPPER BEAVER BROOK
    "VICBPRCO": ("dwr", "120102"),   # BISON PARK
    "VICRESCO": ("dwr", "120218"),   # VICTOR #2
    "WRDRESCO": ("dwr", "090201"),   # WARD #1
    # DWR stations whose WDID points at the wrong Dam Safety record.
    "DOURESCO": ("dwr", "170242"),   # DOUGLAS RESERVOIR (WDID record is GORDON, breached)
    "HOMRESCO": ("dwr", "370109"),   # HOMESTAKE PROJECT (WDID record is HOMESTAKE CREEK, never built)
    "CASRESCO": ("dwr", "300105"),   # TERMINAL (Electra Lake); WDID record is CASCADE #3, a 25 af forebay
    # Reclamation RISE reservoirs (no WDID): the dam, by name and location.
    "blue-mesa": ("dwr", "620102"),
    "carter": ("dwr", "040106"),
    "crystal": ("dwr", "620106"),
    "flaming-gorge": ("nid", "UT10121"),   # Flaming Gorge Dam, Utah
    "granby": ("dwr", "510108"),
    "horsetooth": ("dwr", "030208"),
    "lake-estes": ("dwr", "040134"),       # OLYMPUS
    "marys-lake": ("dwr", "040204"),
    "mcphee": ("dwr", "710106"),
    "morrow-point": ("dwr", "620111"),
    "navajo": ("nid", "NM00120"),          # Navajo Dam, New Mexico
    "pinewood": ("dwr", "040207"),         # RATTLESNAKE
    "powell": ("nid", "AZ10307"),          # Glen Canyon Dam, Arizona
    "pueblo": ("dwr", "140133"),
    "ruedi": ("dwr", "380136"),
    "shadow-mountain": ("dwr", "510123"),
    "taylor-park": ("dwr", "590109"),
    "turquoise": ("dwr", "110121"),        # SUGARLOAF
    "twin-lakes": ("dwr", "110118"),
    "willow-creek": ("dwr", "510128"),
}

# Reservoirs whose recent record sits above every register figure for years: the
# register is out of date, not the gauge, so they get no capacity (not screened).
REGISTER_BELOW_RECORD = {
    "COTRESCO": ("register 120-125 af; daily storage 115-140 af in most years since 2013 "
                 "(above 137 af on 876 days); not screened"),
    "TARRESCO": ("register 1,580-1,647 af; daily storage up to 1,800-2,200 af in most years "
                 "2005-2021 (above 1,812 af on 337 days); not screened"),
}

COLUMNS = ["source", "reservoir_id", "reservoir_name", "dwr_dam_id", "nid_id", "dam_name",
           "match", "dwr_normal_storage_af", "nid_normal_storage_af", "nid_max_storage_af",
           "nid_storage_af", "capacity_af", "capacity_basis", "notes", "retrieved"]


def get_json(url: str, *, cdss: bool = False):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if cdss and os.environ.get("CDSS_API_KEY"):
        headers["Token"] = os.environ["CDSS_API_KEY"]
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


# Only these columns are requested (GOVERNANCE.md rule 1, #93): no owner or contact.
STATION_FIELDS = ("abbrev", "parameter", "wdid")
DAM_FIELDS = ("damId", "damName", "wdid", "physicalStatus", "normalStorage", "nidId")
STATIONS_URL = (f"{CDSS}/telemetrystations/telemetrystation/?format=json"
                f"&parameter=STORAGE&pageSize=50000&fields={','.join(STATION_FIELDS)}")
DAMS_URL = (f"{CDSS}/damsafety/damsafetydaminfojd/?format=json&pageSize=50000"
            f"&fields={','.join(DAM_FIELDS)}")


def _cdss(url: str, saved: Path | None):
    """A CDSS response: fetched, or read from a saved copy of the same URL's
    response (``--cdss-dir``; CDSS answers 403 once its daily limit is spent)."""
    if saved is not None:
        return json.loads(saved.read_text())
    return get_json(url, cdss=True)


def station_wdids(saved: Path | None = None) -> dict[str, str]:
    """CDSS telemetry station abbrev -> WDID (STORAGE stations)."""
    return {r["abbrev"]: r["wdid"] for r in _cdss(STATIONS_URL, saved).get("ResultList", [])
            if r.get("abbrev") and r.get("wdid") and r.get("parameter") == "STORAGE"}


def dam_safety(saved: Path | None = None) -> list[dict]:
    """Jurisdictional dams: id, name, WDID, status, normal storage, NID number only."""
    return [{k: r.get(k) for k in DAM_FIELDS}
            for r in _cdss(DAMS_URL, saved).get("ResultList", [])]


def nid_inventory(nid_id: str) -> dict:
    """NID name, maxStorage and normalStorage for one dam ({} if not found)."""
    for attempt in range(4):
        try:
            d = get_json(NID.format(nid_id=nid_id))
            return {"name": d.get("name"), "maxStorage": d.get("maxStorage"),
                    "normalStorage": d.get("normalStorage"), "nidStorage": d.get("nidStorage")}
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return {}
            time.sleep(2 ** attempt)
        except urllib.error.URLError:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"NID inventory for {nid_id} failed after 4 attempts")


def _num(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return str(int(f)) if f == int(f) else f"{f:.1f}"


def resolve(row: dict, wdids: dict, by_id: dict, by_wdid: dict) -> tuple[dict | None, str, str]:
    """(dam safety record or None, NID id, match method) for one seed row."""
    rid = row["reservoir_id"]
    if rid in DAM_OVERRIDES:
        kind, ident = DAM_OVERRIDES[rid]
        if kind == "nid":
            return None, ident, "reviewed (NID)"
        dam = by_id[ident]
        return dam, (f"CO{dam['nidId']}" if dam.get("nidId") else ""), "reviewed (Dam Safety)"
    if row["source"] == "dwr_cdss":
        dams = [d for d in by_wdid.get(wdids.get(rid), []) if d.get("physicalStatus") == "Active"]
        if dams:
            dam = max(dams, key=lambda d: d.get("normalStorage") or 0)
            return dam, (f"CO{dam['nidId']}" if dam.get("nidId") else ""), "WDID"
    return None, "", ""


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cdss-dir", type=Path, default=None,
                    help="read the two CDSS responses from telemetrystation.json and "
                         "damsafetydaminfojd.json in this directory instead of fetching them")
    args = ap.parse_args(argv)
    seed = list(csv.DictReader(SEED.open()))
    print("CDSS: telemetry station WDIDs + Dam Safety jurisdictional dams ...")
    d = args.cdss_dir
    wdids = station_wdids(d / "telemetrystation.json" if d else None)
    dams = dam_safety(d / "damsafetydaminfojd.json" if d else None)
    by_id = {d["damId"]: d for d in dams}
    by_wdid: dict[str, list[dict]] = {}
    for d in dams:
        if d.get("wdid"):
            by_wdid.setdefault(d["wdid"], []).append(d)
    missing = sorted({v[1] for v in DAM_OVERRIDES.values() if v[0] == "dwr"} - set(by_id))
    if missing:
        raise SystemExit(f"Dam Safety ids in DAM_OVERRIDES no longer listed: {missing}")

    today = dt.datetime.now(dt.UTC).date().isoformat()
    out, nid_cache = [], {}
    for row in seed:
        dam, nid_id, match = resolve(row, wdids, by_id, by_wdid)
        nid = {}
        if nid_id:
            if nid_id not in nid_cache:
                nid_cache[nid_id] = nid_inventory(nid_id)
                time.sleep(0.2)
            nid = nid_cache[nid_id]
        max_af, nid_af = _num(nid.get("maxStorage")), _num(nid.get("nidStorage"))
        nid_norm = _num(nid.get("normalStorage"))
        dwr_norm = _num(dam.get("normalStorage")) if dam else ""
        figures = {"NID maxStorage": max_af, "NID nidStorage": nid_af,
                   "NID normalStorage": nid_norm, "DWR normalStorage": dwr_norm}
        figures = {k: float(v) for k, v in figures.items() if v and float(v) > 0}
        cap = basis = note = ""
        if row["reservoir_id"] in REGISTER_BELOW_RECORD:
            note = REGISTER_BELOW_RECORD[row["reservoir_id"]]
        elif figures:
            basis = max(figures, key=figures.get)
            cap = _num(figures[basis])
        out.append({
            "source": row["source"], "reservoir_id": row["reservoir_id"],
            "reservoir_name": row["reservoir_name"],
            "dwr_dam_id": dam["damId"] if dam else "", "nid_id": nid_id if nid else "",
            "dam_name": (dam["damName"] if dam else (nid.get("name") or "")),
            "match": match,
            "dwr_normal_storage_af": dwr_norm, "nid_normal_storage_af": nid_norm,
            "nid_max_storage_af": max_af, "nid_storage_af": nid_af,
            "capacity_af": cap, "capacity_basis": basis, "notes": note,
            "retrieved": today,
        })

    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    n_cap = sum(bool(r["capacity_af"]) for r in out)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} reservoirs, {n_cap} with a capacity")
    for r in out:
        if not r["capacity_af"]:
            print(f"  no capacity: {r['source']} {r['reservoir_id']} {r['reservoir_name']}"
                  f" ({r['match'] or 'no dam match'})")


if __name__ == "__main__":
    main()
