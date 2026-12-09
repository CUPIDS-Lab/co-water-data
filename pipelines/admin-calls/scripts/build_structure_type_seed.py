#!/usr/bin/env python3
"""Regenerate the committed WDID -> structureType seed ``data/lookups/structure_types.csv`` (#157).

    cd pipelines/admin-calls
    uv run python scripts/build_structure_type_seed.py

Reads the call history (``data/original/dwr_calls_historical/``, fetched first if it
is not there: one request), collects every calling, priority and bounding WDID, and
asks DWR's ``structures`` endpoint for their ``structureType`` with
``fields=wdid,structureType`` in batches of 50 (about 55 requests for 2,672 WDIDs on
2026-12-09; the anonymous daily limit is 1,000). Rewrites ``structure_types.csv`` and
``manifest.csv``. Review ``git diff data/lookups/`` and record the regeneration in
docs/reference/decision-log.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from admin_calls import fetch, schema, structure_types
from admin_calls.parsers import dwr_calls
from admin_calls.sources import DwrCallsHistorical


def main() -> int:
    src = DwrCallsHistorical()
    (art,) = src.discover()
    sess = fetch.session()
    if fetch.fetch_artifact(sess, art) is None:
        print("the call history returned no records (HTTP 404); seed not rebuilt")
        return 1
    # The WDIDs only (the #93 rule keeps them), read from the raw records.
    records = []
    for p in dwr_calls.page_paths(art.local_path):
        records.extend(dwr_calls.load_payload(p)["ResultList"] or [])
    wdids = structure_types.call_wdids(
        pd.DataFrame.from_records(records).rename(columns=schema.RAW_TO_COLUMN))
    seed = structure_types.build_from_records(
        structure_types.fetch_structure_types(sess, wdids))
    structure_types.write_seed(seed, wdids_requested=len(wdids))
    missing = len(wdids) - len(seed)
    print(f"{len(wdids)} call WDIDs -> {len(seed)} with a structureType row "
          f"({missing} not returned) in {structure_types.STRUCTURE_TYPES_CSV}")
    print(seed["structureType"].fillna("(blank)").value_counts().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
