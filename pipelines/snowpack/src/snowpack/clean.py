"""Cleanup orchestrator (thin wrapper over co_pipeline_core.clean).

The shared ingest → concat → validate → write logic lives in the core; this passes
the per-pipeline registry, discover signature, composite-key id column, and config
paths + schema. With ``write``, it also writes the snow-course survey-date audit
(#222): every value dated from its survey period instead of its ``collectionDate``,
and any collision left, to ``data/audit/survey_date_repairs.csv``.
"""
from __future__ import annotations

import pandas as pd

from co_pipeline_core import clean as _coreclean

from snowpack import config, schema, survey_dates
from snowpack.parsers import _awdb

SURVEY_SOURCE = "nrcs_snowcourse"


def survey_date_repairs(*, sources: list[str] | None = None,
                        sites: set[str] | None = None) -> pd.DataFrame:
    """Re-read the saved snow-course responses and return every survey-date repair
    and unresolved collision (``survey_dates.REPORT_COLUMNS``)."""
    rows: list[dict] = []
    registry = config.get_sources()
    if SURVEY_SOURCE in registry and (not sources or SURVEY_SOURCE in sources):
        for art in registry[SURVEY_SOURCE].discover(sites=sites):
            if art.local_path.exists():
                try:
                    rows += _awdb.survey_date_report(art.local_path, art, source=SURVEY_SOURCE)
                except (OSError, ValueError, KeyError, TypeError):
                    pass  # a file that fails to parse is already in extraction_errors.json
    return pd.DataFrame(rows, columns=survey_dates.REPORT_COLUMNS)


def run(*, sources: list[str] | None = None, sites: set[str] | None = None, fail_on_empty: bool = False,
        write: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ingest → concat → validate → write. Returns ``(data, provenance)`` frames."""
    if write:  # a stale report from an earlier run must not survive this one
        for name in (survey_dates.REPORT_CSV, survey_dates.SUMMARY_JSON):
            (config.AUDIT / name).unlink(missing_ok=True)
    out = _coreclean.run(
        config.get_sources(),
        discover=lambda src: src.discover(sites=sites),
        sources=sources, fail_on_empty=fail_on_empty, write=write,
        audit_dir=config.AUDIT, processed_dir=config.PROCESSED,
        canonical_csv=config.CANONICAL_CSV, provenance_csv=config.PROVENANCE_CSV,
        long_columns=schema.LONG_COLUMNS, validate=schema.validate,
        key_id_col="site_id", parser_module_prefix="snowpack",
    )
    if write and (not sources or SURVEY_SOURCE in sources):
        survey_dates.write_report(survey_date_repairs(sources=sources, sites=sites), config.AUDIT)
    return out
