# co-pipeline-core

Shared, domain-agnostic core for the Colorado Water Data Hub liberation
pipelines. The per-pipeline packages (`reservoir`, `streamflow`, `snowpack`,
`climate_stations`) were stamped from each other and had ~49% copy-paste
duplication (see `docs/audits/after-action/2026-06-23-pipeline-deployments-aar.md` §4.1); this package
holds the plumbing once.

Each pipeline depends on it via a uv path dependency:

```toml
[project]
dependencies = ["co-pipeline-core", ...]

[tool.uv.sources]
co-pipeline-core = { path = "../_core", editable = true }
```

and re-exports / subclasses the shared modules, keeping only its domain logic
(`sources`, `parsers/`, `stations`, the `schema` vocabulary, `audit` extensions).

## Status

Extracted incrementally (issue [#54](https://github.com/CUPIDS-Lab/co-water-data/issues/54), **landed**), one
module per PR, proving each on one pipeline before rolling it to the rest:

- [x] `provenance` — per-extract sidecar dataclass + `sha256_file` + `write` (config-free)
- [x] `config` — shared config helpers: the User-Agent (`co-water-data/<pipeline> (CUPIDS Lab; <repo URL>)`, plus a contact only if `CO_WATER_CONTACT` is set), the `sources.yaml` reader, and the CDSS API-key loader
- [x] `schema` — `normalize_long` (day-floor timestamps, collapse duplicate keys to latest, long-form contract)
- [x] `fetch` — session + retry/backoff + throttled progress + per-artifact manifest; `make_session(..., cdss_api_key=)` sends the CDSS key in the `Token` header (CDSS host only) and keeps credentials out of the request cache. Daily-limit circuit breaker (#239): `is_throttle(err)` (a `RateLimited` from `get_with_retry`, or an HTTP error with 403/429), `ThrottleBreaker(limit=3)` (`record(err_or_None)` after each request, `tripped` once `limit` throttles come in a row, `skip_entry(source, skipped, *, advice, what="request(s) not made", at=None)` builds the one `skipped_after_throttle` entry for `fetch_errors.json`: keys `source`, `url` (None), `error`, `skipped`, `at`) and `is_skip_entry(entry)`. Streamflow, groundwater and climate-stations use it (`STREAMFLOW_MAX_THROTTLED`, `GROUNDWATER_MAX_THROTTLED`, `CLIMATE_MAX_THROTTLED`)
- [x] `clean` — cleanup orchestration
- [x] `audit` — shared profiling (base + per-pipeline hooks)
- [x] `reference` — the one shared copy of the DWR reference lookups (water divisions and districts, counties, basins, flags, the stream network …) that `pipelines/dwr-reference/` commits; `reference.load(name)` reads them with stable types for any pipeline's joins, and `water_district_of_wdid` maps a WDID to its district (#94)
- [x] `disclaimer` — the State of Colorado's verbatim redistribution disclaimer + a checker each DWR pipeline's tests call on its README, data dictionary and Dataverse `dataset.json` (#92)
- [x] `personal_info` — the DWR personal-information rule (#93, helper #115): `check_fields` (raises if a `fields=` / `$select=` list or a processed schema names a column `GOVERNANCE.md` §Personal information in public agency records drops, in any spelling; `socrata=True` adds the `SOCRATA_ALIASES` of data.colorado.gov mirrors), `drop_personal` / `blank_well_rows` (sources that can't select columns; mixed structure datasets), `generalize_coords` (0.01° + `coord_precision_deg`, with an `exempt=` mask for public monitoring-network wells), `over_precise_rows` and `single_well_cells` (the audit count). `AUTHORITATIVE_IDS` lists example agency ID numbers (WDID, permit, receipt, `wellId`, `parcelId`, `PARCEL_ID`, `MASTER_ID` ...) that the rule never drops (maintainer decision 2026-12-09, #103). Its test parses the GOVERNANCE.md table, so the code and the policy can't drift; [`templates/test_personal_info.py`](templates/test_personal_info.py) is the rule-6 test each DWR pipeline copies
- [x] `socrata` — data.colorado.gov SODA reads (#101): `resource_url` (explicit `$select` checked by `personal_info.check_fields(socrata=True)`, stable `$order`, `$limit`/`$offset`), `fetch_rows` (pages to a short page; rejects unselected columns), `dataset_metadata` (name, `rowsUpdatedAt`, license only, never the attribution link: GOVERNANCE.md rule 5). No app token
- [x] `dataverse` — the Dataverse deposit kit, once for every pipeline (#200): one dataset (one DOI) per pipeline, a new draft version per deposit. Each `pipelines/<name>/dataverse/deposit_dataverse.py` is a thin `dataverse.Kit` (its exclusions, any extra folders) over `dataverse.main`; its curl twin sources [`scripts/dataverse-deposit.sh`](scripts/dataverse-deposit.sh). `deposit_readme` writes each deposit's `README.md` and `LICENSE-data.md`, and `deposit_code` lists the files the deposit carries under `code/`, for both twins (standard library only, #79, #234). See [Dataverse deposits](#dataverse-deposits-one-dataset-one-doi)
- [ ] `pipeline` CLI skeleton — **intentionally kept per-pipeline** (retrieve→publish orchestration is domain-specific)

All fourteen pipelines (`reservoir`, `streamflow`, `snowpack`, `climate_stations`, `dwr_reference`,
`water_rights`, `well_permits`, `dwr_structures`, `dam_safety`, `dwr_telemetry`, `admin_calls`,
`water_supply_indices`, `irrigated_lands`, `groundwater`) depend on it via the uv path dependency above and run green against it; a
change here is exercised against every pipeline by the CI matrix. (`water_rights` is not a
time series, so it uses config, provenance, retries, progress, `profile_raw`,
`personal_info` and `disclaimer` but keeps its own schema, clean and processed audit.)

It is **not** in the pipeline CI matrix (it is a library, excluded by
`.github/scripts/discover-pipelines.sh`); it has its own test job.

```bash
cd pipelines/_core && uv sync --extra dev && uv run pytest
```

## Dataverse deposits: one dataset, one DOI

Every pipeline's `dataverse/` kit holds its citation metadata (`dataset.json`), the inputs
to its generated README (`deposit-readme.json`), its `DEPOSIT.md`, and two thin entry points
over the shared logic: `deposit_dataverse.py` (`co_pipeline_core.dataverse`, Native API over
`requests`) and `deposit-dataverse.sh` (`scripts/dataverse-deposit.sh`, curl + jq + python3).
The two do the same calls and must stay in step; `tests/test_dataverse.py` runs both against a
fake Native API (`tests/fake_dataverse.py`).

**What a dataset holds: the data, its documentation, and the code that built it (#79, #234;
decision log 2026-12-09 and 2026-12-16).** Every pipeline's dataset has the same layout, written
for a reader first:

```
README.md            written for this deposit: what the data are, how to cite, how to load the
                     main table, the file list, checksums and row counts, and how to rebuild it
LICENSE-data.md      written for this deposit: CC BY 4.0 for our compilation, plus the sources'
                     terms (U.S. public domain, or the State of Colorado's verbatim disclaimer)
data/                data/processed/ (tables, provenance.csv, snapshots/)        category Data
documentation/       docs/ (data dictionary, variables.csv, survey notes, ...)   Documentation
documentation/reference-tables/   data/lookups/                                  Documentation
quality/             the run's QA evidence from data/audit/ (rule below)         Documentation
code/LICENSE         the repository's LICENSE (MIT)                              Code
code/<pipeline>/     what git tracks in pipelines/<pipeline>/, minus outputs     Code
code/_core/          what git tracks in pipelines/_core/                         Code
```

- **The code, as browsable files (#234).** One DOI and one version history cover the data and
  the code that built it. `code/<pipeline>/` and `code/_core/` sit side by side as in the
  repository, so the pipeline's path dependency (`co-pipeline-core = { path = "../_core" }`)
  resolves in a download: `cd code/<pipeline> && uv sync --locked --extra dev && uv run pytest -q`,
  then the pipeline's command from `deposit-readme.json`. The demo-server trial downloaded the
  snowpack draft and did exactly that (`docs/audits/qa/2026-12-16-dataverse-code-in-deposit-trial.md`).
  **The rule** (`co_pipeline_core/deposit_code.py`, one implementation for both twins): every
  file `git ls-files` lists in the pipeline folder and in `pipelines/_core`, except pipeline
  outputs (`data/processed/`, `data/audit/`, `data/original/`; the dataset already holds them
  as `data/` and `quality/`), the deposit record `dataverse/persistent-id.txt`, dotfiles,
  `.gitkeep` and build files (`__pycache__`, `*.pyc`), sub-folders the kit excludes
  (`Kit(exclude=...)` / `DV_EXCLUDE`), and any file over 5 MiB (left out and named; none was on
  2026-12-16, the largest being streamflow's 0.8 MB `data/lookups/sites.csv`). So `code/` keeps
  `src/`, `tests/` with their fixtures, `notebooks/`, `scripts/`, `pyproject.toml`, `uv.lock`, the
  pipeline's `README.md` and `AGENTS.md`, `docs/` and `data/lookups/` (the code reads them; a few
  tests check the data dictionary), and the rest of `dataverse/`. Plus `code/LICENSE`, the
  repository's MIT license: the dataset's own license (CC BY 4.0, one per dataset) covers the data
  and documentation, and `LICENSE-data.md` and the README say the code is MIT. Every file is
  category `Code`. Unchanged code files are kept from one version to the next by checksum, so a
  version only re-uploads the files a commit changed (plus `README.md` and `LICENSE-data.md`,
  which name the commit).
- **Files of other pipelines the code reads (`code_extra`).** Most DWR pipelines read the shared
  reference tables in `pipelines/dwr-reference/data/lookups/` through `co_pipeline_core.reference`,
  and a few tests read a sibling's seed (climate-stations and water-supply-indices: snowpack's
  `sites.csv`; telemetry: reservoir-storage's `reservoirs.csv` and streamflow's `sites.csv`). A kit
  lists those paths (folders or files, relative to `pipelines/`) under `code_extra` in
  `deposit-readme.json`; they go in as `code/<that pipeline>/...`, count toward the
  uncommitted-code check, and a path git does not track fails the run (CI's dry run catches it).
  With them, every pipeline's tests pass in a tree built from its `code/` files alone (checked for
  all fourteen on 2026-12-16; dwr-reference skips its six sibling-seed checks, as it does in any
  checkout without them).
- **Uncommitted code is refused.** A real deposit stops (exit 2) when the pipeline folder,
  `pipelines/_core`, a `code_extra` path or the root `LICENSE` has uncommitted changes, since
  `code/` and the commit in the README would then differ. Outputs (`data/processed`, `data/audit`, `data/original`) and
  `dataverse/persistent-id.txt` do not count. `DATAVERSE_ALLOW_DIRTY=1` deposits anyway and the
  README says so and lists the changed files; a dry run only warns. A run with no known commit
  (no git, no `GITHUB_SHA`) is refused, and so is a run outside a git checkout, since `code/`
  could not be listed (a dry run there warns and lists no `code/` files).
- **Both twins write the same bytes.** `co_pipeline_core/deposit_readme.py` and
  `deposit_code.py` use the standard library only: the Python twin imports them, the curl twin
  runs them with `python3 -I`. One
  implementation was simpler than keeping a bash copy in step, and the curl twin already needs a
  shell with Python on every runner. The files hold no date or host, so an unchanged
  re-deposit on the same commit leaves them unchanged.
- **`quality/` rule (both twins).** The top level of `data/audit/` only; `.md`, `.csv` and `.json`
  only; of a per-run file (`coverage-20261209T220918Z.md`, `coverage-2026-12-09.md`) only the
  newest of its kind, deposited under its stable name (`quality/coverage.md`) so each version
  replaces the same file and keeps its history; a dated copy is left out where `<stem>.md` or
  `<stem>-latest.md` already exists; nothing over 5 MiB (the run prints what it left out). Sub-folders, images and other files stay out.
- **No tabular ingest.** Every upload, add and replace, sends `tabIngest: false`, so Dataverse
  keeps each file byte for byte (no `.tab` copy), the CSV fixtures and notebooks under `code/`
  included (on the demo server they stayed `text/csv` and `application/x-ipynb+json`). The 6.12.1 Native API guide documents
  `tabIngest` for "Add a File to a Dataset"; its "Replacing Files" section does not mention it, but
  the demo server honors it on replace (`docs/audits/qa/2026-12-09-dataverse-reader-layout-trial.md`).
- **Kits.** The layout is the default in both twins; a kit only names exclusions
  (`Kit(exclude=...)` / `DV_EXCLUDE`, e.g. telemetry's `telemetry_hourly`) or extra folders
  (`dwr-reference` adds its boundary shapefiles as `data/boundary-shapefiles`, via
  `upload_dirs` / `DV_EXTRA_UPLOADS`). Folder names use only letters, digits, `_`, `-`, `.`,
  `/` and spaces, as Dataverse requires.

**Where the dataset's id lives.** `dataverse/persistent-id.txt`, committed, with two values:
`persistentId` (the DOI, e.g. `doi:10.7910/DVN/ABC123`) and `server` (the Dataverse it is on).
Both are empty until the first deposit. `DATAVERSE_PERSISTENT_ID` overrides the file for a
one-off run. A recorded `server` that differs from `DATAVERSE_URL` is refused, so a demo-server
trial can't send a production run to the wrong dataset. (Why a committed file and not a search of
the collection: decision log, 2026-12-09, #200.)

| Run | What happens |
| --- | --- |
| `DRY_RUN=1` | No network. Validates `dataset.json`, checks no two files land on the same name, prints the path a real run would take (`CREATE` or `NEW VERSION of <pid>`) and the files. CI runs both twins on every PR. |
| no id recorded, no flag | **Refused** (exit 2): the kit never creates a dataset on its own. |
| `--create`, no id recorded | **First deposit (a person, once).** Creates a draft dataset in `DATAVERSE_COLLECTION` from `dataset.json`, uploads the files, writes `persistent-id.txt`. Commit that file in a PR at once. |
| `--create`, id recorded | **Refused**: it would mint a second DOI. |
| id recorded | **New version.** `PUT editMetadata` (`replace=true`) with the citation fields of `dataset.json` opens the next draft if none is open; then the draft's files are made to match the deposit exactly (below). A license change is made in the web UI. |
| `--publish` | Publishes the draft as a major version after the run (`POST .../actions/:publish`). Dataverse may finish publishing in the background (HTTP 202, `WORKFLOW_IN_PROGRESS`), so the kit waits out the locks and confirms the version is released. Only with the flag, never in CI (`GITHUB_ACTIONS=true` is refused). Without it every run stops at a draft. |

**Files in a new version.** Files are matched on their folder in the dataset plus their name
(for a file Dataverse ingested as tabular data before #79, the original name, e.g.
`streamflow.csv`, not `streamflow.tab`). Each local file is then **kept** if its checksum equals the draft's copy
(nothing uploaded), **replaced** in place if it changed (`POST /api/files/{id}/replace`, which keeps
the file's history across versions), or **added** if new; a file in the draft that this deposit
no longer has is **deleted** from the draft (published versions keep it). Replace-by-name was chosen
over delete-and-upload because it keeps each file's lineage in Dataverse and skips re-uploading
unchanged files. A file keeps its sub-folder under its upload folder (`data/snapshots/…`),
so names can't collide; a collision that remains is an error. A file under a new path is a new
file: a dataset deposited with the layout before #79 (`code/`, `data/processed/`,
`data/lookups/`) gets those files deleted from its next draft and the new paths added (no
production dataset existed when the layout changed). A real run refuses when there are no
Data files (an empty `data/processed` must not empty a version). Every write first waits out
ingest locks. The Python client builds each upload in memory (791 MiB peak for snowpack's 397 MB CSV in the
demo trial, against 13 MiB for the curl twin), so for a file over about 1 GB use the curl twin,
which streams it. The monthly refresh always deposits with the curl twin (#229).

**First deposit, step by step** (per pipeline; a person, not CI):

1. Build the pipeline's data, read `data/audit/summary-latest.md`, and run `DRY_RUN=1` once.
2. `DATAVERSE_API_TOKEN=… uv run python dataverse/deposit_dataverse.py --create` (set
   `DATAVERSE_URL` / `DATAVERSE_COLLECTION` if not the defaults).
3. Commit `dataverse/persistent-id.txt` in a PR right away, before the next monthly refresh.
4. Review the draft in the web UI, then publish v1.0 (`--publish`, or the web UI). A DOI is permanent.
5. Record the DOI in the pipeline README and `CHANGELOG.md`.

