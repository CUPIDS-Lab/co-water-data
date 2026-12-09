# Depositing the Colorado water supply indices to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. The two scripts beside this guide (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they mirror the sibling pipelines' kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`swsi_basin.csv`, `swsi_huc.csv`, `swsi_components.csv`, `swsp_plans.csv`, `provenance.csv`, and every dated `snapshots/swsp_plans_<date>.csv`) | **Data** | `data/processed` |
| `src/water_supply_indices/` · `notebooks/` | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`, the requested columns; `swsi_basins.csv`, the crosswalk) | **Documentation** | `data/lookups` |

The plan snapshots are committed to git as well; each Dataverse version carries every snapshot to date. The raw Socrata JSON in `data/original/` is not uploaded; the CSVs carry the same columns.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/` exists: `uv run python -m water_supply_indices.pipeline --mode live --fresh` (no key or app token).

## Deposit it

```bash
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh                                    # curl only
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py  # official client
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. `DRY_RUN=1` validates the manifest and previews the uploads without writing anything (CI runs this on every pull request and refresh).

## Draft → review → publish

Review the draft in the web UI first: publishing mints the DOI and is effectively permanent. Before publishing, confirm the run's audit (`data/audit/summary-latest.md`) shows every table, the snapshot files are all present, no `plan_name` column appears in any CSV header, and the State of Colorado disclaimer is in the description. Record the DOI in this pipeline's `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt data to a **draft**; it never publishes unattended. A refresh that fails to build a table (exit 1) stops before the deposit step.
