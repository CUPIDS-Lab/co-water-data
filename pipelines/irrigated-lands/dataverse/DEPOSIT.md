# Depositing the Colorado irrigated lands to Dataverse

This dataset can be archived in a [Dataverse](https://dataverse.org) repository (default: `https://dataverse.harvard.edu`) for a **citable DOI**. The two scripts beside this guide (`deposit-dataverse.sh`, `deposit_dataverse.py`) deposit from `dataset.json`; they mirror the sibling pipelines' kits.

## What gets deposited

| From the pipeline | Uploaded as category | Folder in the dataset |
| --- | --- | --- |
| `README.md`, `LICENSE-data.md` (written for each deposit: what the data are, how to cite and load them, checksums and row counts, how to rebuild this version; CC BY 4.0 plus the sources' terms) | **Documentation** | top level |
| `data/processed/` (`irrigated_parcels.csv`, `irrigated_acres.csv`, `gis_archive.csv`, `parcel_uses.csv`, `parcel_use_acres.csv`, `provenance.csv`, and every dated `snapshots/gis_archive_<date>.csv` and `snapshots/irrigated_acres_<date>.csv`) | **Data** | `data` |
| `docs/` (data dictionary) | **Documentation** | `documentation` |
| `data/lookups/` (`sources.yaml`: the zips and the attribute columns read) | **Documentation** | `documentation/reference-tables` |
| `data/audit/` (the run's QA evidence: `summary-latest.md` and the small `.md` / `.csv` / `.json` outputs; rule below) | **Documentation** | `quality` |
| The code: what git tracks in this pipeline and in `pipelines/_core` at the deposited commit, minus outputs (rule below), and the repository's `LICENSE` | **Code** | `code/irrigated-lands/`, `code/_core/`, `code/LICENSE` |

The snapshots are committed to git as well; each Dataverse version carries every snapshot to date. The upstream zips are **not** uploaded: they are never stored (some hold well layers with `WELL_NAME`), and `gis_archive.csv` records their URL, size and SHA-256 instead. The person-free attribute extracts in `data/original/parcels/` and the REST pages in `data/original/parcel_uses/` are not uploaded either; `irrigated_parcels.csv` and `parcel_uses.csv` carry the same rows (the District 3 cross-check pages are not published).

**The code is in the dataset too (#234).** `code/irrigated-lands/` holds the files git tracks in this pipeline's folder at the deposited commit (source, tests and their fixtures, notebooks, scripts, `pyproject.toml`, `uv.lock`, `README.md`, `AGENTS.md`, `docs/`, `data/lookups/` and this kit, but not `dataverse/persistent-id.txt`), and `code/_core/` holds the shared library, side by side as in the repository, so `cd code/irrigated-lands && uv sync --locked --extra dev && uv run pytest -q` works in a download of the dataset. The kit's `code_extra` list in [`deposit-readme.json`](deposit-readme.json) adds the files of other pipelines this code reads: `code/dwr-reference/data/lookups/` (the shared DWR reference tables that `co_pipeline_core.reference` reads). Pipeline outputs (`data/processed/`, `data/audit/`, `data/original/`) are not repeated there; dotfiles and build files are skipped; a tracked file over 5 MiB would be left out and named. `code/LICENSE` is the repository's MIT license: the dataset's CC BY 4.0 covers the data and the documentation, not the code. The generated `README.md` names the exact commit that built the version (`GITHUB_SHA` in CI, else `git rev-parse HEAD`) and gives the commands that rebuild it, from `code/` or from the repository (from [`deposit-readme.json`](deposit-readme.json), which also sets the main table, the API-key note and the sources' license terms). A real deposit is refused while the code has uncommitted changes (`DATAVERSE_ALLOW_DIRTY=1` overrides it, and the README then says so), so `code/` is that commit. A code file that did not change is kept from one version to the next (same checksum). `quality/` holds the top level of `data/audit/` only: `.md`, `.csv` and `.json` files, the newest copy of each per-run file under a stable name (`coverage-<timestamp>.md` goes up as `coverage.md`, so each version replaces the same file; left out where a `-latest` copy exists), nothing over 5 MiB. Every upload turns Dataverse's tabular ingest off (`tabIngest: false`), so each CSV stays byte for byte as published, with no `.tab` copy. See `pipelines/_core/README.md`, "Dataverse deposits".

**Moving from the old layout.** Deposits made before #79 used the folders `data/processed`, `code` (with `src/` files directly under it) and `data/lookups`. A file under a new path is a new file (the code now goes under `code/<pipeline>/` and `code/_core/`), so the next version of a dataset deposited that way deletes the old paths and adds the new ones. No production dataset existed when the layout changed.

## Configure the target

1. **Get an API token** on `https://dataverse.harvard.edu` (account menu → API Token); pass it via `DATAVERSE_API_TOKEN`, never commit it.
2. **Set the collection.** `DATAVERSE_COLLECTION` must be an existing, published collection alias your account can create datasets in (the scripts default to `cupids-lab` as a placeholder; confirm the real alias).
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh --create`, then run it again without `--create` to see a new version. The trial records a demo id in `persistent-id.txt`: restore the file afterwards (`git checkout -- persistent-id.txt`) and never commit a demo id.

> Run the pipeline first so `data/processed/` exists: `uv run python -m irrigated_lands.pipeline --mode live --fresh` (ten zips, about 1.25 GB downloaded and discarded, plus about 42 DWR REST calls; `CDSS_API_KEY` optional).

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

Review the draft in the web UI first: publishing mints the DOI and is effectively permanent. Before publishing, confirm the run's audit (`data/audit/summary-latest.md`) shows every table, the snapshot files are all present, no name column (for example `WELL_NAME`) and no geometry appears in any CSV (`parcel_id` and `master_id` are expected: #103), and the State of Colorado disclaimer is in the description. Record the DOI in this pipeline's `README.md` and the repo `CHANGELOG.md`.

## Monthly refresh & versioning

The monthly CI validates this kit every run and, when the `DATAVERSE_*` settings are configured, uploads the rebuilt data to a **draft**; it never publishes unattended. A refresh that fails to build a table (exit 1) stops before the deposit step. Each monthly deposit is a new draft version of the dataset in `persistent-id.txt` (one DOI, #200); before the first deposit is committed, the refresh skips it with a warning.
