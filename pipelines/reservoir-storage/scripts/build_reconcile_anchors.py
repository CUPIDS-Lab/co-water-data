#!/usr/bin/env python3
"""Build the reconciliation anchors `data/lookups/reconcile_anchors.csv` (#38).

An anchor is a storage value (acre-feet) for one reservoir on one date, read from
a reference published **outside** the API the pipeline pulls from. The pipeline's
reconcile step (`reservoir.audit.reconcile`) compares its own value for that
reservoir and date against the anchor.

Reference used: Reclamation's Upper Colorado Basin reservoir data pages
(`https://www.usbr.gov/uc/water/hydrodata/reservoir_data/<site>/csv/17.csv`,
datatype 17 = storage, acre-feet, one end-of-day value per date). They publish
from Reclamation's HDB databases, the same records RISE serves, so for the RISE
reservoirs the check tests our retrieval and parsing (ids, units, day alignment),
not the measurement. For the DWR reservoirs they are a second agency's record
(Reclamation's Eastern Colorado HDB) of the same reservoir; DWR publishes a daily
*mean*, Reclamation an end-of-day value, so they agree to within the day's change.

The anchor set is fixed in ANCHORS below: >= 2 reservoirs per source, on the
dates of the anchors first recorded in docs/survey-notes.md (2026-06-20/21) and on
a recent date. Re-run to refresh the values (they rarely change: a later revision
of a past date is itself worth knowing about); add a row to ANCHORS to add one.

Stdlib only. Run: python scripts/build_reconcile_anchors.py
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import urllib.request
from pathlib import Path

_contact = os.environ.get("CO_WATER_CONTACT", "").strip()
UA = ("co-water-data/reservoir (CUPIDS Lab; https://github.com/CUPIDS-Lab/co-water-data"
      + (f"; {_contact}" if _contact else "") + ")")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "lookups" / "reconcile_anchors.csv"
HYDRODATA = "https://www.usbr.gov/uc/water/hydrodata/reservoir_data/{site}/csv/17.csv"

# (source, reservoir_id, reservoir_name, Reclamation hydrodata site id, dates)
ANCHORS = [
    ("reclamation_rise", "powell", "Lake Powell", 919, ["2026-06-21", "2026-12-07"]),
    ("reclamation_rise", "blue-mesa", "Blue Mesa Reservoir", 913, ["2026-06-21", "2026-12-07"]),
    ("reclamation_rise", "taylor-park", "Taylor Park Reservoir", 912, ["2026-06-21"]),
    ("reclamation_rise", "crystal", "Crystal Reservoir", 915, ["2026-06-21"]),
    ("dwr_cdss", "DILRESCO", "Dillon Reservoir", 100002, ["2026-06-20", "2026-12-06"]),
    ("dwr_cdss", "GRERESCO", "Green Mountain Reservoir", 100089, ["2026-06-20", "2026-12-06"]),
    ("dwr_cdss", "GRARESCO", "Granby Reservoir", 100010, ["2026-06-21", "2026-12-06"]),
    ("dwr_cdss", "RUERESCO", "Ruedi Reservoir", 100032, ["2026-06-21", "2026-12-06"]),
]
COLUMNS = ["source", "reservoir_id", "reservoir_name", "date", "expected_af",
           "reference", "reference_url", "retrieved"]


def fetch_series(site: int) -> tuple[str, dict[str, float]]:
    url = HYDRODATA.format(site=site)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        rows = csv.DictReader(resp.read().decode().splitlines())
        return url, {r["datetime"][:10]: float(r["storage"]) for r in rows if r.get("storage")}


def main() -> None:
    today = dt.datetime.now(dt.UTC).date().isoformat()
    out = []
    for source, rid, name, site, dates in ANCHORS:
        url, series = fetch_series(site)
        for d in dates:
            if d not in series:
                raise SystemExit(f"{rid}: no reference value on {d} at {url}")
            out.append({"source": source, "reservoir_id": rid, "reservoir_name": name,
                        "date": d, "expected_af": round(series[d], 2),
                        "reference": f"Reclamation UC reservoir data, site {site}, storage",
                        "reference_url": url, "retrieved": today})
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"wrote {len(out)} anchors -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
