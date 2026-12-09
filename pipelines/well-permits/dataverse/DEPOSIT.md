# Depositing Colorado Well Permits to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. This guide and the two scripts beside it (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they are the same kit as the sibling pipelines'.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`well-permits.csv`, `final-permits.csv`, `permit-actions.csv`, `provenance.csv`) | **Data** | `data/processed` |
| `src/well_permits/` · `notebooks/` (the re-runnable pipeline) | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, survey notes) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`) | **Documentation** | `data/lookups` |
| title · author · contact · description · subject · keywords | citation metadata | — |

`data/original/` (the raw cache) is **not** uploaded. Subject: **Earth and Environmental Sciences**; data license **CC BY 4.0** (code is MIT).

## Each version is a dated snapshot

This dataset is **not** refreshed monthly. The monthly CI runs `--mode live`, which only re-checks the REST-vs-Socrata counts and leaves `data/processed/` empty, so a CI deposit has nothing to upload; leave `DATAVERSE_DEPOSIT` off for this pipeline or expect an empty draft. To deposit a new version:

```bash
cd pipelines/well-permits
CDSS_API_KEY=xxxx uv run python -m well_permits.pipeline --mode snapshot
# read data/audit/summary-latest.md before going further (see below)
DATAVERSE_API_TOKEN=xxxx ./dataverse/deposit-dataverse.sh
```

## Before publishing: the personal-information review

Publishing mints a DOI and is effectively permanent. In `data/audit/summary-latest.md`, confirm:

- rows with more than 0.01° precision = **0**;
- the **cells holding exactly one well** count has been read and is acceptable (`GOVERNANCE.md` rule 3, residual risk);
- the count reconciliation shows no division short of the REST total (an incomplete pull);
- `head -1 data/processed/*.csv | grep -i "contact\|parcel\|physical\|claimant"` matches nothing.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder — confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

Each run creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. Add `DRY_RUN=1` to validate the manifest without writing anything (CI runs this). A later snapshot updates the **existing** dataset as a new version, not a new DOI; record each published version's `snapshot_date` in the pipeline `README.md` and the repo `CHANGELOG.md`.
