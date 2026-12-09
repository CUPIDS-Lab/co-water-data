# Depositing Colorado Water Rights to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. This guide and the two scripts beside it (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`. The kit mirrors the sibling `climate-stations` / `snowpack` kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`net-amounts.csv`, `transactions.csv`, `structures.csv`, `provenance.csv`) | **Data** | `data/processed` |
| `src/water_rights/` · `notebooks/` (the re-runnable pipeline) | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, survey notes, recipes) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`: endpoints and the `fields=` lists) | **Documentation** | `data/lookups` |
| title · author · contact · description · subject · keywords | citation metadata | — |

`data/original/` (the raw cache) is **not** uploaded. Subject: **Earth and Environmental Sciences**; data license **CC BY 4.0** (code is MIT).

> **Before any deposit, confirm the personal-information audit.** `data/audit/summary-latest.md` must show **0** redacted structures carrying a name. Keep the units caveat (cfs vs. acre-feet) and the State of Colorado disclaimer in the deposited metadata; both are in `dataset.json`.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/*.csv` exists: `uv run python -m water_rights.pipeline --mode live --fresh` (set `CDSS_API_KEY` for repeated statewide pulls).

## Deposit it

```bash
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh                                  # curl, zero dependencies
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py   # or the Python client
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. Add `DRY_RUN=1` to validate the manifest without writing anything (CI runs this on every PR and refresh).

## Draft → review → publish

A run stops at a **draft**. Review it in the web UI first; publishing mints the DOI and is effectively permanent. After publishing, record the DOI in the pipeline `README.md` and the repo `CHANGELOG.md`. The first publish is tracked by #36.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt `data/processed` to a **draft** of the existing dataset (a new version, not a new DOI). Each version is a dated snapshot of the tabulation (the `vintage` column), which is how decree changes stay traceable over time.
