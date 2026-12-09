"""Read the committed lookups (re-exports the shared loader in ``co_pipeline_core``).

Kept here so ``from dwr_reference import lookups`` reads the same single copy every
other pipeline reads through ``co_pipeline_core.reference``.
"""
from co_pipeline_core.reference import (  # noqa: F401  (intentional re-export)
    available,
    load,
    lookups_dir,
    water_district_of_wdid,
)
