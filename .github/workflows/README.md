# CI/CD for `pipelines/`

Two workflows keep every dataset under [`pipelines/`](../../pipelines) healthy and
fresh. They share one contract and **auto-discover** the pipeline list, so adding a
pipeline needs no workflow edit.

| Workflow | Trigger | What it does |
|---|---|---|
| [`pipelines-ci.yml`](pipelines-ci.yml) | PRs / pushes touching `pipelines/**` | `uv sync --extra dev` → `uv run pytest` → an **offline demo** of the full retrieve→publish flow. The fast guardrail; no network, no secrets. |
| [`monthly-data-refresh.yml`](monthly-data-refresh.yml) | `cron: 0 9 1 * *` and `0 9 2 * *` (1st and 2nd of each month, 09:00 UTC) + manual dispatch | Gate on tests, then a **live full rebuild** per pipeline, surface the audit summary in the run, archive outputs, and (seam) publish to Dataverse. |
| [`catalog-ci.yml`](catalog-ci.yml) | PRs / pushes touching `catalog/**` (the vintages or their code) | Validates the newest source-catalog vintage against the `DATA-DICTIONARY.md` schema and runs the Stage-A URL-matcher tests. Standard library only. |
| [`daily-active-calls-archive.yml`](daily-active-calls-archive.yml) | three times daily, `17 16`, `37 18`, `47 22` UTC (09:17, 11:37, 15:47 MST), because GitHub often starts scheduled runs hours late + manual dispatch | Snapshots DWR's active administrative calls (one anonymous request) and commits the day's new `pipelines/admin-calls/data/processed/snapshots/active_calls_<date>.csv` to `main` through `persist-snapshots.sh` (#96). Append-only; no secret needed (`CDSS_API_KEY` is used if set). |
| [`project-board-sync.yml`](project-board-sync.yml) | issue / PR events + daily `cron: 17 7 * * *` + manual dispatch | Keeps the org [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1) in step with issues and PRs (see *Project board sync* below). Needs the `CUPIDS_TOKEN` secret (or `PROJECT_TOKEN`). |
| [`repo-hygiene.yml`](repo-hygiene.yml) | every PR + pushes to `main` | Fails if unresolved merge-conflict markers (`<<<<<<<` / `>>>>>>>`) are committed in any tracked text file, or if the wiki pages no longer build from `README.md`. |
| [`wiki-sync.yml`](wiki-sync.yml) | pushes to `main` touching `README.md` or the diagrams + manual dispatch | Regenerates the wiki's Home, Pipelines and _Sidebar pages from `README.md` (`.github/scripts/build_wiki.py`) and pushes them to the wiki, which is a read-only mirror (#88). Needs the `WIKI_TOKEN` secret (a classic PAT with `repo`); without it the pages are only uploaded as an artifact. |

## The pipeline contract

Every pipeline directory exposes the same seams, so the workflows stay generic:

- a `pyproject.toml` so `uv sync --extra dev` and `uv run pytest` work;
- a headless entrypoint **`python -m <module>.pipeline`** that runs
  retrieve → audit → clean → audit/reconcile → publish and exits non-zero on a
  regression (see [`reservoir/pipeline.py`](../../pipelines/reservoir-storage/src/reservoir/pipeline.py));
- `data/processed/*.csv` as the deliverable and `data/audit/summary-latest.md`
  as the stable-named run summary.

## Adding a pipeline

**Nothing to edit here.** Both workflows derive their matrix from
`pipelines/*/pyproject.toml` via the shared
[`../scripts/discover-pipelines.sh`](../scripts/discover-pipelines.sh) (a `discover`
job whose output is consumed with `fromJson`); the shared `_core` library is
excluded. Drop in a `pipelines/<name>/` with a `pyproject.toml` and a
`src/<module>/` package and it is tested + refreshed automatically — and a matrix
row can never reference a directory that doesn't exist on `main` (the ordering
hazard that reded `main` in PR #47; AAR §4.3).

`fail-fast: false` isolates a failing pipeline from the rest. CI also gates
**doc accuracy**: if a pipeline README's stated `N tests` drifts from the actual
`def test_` count, the run fails.

## Why a full rebuild, not a windowed append

`clean.run()` de-dupes on the composite key `(source, reservoir_id, datetime,
variable)` keeping the last value — so re-pulling full history each month yields a
**superset** of last month plus the new rows (the append you want) and additionally
**self-heals** upstream QA revisions and backfills that a pure windowed append
would silently miss. Monthly cadence makes the cost acceptable. A windowed
incremental mode (fetch only `--start-date`'s window, merge into the prior CSV) is
a future optimization with a periodic full-rebuild safety net.

## Review, persistence, and the Dataverse deposit

The canonical home for each refreshed dataset is a **Harvard Dataverse** dataset
(a citable DOI). Each pipeline carries a deposit kit at `pipelines/<pipeline>/dataverse/`
(`dataset.json`, `deposit-dataverse.sh`, `deposit_dataverse.py`, `DEPOSIT.md`),
generated from the `data-project-skill` (PR #7).

**Two days.** One CDSS key does not get enough DWR rows in a day for every pipeline, so
the 2nd of the month runs `climate-stations` and `reservoir-storage` (`SECOND_DAY` in the
workflow) and the 1st runs the rest. A manual run takes a `pipelines` input
(space-separated names; empty runs all, which can exceed the daily limit).
`USGS_API_KEY` (a repository secret) is needed too: without it USGS answers HTTP 429.

Every monthly run:

1. writes the audit summary to the **Job Summary** so a human can scan
   row counts / coverage / reconcile at a glance,
2. uploads `data/processed/*.csv` + `data/audit/*` as a **workflow artifact**
   (90-day retention) — the recoverable deliverable, and
3. **validates the deposit kit** (`DRY_RUN=1`) so a broken citation manifest fails
   the run; the dry run also prints whether a real run would create the dataset or
   add a version to it.

The actual deposit is **opt-in and draft-only** — it never mints/publishes a DOI
unattended (the skill's hard rule: a deposit stops at a draft for human review).
Set the repo variable `DATAVERSE_DEPOSIT=true` to have the monthly run upload the
fresh build as a **draft version** of each pipeline's dataset; a maintainer reviews and publishes. The deposit uses the curl twin (`deposit-dataverse.sh`), which streams large files instead of holding them in memory (#229). Each dataset holds a generated `README.md` and `LICENSE-data.md`, `data/` (from `data/processed/`), `documentation/` (from `docs/`, with `data/lookups/` as `documentation/reference-tables/`), `quality/` (the run's small audit files) (#79), and `code/`: the files git tracks in the pipeline and `pipelines/_core` at the run's commit, as browsable files under the MIT license (#234). The README records the run's commit (`GITHUB_SHA`) and the commands that rebuild it from `code/`. A code file that did not change since the last version is kept, not uploaded again.

| Setting | Kind | Purpose |
|---|---|---|
| `DATAVERSE_DEPOSIT` | variable | `true` enables the draft-deposit step (default off → validate only) |
| `DATAVERSE_URL` | variable | installation, e.g. `https://dataverse.harvard.edu` (script default) |
| `DATAVERSE_COLLECTION` | variable | target collection alias — **must exist and be published** |
| `DATAVERSE_API_TOKEN` | secret | API token for the depositing account (treat like a password) |
| `CDSS_API_KEY` | secret | raises CO DWR/CDSS rate limits. Optional for reservoir and climate-stations; **needed for streamflow**. The keyed daily limit stopped a full-record DWR pull at 207 of 786 series on 2026-12-09 (#128), so streamflow's monthly run pulls only a recent window (about 800 DWR calls, well under a million rows) and merges it onto the history; a run that still misses series exits 4 (partial), so the job fails visibly |
| `STREAMFLOW_BASE_URL` | variable | download URL of the deposited streamflow history (`streamflow.csv`) that the monthly window merges onto (#128). Deposits since #79 turn tabular ingest off, so the file downloads byte for byte; only for a file Dataverse ingested as tabular data (an older deposit) add `format=original`. Unset: the run publishes the window only and its summary says so. A base that ends before the window makes the run exit 5 |
| `STREAMFLOW_BASE_PROVENANCE_URL` | variable | *(optional)* download URL of that history's `provenance.csv`, carried into the run's provenance |
| `USGS_API_KEY` | secret | *(optional)* raises USGS Water Data API rate limits (streamflow); sent only to USGS, as a header |

**First deposit vs. monthly versioning (#200).** Each pipeline has **one** dataset (one
DOI); its persistent id is committed in `pipelines/<pipeline>/dataverse/persistent-id.txt`.
The first deposit is a person running the kit with `--create`, which makes the draft dataset
and fills that file; they commit it in a PR, review the draft, and publish v1.0. From then on
the monthly deposit step adds a **new draft version** of that dataset (metadata from
`dataset.json`; the draft's files made to match the rebuild exactly) and a maintainer
publishes it. The step never creates a dataset: a pipeline whose `persistent-id.txt` is still
empty is skipped with a warning, so `DATAVERSE_DEPOSIT=true` is safe before every pipeline
has its first deposit. It never publishes either (`--publish` is refused in CI). See
`pipelines/<pipeline>/dataverse/DEPOSIT.md` and `pipelines/_core/README.md`, "Dataverse deposits".

## Notes

- Cron is **UTC**. GitHub disables scheduled workflows after ~60 days of repo
  inactivity — fine while the project is active, worth knowing during quiet spells.
- `monthly-data-refresh.yml` requests only `contents: read` because outputs go to
  artifacts / Dataverse, not git. The one exception is **dated snapshots** (#78):
  a pipeline that writes `data/processed/snapshots/*.csv` (today, snowpack's basin
  % of normal) uploads them as a `snapshots-<pipeline>` artifact, and the
  `persist-snapshots` job (the only job with `contents: write`) commits files new to
  the repo via [`persist-snapshots.sh`](../scripts/persist-snapshots.sh). It never
  overwrites a committed snapshot and fails if a refresh produced a different copy
  of one. It runs on live runs of `main` only. The daily
  [`daily-active-calls-archive.yml`](daily-active-calls-archive.yml) (#96) uses the
  same script for admin-calls' daily snapshots of DWR's active-calls list, which DWR
  overwrites in place. The script pushes to `main` directly, so `main`'s rule must not require a pull
  request (it did from 2026-12-09 to 2026-12-16, and every daily archive run in that
  window was refused with `GH013`; 2026-12-09 to 2026-12-15 are missing). If you later choose to commit
  deliverables or open a data-review PR, bump the refresh job to `contents: write`
  (+ `pull-requests: write`).

## Project board sync

[`project-board-sync.yml`](project-board-sync.yml) runs
[`../scripts/project_sync.py`](../scripts/project_sync.py) so the org
[Project board](https://github.com/orgs/CUPIDS-Lab/projects/1) tracks the repo
without hand-editing:

| Item | Board Status |
|---|---|
| any new issue | **Todo** (if it has no Status yet) |
| an open issue that an open PR names with `Closes` / `Fixes` / `Resolves` / `Refs #N` | **In progress** (only from Todo or none) |
| an open PR | **In review** (falls back to In progress if the board has no review column) |
| a closed issue, or a closed / merged PR | **Done** |
| a reopened issue that was Done | **Todo** |

A column a person set by hand (for example *Blocked*) is left alone. Option names
match loosely (`Todo` / `To do` / `Backlog`, …). A daily run reconciles every issue
and PR, so a missed event heals within a day; run it by hand from the Actions tab
(*project-board-sync* → *Run workflow*) for an immediate full sync.

**Setup (one time, by an org owner):** the default `GITHUB_TOKEN` cannot write org
Projects, so add a repository or organization secret **`CUPIDS_TOKEN`** (the older name `PROJECT_TOKEN` also works): a classic PAT with the
`project` and `repo` scopes, or a fine-grained token on the CUPIDS-Lab org with
*Projects: read and write* and this repository's *Issues* and *Pull requests: read*.
Until it exists the job logs a notice and exits green. The rules are unit-tested
offline (`python3 .github/scripts/test_project_sync.py`) at the start of every run.
