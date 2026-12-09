"""Deposit this pipeline to Dataverse: one dataset (one DOI), a new draft version per deposit.

The deposit logic lives once in ``co_pipeline_core.dataverse`` (#200). This file says
what the pipeline uploads; the dataset's metadata is ``dataset.json`` beside it, and its
persistent id is the committed ``persistent-id.txt`` (``DATAVERSE_PERSISTENT_ID``
overrides it). Run it from the pipeline folder, in the pipeline's environment:

    DRY_RUN=1 uv run python dataverse/deposit_dataverse.py   # validate; show create vs. version
    DATAVERSE_API_TOKEN=xxxx uv run python dataverse/deposit_dataverse.py --create
        # FIRST deposit only: creates the draft dataset and writes persistent-id.txt (commit it)
    DATAVERSE_API_TOKEN=xxxx uv run python dataverse/deposit_dataverse.py
        # every later deposit: a new draft version of the recorded dataset
    DATAVERSE_API_TOKEN=xxxx uv run python dataverse/deposit_dataverse.py --publish
        # a person, after reviewing the draft: publishing mints a permanent DOI (never in CI)

Test against https://demo.dataverse.org first (DATAVERSE_URL). See DEPOSIT.md.
"""
import sys
from pathlib import Path

from co_pipeline_core import dataverse

KIT = dataverse.Kit(
    kit_dir=Path(__file__).resolve().parent,
    # the hourly values (about 23 GB, #153) are deposited as their own dataset (DEPOSIT.md)
    exclude=("telemetry_hourly",),
)

if __name__ == "__main__":
    sys.exit(dataverse.main(KIT))
