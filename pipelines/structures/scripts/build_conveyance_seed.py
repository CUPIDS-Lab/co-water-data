#!/usr/bin/env python3
"""Regenerate the committed conveyance seed ``data/lookups/conveyances.csv`` (issue #97).

    cd pipelines/structures
    uv run python scripts/build_conveyance_seed.py

One anonymous DWR REST call (``telemetrystations/telemetrystation`` with ``fields=``):
keeps every station DWR types ``Diversion Structure``, one row per (WDID, station),
blanks ``stationName`` on well-type stations (#93), and rewrites ``conveyances.csv`` +
``manifest.csv``. The raw response is saved under ``data/original/dwr_rest/telemetrystation/``.
Review ``git diff data/lookups/`` and record the regeneration in docs/reference/decision-log.md.
"""
import datetime as _dt
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dwr_structures import config, fetch, parsers, seed, sources


def main() -> int:
    req = sources.plan_stations()
    manifest = fetch.read_manifest()
    fetch.fetch_request(fetch.session(), req, manifest, force=True)
    fetch.write_manifest(manifest)
    paths = sorted(req.local_path.parent.glob(f"{req.name}*.json"))
    stations = pd.concat([parsers.parse_page(p, req.fields) for p in paths], ignore_index=True)
    out = seed.build_from_stations(stations)
    retrieved = manifest[str(req.local_path.relative_to(config.ORIGINAL))]["retrieved_at"]
    seed.write_seed(out, raw_path=req.local_path, source_url=req.url,
                    retrieved_at=retrieved or _dt.datetime.now(_dt.UTC).isoformat())
    print(f"{len(stations)} stations -> {len(out)} conveyance rows "
          f"({out['wdid'].nunique()} WDIDs) in {config.CONVEYANCES_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
