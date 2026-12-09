# Depositing the DWR reference tables and boundaries to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. The two scripts beside this guide (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they mirror the sibling pipelines' kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (one CSV per table, `manifest.csv`, `provenance.csv`) | **Data** | `data/processed` |
| `data/original/dwr_gis/` (the four boundary zips, byte-for-byte) | **Data** | `data/original/dwr_gis` |
| `src/dwr_reference/` · `notebooks/` | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, survey notes) | **Documentation** | `documentation` |
| `data/lookups/` (the committed lookups + `sources.yaml`) | **Documentation** | `data/lookups` |

The boundary zips are the **dated archive** issue #94 asks for: they are too large for git, so the repository commits their URL, size, sha256 and retrieval time (`data/lookups/manifest.csv`) and the deposit keeps the bytes. Each Dataverse version is one dated copy. The REST JSON responses in `data/original/dwr_rest/` are not uploaded; the CSVs carry the same content.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/` and `data/original/dwr_gis/` exist: `uv run python -m dwr_reference.pipeline --mode live --fresh` (no API key needed).

## Deposit it

```bash
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh                                    # curl only
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py  # official client
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. `DRY_RUN=1` validates the manifest and previews the uploads without writing anything (CI runs this on every pull request and refresh).

## Draft → review → publish

Review the draft in the web UI first: publishing mints the DOI and is effectively permanent. Before publishing, confirm the run's version check and integrity checks passed (`data/audit/summary-latest.md`), the zip checksums in the draft match `data/lookups/manifest.csv`, and the State of Colorado disclaimer is in the description. Record the DOI in this pipeline's `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt data to a **draft**; it never publishes unattended. A refresh whose version check fails (exit 4) stops before the deposit step, so a changed code list is reviewed and the lookups regenerated before a new version is drafted.
