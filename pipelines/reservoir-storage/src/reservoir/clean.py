"""Cleanup orchestrator (thin wrapper over co_pipeline_core.clean).

The shared ingest → concat → validate → write logic lives in the core; this passes
the per-pipeline registry, discover signature, composite-key id column, and config
paths + schema. Before validation, the combined frame goes through the
plausibility screen (``reservoir.screen``, #40, #134): physically impossible values,
including storage above the reservoir's capacity (``data/lookups/
reservoir_capacities.csv``), are removed from the deliverable and written to
``data/audit/screened_out.csv``.
"""
from __future__ import annotations

import pandas as pd

from co_pipeline_core import clean as _coreclean

from reservoir import config, schema, screen, stations


def _screen_then_validate(df: pd.DataFrame) -> pd.DataFrame:
    kept, screened = screen.screen(df, screen.load_capacities(config.CAPACITIES_CSV))
    screen.write_report(screened, config.AUDIT, kept)
    screen.write_flat_runs(
        screen.flat_storage_runs(kept, screen.load_normal_storage(config.CAPACITIES_CSV)),
        config.AUDIT)
    return schema.validate(kept)


def run(*, sources: list[str] | None = None, fail_on_empty: bool = False,
        write: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ingest → concat → screen → validate → write. Returns ``(data, provenance)``.

    With ``write``, also writes the reservoir table ``data/processed/reservoirs.csv``
    (the seed with DWR reference division / district names, #122)."""
    # A stale report from an earlier run must not survive a run with no data.
    for name in (screen.SCREENED_CSV, screen.SUMMARY_JSON, screen.FLAT_RUNS_CSV):
        (config.AUDIT / name).unlink(missing_ok=True)
    out = _coreclean.run(
        config.get_sources(),
        discover=lambda src: src.discover(),
        sources=sources, fail_on_empty=fail_on_empty, write=write,
        audit_dir=config.AUDIT, processed_dir=config.PROCESSED,
        canonical_csv=config.CANONICAL_CSV, provenance_csv=config.PROVENANCE_CSV,
        long_columns=schema.LONG_COLUMNS, validate=_screen_then_validate,
        key_id_col="reservoir_id", parser_module_prefix="reservoir",
    )
    if write:
        stations.write_reservoir_dimension()
    return out
