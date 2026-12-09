#!/usr/bin/env python3
"""Regenerate the committed series seed ``data/lookups/series.csv`` (issue #100).

    cd pipelines/telemetry
    uv run python scripts/build_series_seed.py

One anonymous DWR REST call (``telemetrystations/telemetrystationdatatypes`` with
``fields=``) plus the reservoir-storage and streamflow seeds: one row per active
station x parameter with its scope (``in`` or ``out:<reason>``; see
``dwr_telemetry.seed``). Rewrites ``series.csv`` + ``manifest.csv``. Review
``git diff data/lookups/`` and record the regeneration in docs/reference/decision-log.md.
Rerun it when either sibling seed changes (``tests/test_seed.py`` fails until you do).
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dwr_telemetry import config, fetch, parsers, seed, sources


def main() -> int:
    req = sources.plan_inventory()
    manifest = fetch.read_manifest()
    fetch.fetch_request(fetch.session(), req, manifest, force=True)
    fetch.write_manifest(manifest)
    paths = sorted(req.local_path.parent.glob(f"{req.name}*.json"))
    inventory = pd.concat([parsers.parse_page(p, req.fields) for p in paths], ignore_index=True)
    out = seed.build_from_inventory(inventory)
    meta = manifest[str(req.local_path.relative_to(config.ORIGINAL))]
    seed.write_seed(out, raw_path=req.local_path, source_url=req.url,
                    retrieved_at=meta["retrieved_at"])
    print(f"{len(inventory)} series -> {len(out)} seed rows; scope:")
    print(out["scope"].value_counts().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
