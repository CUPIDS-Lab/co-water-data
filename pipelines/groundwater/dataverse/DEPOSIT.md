# Depositing Colorado groundwater levels and geophysical logs to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. This guide and the two scripts beside it (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they are the same kit as the sibling pipelines'.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`wells.csv`, `water-levels.csv`, `geophysical-log-wells.csv`, `geophysical-log-picks.csv`, `provenance.csv`) | **Data** | `data/processed` |
| `src/groundwater/` · `notebooks/` (the re-runnable pipeline) | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, survey notes) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`) | **Documentation** | `data/lookups` |
| title · author · contact · description · subject · keywords | citation metadata | — |

`data/original/` (the raw cache) is **not** uploaded. Subject: **Earth and Environmental Sciences**; data license **CC BY 4.0** (code is MIT).

## Monthly versions and the full history

The monthly CI runs `--mode live`: every well and log well, and the measurements and picks modified in the last two years. A deposit from it is a current-state version, not the full record. For a version with every well's full level history:

```bash
cd pipelines/groundwater
CDSS_API_KEY=xxxx uv run python -m groundwater.pipeline --mode history   # about 29,000 requests; resumable with --no-fresh --vintage <date>
# read data/audit/summary-latest.md before going further (see below)
DATAVERSE_API_TOKEN=xxxx ./dataverse/deposit-dataverse.sh
```

## Before publishing: the personal-information review

Publishing mints a DOI and is effectively permanent. In `data/audit/summary-latest.md`, confirm:

- rows with more than 0.01° precision outside the monitoring networks = **0**, for both well tables;
- the **cells holding exactly one rounded well** counts are reported for the record (`GOVERNANCE.md` rule 3, residual risk). They do not block a deposit: the maintainer accepted the 0.01° rounding as-is for wells alone in their cell on 2026-12-09, when the counts were 9,530 water-level wells and 3,944 log wells (`docs/reference/decision-log.md`). Raise it again only if the rounding rule or the well tables change;
- `data/audit/fetch_errors.json` is empty (an incomplete pull);
- `head -1 data/processed/*.csv | grep -i "wellname\|contact\|section\|q160\|locnum\|locationnumber"` matches nothing.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder — confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

Each run creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. Add `DRY_RUN=1` to validate the manifest without writing anything (CI runs this). A later snapshot updates the **existing** dataset as a new version, not a new DOI; record each published version's `snapshot_date` in the pipeline `README.md` and the repo `CHANGELOG.md`.
