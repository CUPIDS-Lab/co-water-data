---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Dataverse reader-first layout on the demo server (#79)"
doc_type: audit
project: "Colorado Water Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "claude/dataverse-reader-layout at 8d306f6"
author: "Claude (Claude Code session)"
generated_by: "Claude Code session"
basis: "The snowpack offline demo build (--mode demo --fresh) deposited by both twins to demo.dataverse.org (Dataverse 6.12.1) in the maintainer's demo collection, each result read back through the Native API. Nothing went to Harvard Dataverse and nothing was published."
related:
  - docs/audits/qa/2026-12-09-dataverse-demo-trial.md
  - pipelines/_core/README.md
  - pipelines/snowpack/dataverse/DEPOSIT.md
tags: [audit, dataverse, deposit, snowpack]
---

# Dataverse reader-first layout on the demo server (2026-12-09)

The maintainer's four decisions of 2026-12-09 (decision log) changed what a deposit holds: data and documentation only, one reader-first layout, a README generated for each deposit with the commit and the rebuild commands, and no tabular ingest. This record checks the new kit against a real Dataverse. It follows the [first demo trial](2026-12-09-dataverse-demo-trial.md) earlier the same day.

**Result in short.** Both twins deposited the same 20 files, in the designed folders and categories, with byte-identical `README.md` and `LICENSE-data.md`. No CSV was ingested, on add or on replace. A second run with nothing changed kept all 20 files, in both twins.

## Setup

- Code: branch `claude/dataverse-reader-layout` at commit `8d306f6`, committed and pushed before the trial, so the working copy was clean and the README could name that commit.
- Data: `pipelines/snowpack`, `uv run python -m snowpack.pipeline --mode demo --fresh` (offline fixtures; 12 rows, one station). The demo build is enough to check the layout; the first trial already moved the full 397 MB table.
- Target: `DATAVERSE_URL=https://demo.dataverse.org`, the maintainer's demo collection. The network proxy supplied the API token; `DATAVERSE_API_TOKEN` held only a placeholder on the command line.
- Checks: `GET /api/datasets/:persistentId/versions/:latest` after each run; the two generated files downloaded with `GET /api/access/datafile/{id}` and their SHA-256 compared.

## What was deposited

The layout as Dataverse shows it (folder, file, category):

```
README.md                                         Documentation
LICENSE-data.md                                   Documentation
data/
  snowpack.csv                                    Data
  provenance.csv                                  Data
documentation/
  data-dictionary.md                              Documentation
  filter-pivot-recipes.md                         Documentation
  survey-notes.md                                 Documentation
  variables.csv                                   Documentation
  reference-tables/
    concepts.yaml                                 Documentation
    sites.csv                                     Documentation
    sources.yaml                                  Documentation
quality/
  summary-latest.md                               Documentation
  summary-20261209T220918Z.md                     Documentation
  raw-profile-20261209T220917Z.md                 Documentation
  coverage-20261209T220918Z.md                    Documentation
  basin-percent-normal-20261209T220918Z.md        Documentation
  basin-percent-normal.json                       Documentation
  reconcile-cross-source.json                     Documentation
  survey_date_repairs.csv                         Documentation
  survey_date_repairs.json                        Documentation
```

No `src/`, `notebooks/`, pipeline `README.md` or `AGENTS.md`. The dataset's license is CC BY 4.0. The demo build wrote no snapshot, so there is no `data/snapshots/` here; the offline tests cover it.

## Steps

| step | twin | what | time | exit | result |
|---|---|---|--:|--:|---|
| 1 | Python | `--create` | 15 s | 0 | ✅ draft created; 20 added |
| 2 | Python | plain run, nothing changed | 1 s | 0 | ✅ `0 add, 0 replace, 20 unchanged, 0 delete` |
| 3 | Python | plain run after appending a row to `snowpack.csv` | 1 s | 0 | ✅ `2 replace` (`data/snowpack.csv`, and `README.md`, whose checksum table changed) |
| 4 | by hand | control: replace `quality/survey_date_repairs.csv` through the API **without** `tabIngest` | | | the file became `survey_date_repairs.tab` (ingested) |
| 5 | Python | plain run | 1 s | 0 | ✅ `1 replace`: the kit put back the CSV, not ingested |
| 6 | Python | plain run after restoring `snowpack.csv`, then once more | 1 s each | 0 | ✅ `2 replace`, then `20 unchanged` |
| 7 | curl | `--create` on a second dataset (`persistent-id.txt` restored with `git checkout` first) | 14 s | 0 | ✅ draft created; 20 added |
| 8 | curl | plain run, nothing changed | 1 s | 0 | ✅ `0 add, 0 replace, 20 unchanged, 0 delete` |

## Findings

**The twins agree byte for byte.** For each of the 20 files, the folder, name, category and SHA-256 are the same in the Python twin's dataset (after step 6) and the curl twin's. That includes the generated files:

| file | SHA-256 (both twins) |
|---|---|
| `README.md` | `56bfd16f755e89ef408f5df6f2473bb89b560c7ad6979e5dcb8cc3e8c1fc7563` |
| `LICENSE-data.md` | `76770495abc8c59f1867980802551ab56c6b0749b5e978d279187ec62f8eb22f` |

The README names commit `8d306f6…` and links `pipelines/snowpack` at that commit, with no "uncommitted changes" warning. Its checksum table matches the deposited `snowpack.csv` (12 rows) and `provenance.csv` (1 row).

**`tabIngest: false` works on add and on replace.** The Native API guide for 6.12.1 documents the parameter under "Add a File to a Dataset": "Whether or not the file skips tabular ingest. If the tabIngest parameter is not specified, it defaults to true." Its "Replacing Files" section does not list it. On the demo server every CSV added with `tabIngest: false` stayed `text/csv` with `tabularData: false`. A replace with `tabIngest: false` (step 3) did too. The control (step 4) shows the flag is what does it: the same replace call without it produced an ingested `.tab`, and the kit's next run (step 5) replaced that with a plain CSV again. So no delete-and-add fallback is needed. The kit keeps matching on `originalFileName`, so a file an older deposit let Dataverse ingest is still recognized and replaced.

**One cosmetic difference.** After the Python twin's replace in step 6, Dataverse typed `README.md` as `text/plain`; the curl twin's add typed it `text/markdown`. The bytes are the same. The Python client sends no content type and Dataverse guessed differently on replace. It does not affect the download or the checksum.

## Clean-up

- `pipelines/snowpack/dataverse/persistent-id.txt` was restored with `git checkout` after each create, so no demo id is committed.
- The two demo datasets were left as drafts for the maintainer to look at. Neither was published.
- The demo build's outputs stayed in the git-ignored `data/` folders of a scratch worktree and were deleted with it.
