---
# Versioning
version: "1.0"
status: final
created: 2026-12-16
updated: 2026-12-16
# Provenance
title: "The code in each Dataverse deposit, on the demo server (#234)"
doc_type: audit
project: "Colorado Water Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "claude/code-in-deposit-234 at 181e9d4 and b58e53b"
author: "Claude (Claude Code session)"
generated_by: "Claude Code session"
basis: "The snowpack offline demo build (--mode demo --fresh) deposited by both twins to two existing, unpublished draft datasets on demo.dataverse.org (Dataverse 6.12.1), each result read back through the Native API, then one draft downloaded whole and its code rebuilt and tested. Nothing went to Harvard Dataverse, nothing was created and nothing was published."
related:
  - docs/audits/qa/2026-12-09-dataverse-reader-layout-trial.md
  - pipelines/_core/README.md
  - pipelines/snowpack/dataverse/DEPOSIT.md
tags: [audit, dataverse, deposit, snowpack, code]
---

# The code in each Dataverse deposit, on the demo server (2026-12-16)

The maintainer decided on 2026-12-16 (#234, decision log) that each pipeline's code goes in the same Dataverse dataset as its data, as browsable files under `code/`. This record checks the new kit against a real Dataverse and checks that the deposited code rebuilds from a download. It follows the [reader-layout trial](2026-12-09-dataverse-reader-layout-trial.md) of 2026-12-09.

**Result in short.** Both twins added the same 86 `code/` files, in their folders, with the same checksums. A second run with nothing changed kept all 105 files. A run on a later commit replaced only the 3 code files that commit changed (and `README.md` and `LICENSE-data.md`, which name the commit). The draft, downloaded as one zip, held the code byte for byte as git has it at the commit its README names, and `cd code/snowpack && uv sync --locked --extra dev && uv run pytest -q` passed (53 tests). The demo build run from the downloaded code wrote a `snowpack.csv` identical to the deposited one.

## Setup

- Code: branch `claude/code-in-deposit-234`, first at `181e9d4` (the code change), then at `b58e53b` (the docs). Both were committed and pushed before their runs, so the working copy was clean and each README could name its commit.
- Data: `pipelines/snowpack`, `uv run python -m snowpack.pipeline --mode demo --fresh` (offline fixtures; 12 rows, one station). The data part only needs to be small; the code part is the same for any build.
- Target: `DATAVERSE_URL=https://demo.dataverse.org`. Each twin versioned an existing unpublished draft from the 2026-12-09 trials through `DATAVERSE_PERSISTENT_ID` on the command line (one draft per twin), so no `--create` and no change to `persistent-id.txt`. The network proxy supplied the API token; `DATAVERSE_API_TOKEN` held only a placeholder on the command line.
- Checks: `GET /api/datasets/:persistentId/versions/:latest` after the runs; the whole draft downloaded with `GET /api/access/dataset/:persistentId/versions/:draft` (with the token), unzipped into an empty folder, every `code/` file compared with `git show <commit>:<path>`, then rebuilt.

## What was deposited under `code/`

86 files, 998,285 bytes at `b58e53b` (86 files, 994,211 bytes at `181e9d4`), all category `Code`:

| folder in the dataset | files | what |
|---|--:|---|
| `code/` | 1 | `LICENSE` (the repository's MIT license) |
| `code/snowpack/` | 4 | `README.md`, `AGENTS.md`, `pyproject.toml`, `uv.lock` |
| `code/snowpack/src/snowpack/` (+ `parsers/`) | 17 | the package |
| `code/snowpack/tests/` (+ `fixtures/`) | 19 | 12 test modules, 7 trimmed real AWDB responses |
| `code/snowpack/notebooks/` | 1 | `snowpack-pipeline.ipynb` |
| `code/snowpack/scripts/` | 1 | `build_sites_seed.py` |
| `code/snowpack/docs/` | 3 | the data dictionary, recipes, survey notes |
| `code/snowpack/data/lookups/` | 3 | `sites.csv`, `sources.yaml`, `concepts.yaml` (the seeds the code reads) |
| `code/snowpack/dataverse/` | 5 | the kit, without `persistent-id.txt` |
| `code/_core/` (+ `src/`, `tests/`, `scripts/`, `templates/`) | 32 | the shared library, its tests, lockfile and README |

`code/snowpack/` is 53 files and 654,213 bytes; `code/_core/` is 32 files and 342,960 bytes. Not deposited: `.gitignore`, `.gitkeep`, `dataverse/persistent-id.txt`, and the pipeline's outputs (`data/processed/`, `data/audit/`, `data/original/`), which are already the dataset's `data/` and `quality/`. No tracked file in any pipeline is over the 5 MiB cap; the largest is streamflow's `data/lookups/sites.csv` (811,562 bytes).

## Steps

| step | twin | commit | what | time | exit | result |
|---|---|---|---|--:|--:|---|
| 1 | Python | `181e9d4` | plain run on the 2026-12-09 draft (19 files, old layout) | 71 s | 0 | ✅ `86 add, 7 replace, 12 unchanged, 0 delete` |
| 2 | Python | `181e9d4` | plain run, nothing changed | 1 s | 0 | ✅ `0 add, 0 replace, 105 unchanged, 0 delete` |
| 3 | by hand | `181e9d4` | download the draft zip; compare `code/`; rebuild | | | ✅ 86 of 86 files identical; `uv sync --locked --extra dev` and 53 tests passed |
| 4 | curl | `181e9d4` | plain run on the other 2026-12-09 draft | 68 s | 0 | ✅ `86 add, 7 replace, 12 unchanged, 0 delete` |
| 5 | curl | `181e9d4` | plain run, nothing changed | 2 s | 0 | ✅ `0 add, 0 replace, 105 unchanged, 0 delete` |
| 6 | Python, curl | `b58e53b` | plain run after the docs commit | 2 s each | 0 | ✅ `0 add, 5 replace, 100 unchanged`: `README.md`, `LICENSE-data.md`, `code/_core/README.md`, `code/_core/tests/test_dataverse.py`, `code/snowpack/dataverse/DEPOSIT.md` |
| 7 | Python, curl | `b58e53b` | plain run, nothing changed | 1 s each | 0 | ✅ `0 add, 0 replace, 105 unchanged, 0 delete` |
| 8 | by hand | `b58e53b` | download the curl twin's draft; compare `code/` with `git show b58e53b:...`; rebuild | 9 s | 0 | ✅ 86 of 86 identical; 53 passed; `--mode demo --fresh` wrote a `snowpack.csv` identical to `data/snowpack.csv` |

The 7 replacements in steps 1 and 4 are the README and LICENSE (new commit, new text) and the demo build's run-stamped files (`provenance.csv` and four `quality/` summaries), which were rebuilt that day.

## Findings

**The twins agree byte for byte.** After step 7, the two drafts list the same 105 files, with the same folders, names, categories and checksums, including `README.md` and `LICENSE-data.md`.

**Dataverse keeps the folders.** The draft shows 16 `code/` folders, from `code` to `code/snowpack/tests/fixtures`, and the downloaded zip unpacks into the same tree. Dataverse adds its own `MANIFEST.TXT` at the top of the zip; nothing else differs.

**No ingest under `code/`.** With `tabIngest: false`, `code/snowpack/data/lookups/sites.csv` stayed `text/csv` with `tabularData: false`, the notebook stayed `application/x-ipynb+json`, and the JSON fixtures stayed `application/json`.

**Duplicate content is accepted.** `code/snowpack/docs/` and `code/snowpack/data/lookups/` hold the same bytes as files under `documentation/`. Dataverse accepted every one of those uploads (status OK), on add and on replace.

**Carry-over works for code.** Step 6 replaced only the code files the docs commit changed; the other 83 code files kept their file ids.

**The code rebuilds from the deposit alone.** In the unzipped draft, `code/snowpack` resolves `co-pipeline-core` from `../_core` as it does in the repository. `uv sync --locked --extra dev` installed 119 packages from the deposited `uv.lock`, the 53 offline tests passed, and the demo build ran. The README's live command (`--mode live --fresh`) was not run: it is a full AWDB pull, and the demo build exercises the same code offline.

**Every pipeline, offline.** Separately from the demo server, a tree built only from each pipeline's `code/` files (the same rule, via `deposit_code.py`) passed `uv sync --locked --extra dev && uv run pytest -q` for all fourteen pipelines. That needed `code_extra` for the twelve pipelines that read `pipelines/dwr-reference/data/lookups/`, and for the three whose tests read a sibling's seed. dwr-reference skips its six sibling-seed checks there, as it does in any checkout without those seeds.

## Clean-up

- No `--create`, no `--publish`; `persistent-id.txt` was never written. The two demo drafts were left as drafts.
- The demo build's outputs stayed in the git-ignored `data/` folders of a scratch worktree, and the downloads in a scratch folder; both were deleted afterwards.
