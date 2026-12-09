#!/usr/bin/env python3
"""Regenerate the code-legend seeds in ``data/lookups/`` (issue #143).

    cd pipelines/water-rights
    uv run python scripts/build_code_lookups.py [--from-file saved.html] [--hydrobase-file saved.java]

Fetches two pages, neither from the REST API and neither needing a key:
DWR's Water Rights Transactions data dictionary (parsed for its "Adjudication
Type" legend) and one file of the State's CDSS HydroBase Java library, pinned to
a commit (parsed for the ``aug_role`` legend that decodes plan types ``A`` and
``R``). Writes ``adjudication-types.csv`` and ``plan-types.csv``; plan-type codes
with no published meaning (``E``, ``P``, ``0``) are listed as undecoded. Every
row carries its source URL and the retrieval date. Review ``git diff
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
                    help="parse a saved copy of DWR's page instead of fetching it")
    ap.add_argument("--hydrobase-file", type=Path,
                    help="parse a saved copy of the HydroBase library file instead of fetching it")
    ap.add_argument("--retrieved", help="retrieval date to record (default: today, UTC)")
    args = ap.parse_args()
    if args.from_file:
        page = args.from_file.read_text(encoding="utf-8")
    else:
        r = requests.get(codes.DICTIONARY_URL, headers={"User-Agent": config.USER_AGENT},
                         timeout=60)
        r.raise_for_status()
        page = r.text
    if args.hydrobase_file:
        java = args.hydrobase_file.read_text(encoding="utf-8")
    else:
        r = requests.get(codes.HYDROBASE_RAW_URL, headers={"User-Agent": config.USER_AGENT},
                         timeout=60)
        r.raise_for_status()
        java = r.text
    retrieved = args.retrieved or dt.datetime.now(dt.UTC).date().isoformat()
    adj, plan = codes.build_lookups(page, retrieved, java)
    adj.to_csv(codes.ADJUDICATION_TYPES_CSV, index=False)
    plan.to_csv(codes.PLAN_TYPES_CSV, index=False)
    print(f"adjudication types: {len(adj)} decoded -> {codes.ADJUDICATION_TYPES_CSV.name}")
    n = int((plan["status"] == "decoded").sum())
    print(f"plan types: {n} decoded, {len(plan) - n} undecoded -> {codes.PLAN_TYPES_CSV.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
