"""Canonical tidy-long schema for Colorado reservoir storage.

One row per observation: ``(source, reservoir_id, datetime, variable)`` is the
composite key. Wide views (a reservoir × date matrix) are recovered with the
recipes in ``docs/filter-pivot-recipes.md`` — long is the *storage* shape, wide
is the *analysis* shape.

``LONG_COLUMNS`` + ``CanonicalLong`` together are the **contract** the processed
CSV obeys; ``docs/data-dictionary.md`` is the human-readable side of the same
contract. A parser that emits something the schema rejects is a *contract
violation* (fix the parser); changing ``LONG_COLUMNS`` is a *contract change*
(a migration — record it in the changelog).
"""
from __future__ import annotations

import pandas as pd

from co_pipeline_core import schema as _coreschema

try:  # pandera is an install-time dep; keep import survivable for `py_compile`
    import pandera.pandas as pa
    from pandera.typing.pandas import Series
    _HAVE_PANDERA = True
except Exception:  # pragma: no cover - exercised only without the extra installed
    _HAVE_PANDERA = False


# The canonical column list. Every parser returns exactly these columns.
LONG_COLUMNS = [
    "source",          # registry slug: dwr_cdss | reclamation_rise | northern_water
    "vintage",         # extract identifier (retrieval snapshot, e.g. "2026-06-18")
    "reservoir_id",    # source-native station/site id
    "reservoir_name",  # human-readable reservoir name
    "datetime",        # observation timestamp (UTC, day-resolution)
    "variable",        # storage_af | pct_capacity | elevation_ft | gage_height_ft | release_cfs | inflow_cfs
    "value",           # the measurement
    "unit",            # acre-ft | percent | ft | cfs
    "qa_flag",         # source quality/approval code (provisional/approved/estimated/…)
    "concept",         # cross-source concept key (see data/lookups/concepts.yaml), nullable
]

# Controlled vocabulary for `variable`.
VARIABLES = {
    "storage_af": "acre-ft",
    "pct_capacity": "percent",
    "elevation_ft": "ft",
    "gage_height_ft": "ft",   # CDSS stage reported under ELEV (#133); local datum
    "release_cfs": "cfs",
    "inflow_cfs": "cfs",
}

SOURCE_SLUGS = ("dwr_cdss", "reclamation_rise", "northern_water")


if _HAVE_PANDERA:

    class CanonicalLong(pa.DataFrameModel):
        """Pandera contract validated at the boundary of every parser."""

        source: Series[str] = pa.Field(isin=list(SOURCE_SLUGS))
        vintage: Series[str]
        reservoir_id: Series[str]
        reservoir_name: Series[str] = pa.Field(nullable=True)
        datetime: Series[pd.Timestamp] = pa.Field()
        variable: Series[str] = pa.Field(isin=list(VARIABLES))
        value: Series[float] = pa.Field(nullable=True)
        unit: Series[str] = pa.Field(isin=sorted(set(VARIABLES.values())))
        qa_flag: Series[str] = pa.Field(nullable=True)
        concept: Series[str] = pa.Field(nullable=True)

        class Config:
            strict = True
            coerce = True
            # Composite uniqueness — one value per reservoir/date/variable/source.
            unique = ["source", "reservoir_id", "datetime", "variable"]

    def validate(df: pd.DataFrame) -> pd.DataFrame:
        return CanonicalLong.validate(df)

else:  # pragma: no cover

    def validate(df: pd.DataFrame) -> pd.DataFrame:
        raise RuntimeError("pandera not installed; run `uv sync` (or `pip install -e .`)")


def normalize_long(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce a parser's output to the canonical schema, then validate (shared
    machinery in ``co_pipeline_core.schema``)."""
    return _coreschema.normalize_long(
        df, long_columns=LONG_COLUMNS, variables=VARIABLES, validate=validate,
        id_col="reservoir_id", name_col="reservoir_name", datetime_mode="utc_floor")
