# Depositing the Colorado irrigated lands to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. The two scripts beside this guide (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they mirror the sibling pipelines' kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`irrigated_parcels.csv`, `irrigated_acres.csv`, `gis_archive.csv`, `parcel_uses.csv`, `parcel_use_acres.csv`, `provenance.csv`, and every dated `snapshots/gis_archive_<date>.csv` and `snapshots/irrigated_acres_<date>.csv`) | **Data** | `data/processed` |
| `src/irrigated_lands/` · `notebooks/` | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`: the zips and the attribute columns read) | **Documentation** | `data/lookups` |

The snapshots are committed to git as well; each Dataverse version carries every snapshot to date. The upstream zips are **not** uploaded: they are never stored (some hold well layers with `WELL_NAME`), and `gis_archive.csv` records their URL, size and SHA-256 instead. The person-free attribute extracts in `data/original/parcels/` and the REST pages in `data/original/parcel_uses/` are not uploaded either; `irrigated_parcels.csv` and `parcel_uses.csv` carry the same rows (the District 3 cross-check pages are not published).

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/` exists: `uv run python -m irrigated_lands.pipeline --mode live --fresh` (about 1.2 GB downloaded and discarded, plus about 42 DWR REST calls; `CDSS_API_KEY` optional).

## Deposit it

```bash
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh                                    # curl only
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py  # official client
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. `DRY_RUN=1` validates the manifest and previews the uploads without writing anything (CI runs this on every pull request and refresh).

## Draft → review → publish

Review the draft in the web UI first: publishing mints the DOI and is effectively permanent. Before publishing, confirm the run's audit (`data/audit/summary-latest.md`) shows every table, the snapshot files are all present, no name column (for example `WELL_NAME`) and no geometry appears in any CSV (`parcel_id` and `master_id` are expected: #103), and the State of Colorado disclaimer is in the description. Record the DOI in this pipeline's `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt data to a **draft**; it never publishes unattended. A refresh that fails to build a table (exit 1) stops before the deposit step.
