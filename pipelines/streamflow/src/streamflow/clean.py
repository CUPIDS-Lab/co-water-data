"""Cleanup orchestrator (thin wrapper over co_pipeline_core.clean).

The shared ingest → concat → validate → write logic lives in the core; this passes
the per-pipeline registry, discover signature, composite-key id column, and config
paths + schema.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pandas as pd
from co_pipeline_core import clean as _coreclean

from streamflow import config, schema, stations


def run(*, sources: list[str] | None = None, sites: set[str] | None = None, fail_on_empty: bool = False,
        write: bool = True, tier: str = "active", canonical_csv: Path | None = None,
        provenance_csv: Path | None = None, since: _dt.date | None = None,
        divisions: set[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ingest → concat → validate → write. Returns ``(data, provenance)`` frames.

    ``tier`` selects the gages as in ``Source.discover`` (default ``active``, the
    monthly refresh); the output pair defaults to ``config.outputs_for(tier)``. With
    ``write``, also writes the station table ``data/processed/sites.csv`` (the seed
    with DWR reference division / district names, #122). ``since`` and ``divisions``
    pick the same artifacts as the fetch did (#128)."""
    default_csv, default_prov = config.outputs_for(tier)
    out = _coreclean.run(
        config.get_sources(),
        discover=lambda src: src.discover(sites=sites, tier=tier, since=since,
                                          divisions=divisions),
        sources=sources, fail_on_empty=fail_on_empty, write=write,
        audit_dir=config.AUDIT, processed_dir=config.PROCESSED,
        canonical_csv=canonical_csv or default_csv, provenance_csv=provenance_csv or default_prov,
        long_columns=schema.LONG_COLUMNS, validate=schema.validate,
        key_id_col="site_id", parser_module_prefix="streamflow",
    )
    if write:
        stations.write_site_dimension()
    return out
