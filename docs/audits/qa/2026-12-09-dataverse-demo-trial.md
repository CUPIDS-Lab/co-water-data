---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "First Dataverse deposit trial on demo.dataverse.org (#79)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "main at 0b68804"
author: "Claude (Claude Code session)"
generated_by: "Claude Code session"
basis: "One complete live build of pipelines/snowpack on 2026-12-09 (NRCS AWDB, no key) after #222 and #223, then both deposit twins run end to end against demo.dataverse.org (Dataverse 6.12.1) in the maintainer's demo collection, with every result checked through the Native API. Nothing went to Harvard Dataverse."
related:
  - docs/audits/qa/2026-12-09-snowpack-qa-gates.md
  - pipelines/_core/README.md
  - pipelines/snowpack/dataverse/DEPOSIT.md
tags: [audit, dataverse, deposit, snowpack]
---

# Dataverse deposit trial on the demo server (2026-12-09)

The first end-to-end run of the Dataverse deposit kit against a real Dataverse. Until now the kit had only run against the fake Native API in `pipelines/_core/tests/fake_dataverse.py`. The trial used the snowpack pipeline (NRCS only, no DWR quota) and the demo server `https://demo.dataverse.org`, whose DOIs are test DOIs. Nothing was sent to `https://dataverse.harvard.edu`.

**Result in short.** Create, versioning, file sync and the refusals all work on a real server, for both twins. `--publish` did not work: the kits called a path Dataverse does not have, and then took Dataverse's "publishing in the background" answer for an error ([#227](https://github.com/CUPIDS-Lab/co-water-data/issues/227), blocking). The fix is [#228](https://github.com/CUPIDS-Lab/co-water-data/pull/228); with it, both twins published on the demo server. The Python twin holds each upload in memory; the monthly refresh uses it for every pipeline ([#229](https://github.com/CUPIDS-Lab/co-water-data/issues/229)).

## Setup

