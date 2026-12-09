# Depositing the DWR telemetry dataset to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. The two scripts beside this guide (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they mirror the sibling pipelines' kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (one CSV per table, `provenance.csv`) | **Data** | `data/processed` |
| `src/dwr_telemetry/` · `notebooks/` | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, survey notes) | **Documentation** | `documentation` |
| `data/lookups/` (the series seed, its manifest, `sources.yaml`) | **Documentation** | `data/lookups` |

The raw JSON pages in `data/original/` are not uploaded; the CSVs carry the same content.

**Hourly values (#153) are not part of this dataset.** `data/processed/telemetry_hourly/` holds one CSV per water year: about 23 GB for the full record, each file under Harvard Dataverse's 2.5 GiB per-file limit. The script skips that folder. Deposit the hourly files as their own dataset, by hand for now: upload each `wy<YYYY>.csv` and `telemetry_hourly/provenance.csv`, plus this pipeline's `README.md` and data dictionary. Add each water year as a new version once it is published; a year's file does not change after its water year ends.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/` exists: `CDSS_API_KEY=... uv run python -m dwr_telemetry.pipeline --mode live --fresh` (a key gives the window from the start of the previous water year; add `--archive` for the field-measurement and rating tables).

## Deposit it

```bash
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh                                    # curl only
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py  # official client
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. `DRY_RUN=1` validates the manifest and previews the uploads without writing anything (CI runs this on every pull request and refresh).

## Draft → review → publish

Review the draft in the web UI first: publishing mints the DOI and is effectively permanent. Before publishing, confirm the run's personal-information checks passed and the fetch was complete (`data/audit/summary-latest.md`: no FAIL rows, "limit reached: False"), and that the State of Colorado disclaimer is in the description. Record the DOI in this pipeline's `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt data to a **draft**; it never publishes unattended. A refresh that hit the CDSS daily limit (exit 5) stops before the deposit step.
