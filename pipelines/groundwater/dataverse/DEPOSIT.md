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
3. **Test on the demo server first:** `DATAVERSE_URL=https://demo.dataverse.org DATAVERSE_API_TOKEN=xxxx ./deposit-dataverse.sh --create`, then run it again without `--create` to see a new version. The trial records a demo id in `persistent-id.txt`: restore the file afterwards (`git checkout -- persistent-id.txt`) and never commit a demo id.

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

Record each published version's `snapshot_date` in the pipeline `README.md` and the repo `CHANGELOG.md`.
