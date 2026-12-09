#!/usr/bin/env python3
"""Regenerate `data/lookups/qa_flags.csv`, the CDSS QA-flag dictionary (issue #81).

Parses the MFLAG / QFLAG / SFLAG code lists from the GHCN-Daily readme (NOAA rows
carry GHCN-Daily flags in flagA..flagC and the observation time in flagD) and adds
a row for each provider that sends no flags. Rules: `climate_stations.qaflags`.
Stdlib-only.

  python scripts/build_qa_flags.py                    # fetch readme.txt from NCEI
  python scripts/build_qa_flags.py --readme readme.txt
"""
import argparse
import csv
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from climate_stations import qaflags  # stdlib-only module, importable without the env

UA = "co-water-data/1.0 (research data pipeline; https://github.com/CUPIDS-Lab/co-water-data)"
OUT = ROOT / "data" / "lookups" / "qa_flags.csv"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--readme", help="saved GHCN-Daily readme.txt")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    if args.readme:
        text = Path(args.readme).read_text(encoding="utf-8", errors="replace")
    else:
        req = urllib.request.Request(qaflags.GHCN_README_URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace")
    rows = qaflags.build_rows(text)
    out = Path(args.out)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=qaflags.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    counts = {}
    for r in rows:
        counts[r["field"] or "-"] = counts.get(r["field"] or "-", 0) + 1
    print(f"wrote {out}: {len(rows)} rows by field {counts}")


if __name__ == "__main__":
    main()
