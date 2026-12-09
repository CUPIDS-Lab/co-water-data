# Depositing Colorado Stream/River Flow to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) to get a **citable DOI** and make its data, code, and documentation findable and reusable (the *Findable* + *Accessible* in FAIR). This guide and the two scripts beside it (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json` — the citation-metadata manifest for this pipeline. The kit was generated from the CUPIDS Lab `data-project` skill (Harvard Dataverse deposit, L5) and mirrors the sibling `reservoir-storage` kit.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `data/processed/` (`streamflow.csv`, `provenance.csv`, `sites.csv` station table with DWR division / district names) | **Data** | `data/processed` |
| `src/streamflow/` · `notebooks/` (the re-runnable pipeline) | **Code** | `code` |
| `README.md`, `AGENTS.md`, `docs/` (data dictionary, recipes, survey notes) | **Documentation** | `documentation` |
| `data/lookups/` (`sites.csv` station metadata — name, lat/long, elevation, county, period of record; plus `sources.yaml`, `concepts.yaml`) | **Documentation** | `data/lookups` |
| title · author · contact · description · subject · keywords | citation metadata | — |

`data/original/` (the immutable raw cache) is **not** uploaded — the deliverable is the regenerable `data/processed` output plus the pipeline. The dataset's subject is **Earth and Environmental Sciences**; the data license is **CC BY 4.0** (code is MIT). Edit `dataset.json` to add authors, keywords, related publications, or a different subject (from Dataverse's controlled list).

> **Note the source overlap in the dataset description.** Because DWR re-serves many USGS gages, downstream users must de-duplicate to one series per gage (USGS = system of record). This is stated in `dataset.json`'s description and documented fully in `data/lookups/concepts.yaml` and the data dictionary — keep that caveat in the deposited metadata.

## Configure the target

1. **Get an API token.** Log in to `https://dataverse.harvard.edu` → account menu → **API Token** → Create. Treat it like a password; pass it via the environment (`DATAVERSE_API_TOKEN`), never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, **published** collection alias your account can create datasets in. The scripts default to `cupids-lab` as a **placeholder** — confirm the real alias and set `DATAVERSE_COLLECTION` (or a repo Actions variable) accordingly.
3. **Test on the demo server first** (free, throwaway DOIs):

   ```bash
   DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh --create
   DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh   # a new version
   git checkout -- persistent-id.txt   # the trial recorded a demo id: never commit it
   ```

> Run the pipeline first so `data/processed/*.csv` exists. For a clean **full** DWR pull, set `CDSS_API_KEY` (avoids the CDSS 403 throttle — see `AGENTS.md`): `CDSS_API_KEY=xxxx uv run python -m streamflow.pipeline --mode live --fresh`.

## Deposit it

**One dataset, one DOI (#200).** The first deposit creates the dataset; every later deposit adds a
**new draft version** of it. The dataset's persistent id is committed in
[`persistent-id.txt`](persistent-id.txt), empty until the first deposit (`DATAVERSE_PERSISTENT_ID`
overrides it). Run from the pipeline folder:

```bash
DRY_RUN=1 uv run python dataverse/deposit_dataverse.py      # no network: validate, show create vs. new version
DATAVERSE_API_TOKEN=xxxx uv run python dataverse/deposit_dataverse.py --create   # FIRST deposit only
DATAVERSE_API_TOKEN=xxxx uv run python dataverse/deposit_dataverse.py            # every later deposit
DATAVERSE_API_TOKEN=xxxx ./dataverse/deposit-dataverse.sh   # the same with curl + jq (streams large files)
```

- **First deposit (a person, once):** `--create` makes a draft dataset in the collection, uploads the
  files above, and writes the new persistent id and the server to `persistent-id.txt`. **Commit that file
  in a PR straight away**; until it is on `main`, the monthly refresh skips this pipeline's deposit with a
  warning. A run with no recorded dataset and no `--create` refuses instead of creating one.
- **Every later deposit (the monthly refresh, or a person):** updates the metadata from `dataset.json`
  and makes the draft's files match this deposit exactly: unchanged files (same checksum) are kept,
  changed ones are replaced in place, new ones are added, and files no longer deposited are removed from
  the draft (published versions keep them). Each file keeps its sub-folder under the folders above.
  `--create` is refused once an id is recorded.
- **Publishing (a person, after review):** only `--publish` publishes (a major version), and it is
  refused in CI. Without it every run stops at a draft.

The logic is shared by all pipelines: `co_pipeline_core.dataverse` and its curl twin
`pipelines/_core/scripts/dataverse-deposit.sh` (see `pipelines/_core/README.md`, "Dataverse deposits").

## Draft → review → publish

A deposit run stops at a **draft**. **Review the draft in the web UI first** — publishing mints the DOI and is effectively permanent. Publish when ready with `./deposit-dataverse.sh --publish` (a person, never CI). Before publishing, confirm the license (CC BY 4.0) and that the audit + **cross-source reconciliation** checks passed (`data/audit/reconcile-cross-source.json` — agreement should be ~100 % on shared gages).

After publishing, record the DOI in the pipeline `README.md` and the repo `CHANGELOG.md`, and verify the record — e.g. `curl "https://dataverse.harvard.edu/api/datasets/:persistentId?persistentId=<doi>"`.

## Monthly refresh & versioning

The monthly CI (`.github/workflows/monthly-data-refresh.yml`) **validates this kit on every run** (`DRY_RUN=1`) and, when the `DATAVERSE_*` secrets are configured, uploads the freshly rebuilt `data/processed` to a **draft** — it never publishes a DOI unattended. Each monthly deposit is a new draft version of the dataset in `persistent-id.txt` (one DOI, #200); before the first deposit is committed, the refresh skips it with a warning.

**The history base (#128).** The monthly run merges a recent window onto the published `streamflow.csv`, which it downloads from the `STREAMFLOW_BASE_URL` repository variable (and `provenance.csv` from `STREAMFLOW_BASE_PROVENANCE_URL`). The first deposit is the history vintage from the one-time DWR backfill (README, "One-time DWR history backfill"). After each version is published, point both variables at that version's files; for a file Dataverse ingested as tabular data, add `format=original` to the download URL. Until the variables are set, a monthly draft holds only the window, and its `summary-latest.md` says so: do not publish such a draft over the history.