- Code: `main` at `0b68804`, which includes the snow-course date fix ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222)) and NRCS-only basin medians ([#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)).
- Target: `DATAVERSE_URL=https://demo.dataverse.org`, the maintainer's demo collection. The API token was supplied by the session's network proxy. `DATAVERSE_API_TOKEN` held only a placeholder, and no token was written to any file.
- Each kit run's start time, duration, exit code and peak memory were measured with a small wrapper. All times are UTC.
- Results were checked with `GET /api/datasets/:persistentId/` and `.../versions/...` calls. Every file was compared with the local file by folder plus name, size, SHA-256 checksum and category.

## The build

All commands ran in `pipelines/snowpack`.

| step | command | start | time | result |
|---|---|---|--:|---|
| environment | `uv sync --locked --extra dev` | 21:22 | | ok |
| tests | `uv run pytest -q` | 21:22 | 4 s | 49 passed |
| live build | `uv run python -m snowpack.pipeline --mode live --fresh` | 21:22:54 | 1,080 s | exit 0; 197 of 199 stations |
| fill the gaps | `uv run python -m snowpack.pipeline --mode live --no-fresh` | 21:41:27 | 96 s | exit 0; 199 of 199 stations, 0 errors |

AWDB answered HTTP 500 for two stations in the fresh run (SNOTEL `387:CO:SNTL` and snow course `05J24:CO:SNOW`). The pipeline logged them in `fetch_errors.json` and exited 0, as designed ("errors durable, not fatal"). The `--no-fresh` run reused the 197 cached files and fetched only the two missing ones. The fetch was slower than in the QA gates run (about 15 minutes against 8).

**The deliverable.** 3,995,302 rows, 1936-01-28 to 2026-12-08.

| source | variable | rows | stations |
|---|---|--:|--:|
| nrcs_snotel | swe_in | 1,504,433 | 118 |
| nrcs_snotel | precip_accum_in | 1,504,427 | 118 |
| nrcs_snotel | snow_depth_in | 941,066 | 118 |
| nrcs_snowcourse | swe_in | 22,787 | 81 |
| nrcs_snowcourse | snow_depth_in | 22,589 | 81 |

| file | bytes | sha256 |
|---|--:|---|
| `data/processed/snowpack.csv` | 397,155,312 | `a6d4ba76f0713f666f735922b868dd5fb42ab446f47a72fec332110b55335c52` |
| `data/processed/provenance.csv` | 78,883 | `5648c3fce48a3c8803c881e06e3a949ba6642030186f87606e3c4a790ef49f99` |
| `data/processed/snapshots/basin_pct_normal_2026-12-09.csv` | 1,086 | `f69ced4b1b31c43a653af847d4e8026c9a9c14923092f6ac03de6992c085c780` |
| `data/processed/snapshots/station_swe_2026-12-09.csv` | 13,977 | `589c7c77d9d0e90d0d91ec3727ca047d08d809585d0a652c034adb0a0e15a7fb` |

**#222 (snow-course dates).** 323 values at 36 stations were dated from their survey period: 39 had no `collectionDate`, 190 had one far from their period, and 94 were in a collision. None were left unresolved or undatable. The snow-course record now has 41 more SWE values and 32 more depth values than in the QA gates run. That matches the 73 values that run dropped.

**#223 (basin % of normal).** Statewide **84%** of the NRCS median (104 stations). 14 stations with no NRCS median are left out of the basin sums. By basin: Arkansas 101%, Colorado 68%, Dolores-San Miguel 98%, Gunnison 99%, North Platte 61%, Rio Grande 126%, San Juan 129%, South Platte 63%, White 58%, Yampa-Green 46%. Dolores-San Miguel, Gunnison, Arkansas and Rio Grande now equal the NRCS-only figures the QA gates record computed by hand.

The snapshot pair was written by the fresh run and not rewritten by the `--no-fresh` run (snapshots are for full live runs). Its basin figures equal the second run's. The snapshots were not committed.

## The Python twin (`deposit_dataverse.py`)

| step | what | start | time | exit | result |
|---|---|---|--:|--:|---|
| a | `DRY_RUN=1` | 21:43:11 | <1 s | 0 | ✅ `path = CREATE`; 31 files: 4 data, 18 code, 9 documentation |
| b | `--create` | 21:43:26 | 90 s | 0 | ✅ draft created, `persistent-id.txt` written; 31 added |
| c | plain run, nothing changed | 21:45:12 | 1 s | 0 | ✅ `0 add, 0 replace, 31 unchanged, 0 delete` |
| d | plain run after a local change, add and removal | 21:45:21 | 3 s | 0 | ✅ `1 add, 1 replace, 29 unchanged, 1 delete` |
| e | `--publish` | 21:45:38 | 2 s | 1 | ❌ 404 on the publish call (#227) |
| f | plain run after publish | 21:48:45 | 14 s | 0 | ✅ new draft on the same dataset |
| g | refusals | 21:49:15 | <1 s each | 2 | ✅ all three refused |

**b. Create.** The draft is in the maintainer's demo collection, which holds no other dataset. Its title, alternative URL, authors, contact, description, subject and keywords equal `dataset.json`. The license is CC BY 4.0. All 31 files are there, and each name keeps its sub-folder (`code/snowpack/parsers/_awdb.py`, `data/processed/snapshots/...`). Sizes, SHA-256 checksums and categories all match the local files. Dataverse ingested five small CSVs as tabular files (`.tab`, with the original name kept). It stored `snowpack.csv` as a plain CSV. The kit matches files on the original name, so both cases work. Peak memory was 791 MiB, about twice the 397 MB `snowpack.csv`, because the Python client builds each upload in memory.

**d. Replace, add, delete.** One documentation file was changed locally (a line appended to `docs/filter-pivot-recipes.md`), a new one was added (`docs/demo-trial-note.md`), and one data file was moved out of the deposit set (`station_swe_2026-12-09.csv`). The kit's file list needed no code change. On the demo server the draft then held the changed file, the new file, and no `station_swe` file, and all 31 files matched the local set. The draft had never been published, so Dataverse gave the replaced file a new id with no link to the old one. That is expected for a file that was never released.

**e. Publish: fails.** The kit called `POST /api/datasets/:persistentId/actions/publish`. Dataverse answered `404: API endpoint does not exist on this server`. The Native API path is `actions/:publish`. A run with only the path corrected reached the server, which answered HTTP 202 with status `WORKFLOW_IN_PROGRESS`. The kit took that for an error and exited 1, but the server released version 1.0 four seconds later (21:47:02). Both faults are in both twins. The fake Native API had accepted the wrong path and answered `OK`, so the tests passed. Issue [#227](https://github.com/CUPIDS-Lab/co-water-data/issues/227); fix [#228](https://github.com/CUPIDS-Lab/co-water-data/pull/228). With the fix, the Python twin published the open draft of this dataset as version 2.0 (21:52:05, 33 s, exit 0). Most of that time was the wait for the background publication.

**f. New version after publish.** The run opened a draft on the same persistent id (`1 add, 1 replace, 29 unchanged, 1 delete`). The dataset then had a released 1.0 and a draft. The collection still held one dataset. The replaced file now carries `previousDataFileId` pointing at its 1.0 copy, so its history survives. Dataverse numbers a draft when it is published; the kit publishes major versions, so this draft became 2.0. A second change to the same file in the same open draft (21:49:06, 2 s, exit 0) replaced it again, and its history still pointed at the 1.0 copy. That is the case of two monthly refreshes before a person publishes.

**g. Refusals.** With `persistent-id.txt` filled in:

- `--create` refused: the dataset already exists and a second DOI would be minted.
- `DATAVERSE_URL=https://example.invalid` refused the server mismatch. It printed no `Target:` line and made no network call.
- `GITHUB_ACTIONS=true` with `--publish` refused before any network call.

## The curl twin (`deposit-dataverse.sh`)

`persistent-id.txt` was restored with `git checkout` first, so this made a second demo dataset.

| step | what | start | time | exit | result |
|---|---|---|--:|--:|---|
| dry run | `DRY_RUN=1` | 21:49 | <1 s | 0 | ✅ `path = CREATE`, the same 31 files |
| create | `--create` | 21:49:22 | 87 s | 0 | ✅ draft created; 31 added; all 31 match on demo |
| plain run | nothing changed | 21:50:57 | 1 s | 0 | ✅ `0 add, 0 replace, 31 unchanged, 0 delete` |
| refusals | `--create`, server mismatch, CI `--publish` | 21:51:10 | <1 s | 2 | ✅ all three refused |
| publish | `--publish` | 21:51:10 | 2 s | 1 | ❌ the same 404 (#227) |
| publish, fixed | `--publish` with the #228 library | 21:51:22 | 33 s | 0 | ✅ version 1.0 released |

**Time and memory on the largest file.** The curl twin streams each upload from disk. Its peak memory was 13 MiB for the whole create run, against 791 MiB for the Python twin. Both took about 90 s for the 31 files, nearly all of it `snowpack.csv`. The Python twin would need about 4 GB for streamflow's 2 GB `streamflow.csv`. The docs already say to use the curl twin above about 1 GB, but the monthly refresh runs the Python twin for every pipeline ([#229](https://github.com/CUPIDS-Lab/co-water-data/issues/229)).

The fixed publish was run through a scratch wrapper that used the snowpack kit's upload list and sourced the #228 branch's shared script. No committed file was changed for the trial.

## Clean-up

- `dataverse/persistent-id.txt` was restored with `git checkout`, so no demo id is committed. The local changes from step d were undone.
- The two demo datasets were left on the demo server for the maintainer to look at. The first has released versions 1.0 and 2.0. The second has a released 1.0.
- The build data (raw cache, processed files, snapshots) were deleted with the worktree.

## Bugs and issues

| issue | what | status |
|---|---|---|
| [#227](https://github.com/CUPIDS-Lab/co-water-data/issues/227) (blocking) | `--publish` calls `actions/publish` (404), then treats the 202 background publication as an error. Both twins. | fixed in [#228](https://github.com/CUPIDS-Lab/co-water-data/pull/228), with offline tests |
| [#229](https://github.com/CUPIDS-Lab/co-water-data/issues/229) | the monthly refresh deposits with the Python twin, which holds each upload in memory | open |

**Observation.** AWDB's two HTTP 500s left the fresh build at 197 of 199 stations with exit 0. In the monthly refresh, a run like that would put a draft version with two stations missing. A person reviewing the draft before publishing would need to check the station count. The coverage report in `data/audit/` shows it.

## What remains before the production deposits

1. Merge [#228](https://github.com/CUPIDS-Lab/co-water-data/pull/228), so `--publish` works.
2. Confirm the real collection alias. `cupids-lab` is still a placeholder.
3. For each pipeline, a person runs `--create` against Harvard Dataverse, commits `dataverse/persistent-id.txt` in a PR right away, reviews the draft in the web UI, and publishes with `--publish`.
4. Record each DOI in the pipeline README and `CHANGELOG.md`.
5. For snowpack, the items still open in the [QA gates record](2026-12-09-snowpack-qa-gates.md): replication by a second person and a person's review of the data-quality checklist.
6. Decide [#229](https://github.com/CUPIDS-Lab/co-water-data/issues/229) before the monthly refresh deposits streamflow.
