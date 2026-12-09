#!/usr/bin/env bash
# Deposit this pipeline to Dataverse via the Native API (curl + jq): one dataset (one DOI),
# a new draft version per deposit. The logic lives once in
# pipelines/_core/scripts/dataverse-deposit.sh (#200), the twin of deposit_dataverse.py.
#
#   DRY_RUN=1 ./deposit-dataverse.sh                          # validate; show create vs. version
#   DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh --create  # FIRST deposit only; commit persistent-id.txt
#   DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh           # a new draft version of the recorded dataset
#   DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh --publish # a person, after review (never in CI)
#
# Publishing mints a permanent DOI. Test against https://demo.dataverse.org first. See DEPOSIT.md.
set -euo pipefail
DV_KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # <pipeline>/dataverse/
# What to deposit: <folder under the pipeline> <category> <folder in the dataset> <data: 1|0>
# shellcheck disable=SC2034  # read by dv_main
DV_UPLOADS=(
  "data/processed Data data/processed 1"
  "src Code code 0"
  "notebooks Code code 0"
  "docs Documentation documentation 0"
  "data/lookups Documentation data/lookups 0"
)
# the hourly values (about 23 GB, #153) are deposited as their own dataset (DEPOSIT.md)
# shellcheck disable=SC2034  # read by dv_main
DV_EXCLUDE=(telemetry_hourly)
# shellcheck source-path=SCRIPTDIR source=../../_core/scripts/dataverse-deposit.sh
source "$DV_KIT_DIR/../../_core/scripts/dataverse-deposit.sh"
dv_main "$@"
