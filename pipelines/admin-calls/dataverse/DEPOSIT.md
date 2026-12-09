# Depositing Colorado Administrative Water Calls to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. This guide and the two scripts beside it (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`. The kit mirrors the sibling `climate-stations` / `snowpack` kits (CUPIDS Lab `data-project` skill, Harvard Dataverse deposit, L5).

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`admin-calls.csv`, `provenance.csv`, and `snapshots/active_calls_<date>.csv`, the daily archive) | **Data** | `data/processed` |
| `src/admin_calls/` · `notebooks/` (the re-runnable pipeline) | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, call-analysis recipes, survey notes) | **Documentation** | `documentation` |
| `data/lookups/sources.yaml` | **Documentation** | `data/lookups` |
| title · author · contact · description · subject · keywords | citation metadata | — |

`data/original/` (the raw cache) is **not** uploaded. Subject: **Earth and Environmental Sciences**; data license **CC BY 4.0** (code is MIT).

> **The archive is the part that cannot be regenerated.** Each new Dataverse version should carry every snapshot to date. Keep the two caveats in the deposited metadata: the history is a current view (later edits replace earlier versions), and the table does not model which structures a call reaches.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder — confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh`.

> Run the pipeline first so `data/processed/*.csv` exists: `uv run python -m admin_calls.pipeline --mode live --fresh` (no API key needed).

## Deposit it

```bash
# curl, zero dependencies:
DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh
# or the official Python client:
uv pip install pyDataverse && DATAVERSE_API_TOKEN=xxxx python deposit_dataverse.py
```

Each creates a **draft**, uploads the files above, writes `.dataverse-deposit.json`, then **asks before publishing**. Add `DRY_RUN=1` to validate the manifest and preview actions without writing anything (CI runs this on every pull request and every monthly refresh).

## Draft → review → publish

A run stops at a **draft** and offers to publish — **review it in the web UI first**; publishing mints the DOI and is effectively permanent. Before publishing, confirm the audit checks passed and the State of Colorado disclaimer is in the description. After publishing, record the DOI in the pipeline `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI (`.github/workflows/monthly-data-refresh.yml`) **validates this kit every run** (`DRY_RUN=1`) and, when the `DATAVERSE_*` settings are configured, uploads the freshly rebuilt `data/processed` and the archive to a **draft** — it never publishes a DOI unattended. Recurring deposits update the **existing** dataset (a new version), not a new DOI.
