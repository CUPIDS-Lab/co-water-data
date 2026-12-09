#!/usr/bin/env python3
"""Regenerate the code-legend seeds in ``data/lookups/`` (issue #143).

    cd pipelines/water-rights
    uv run python scripts/build_code_lookups.py [--from-file saved.html]

Fetches DWR's Water Rights Transactions data dictionary (one page from the DWR
website, not the REST API; no key), parses its "Adjudication Type" legend, and
writes ``adjudication-types.csv`` (decoded) and ``plan-types.csv`` (the plan-type
codes seen in the data, listed as undecoded because DWR publishes no legend).
Every row carries the source URL and the retrieval date. Review ``git diff
data/lookups/`` and record the regeneration in docs/reference/decision-log.md.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import requests

from water_rights import codes, config


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-file", type=Path,
                    help="parse a saved copy of the page instead of fetching it")
    ap.add_argument("--retrieved", help="retrieval date to record (default: today, UTC)")
    args = ap.parse_args()
    if args.from_file:
        page = args.from_file.read_text(encoding="utf-8")
    else:
        r = requests.get(codes.DICTIONARY_URL, headers={"User-Agent": config.USER_AGENT},
                         timeout=60)
        r.raise_for_status()
        page = r.text
    retrieved = args.retrieved or dt.datetime.now(dt.UTC).date().isoformat()
    adj, plan = codes.build_lookups(page, retrieved)
    adj.to_csv(codes.ADJUDICATION_TYPES_CSV, index=False)
    plan.to_csv(codes.PLAN_TYPES_CSV, index=False)
    print(f"adjudication types: {len(adj)} decoded -> {codes.ADJUDICATION_TYPES_CSV.name}")
    print(f"plan types: {len(plan)} undecoded -> {codes.PLAN_TYPES_CSV.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
