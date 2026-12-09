---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Reservoir-storage QA gates before the first Dataverse publish (#36)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "main at fa67b3f (after #134, PR #192); live retrieval run on 31a4b0a"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "One complete keyed live build of pipelines/reservoir-storage on 2026-12-09 (DWR key supplied by the session's network proxy), re-cleaned offline with the #134 screen; a Dataverse draft dry run. No deposit was made."
related:
  - docs/audits/qa/2026-12-09-reservoir-reconciliation.md
  - pipelines/reservoir-storage/docs/data-dictionary.md
  - docs/responsible-data/data-bulletproofing-checklist.md
  - docs/responsible-data/data-quality-checklist.md
tags: [audit, bulletproofing, dataverse, reservoir]
---

# Reservoir-storage QA gates (2026-12-09)

The record of the first **complete** live build of `pipelines/reservoir-storage` since the #38-#41 fixes, run to clear the QA gates in [#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36) before the first Harvard Dataverse publish. It follows the [reconciliation record](2026-12-09-reservoir-reconciliation.md), whose pull stopped at 90 of 118 DWR reservoirs when CDSS answered HTTP 403 without a key. Nothing was published; the processed data are not committed.

## The run

| step | command | when (UTC) | time | result |
|---|---|---|--:|---|
| live build | `CDSS_API_KEY=… uv run python -m reservoir.pipeline --mode live --fresh` | 18:28-18:53 | 1,536 s | exit 4 (coverage, below) |
| re-clean with #134 | stages 2-5 of `reservoir.pipeline.run` on the same `data/original/`, fetch disabled | 19:24-19:26 | 123 s | exit 4 (same 3 reservoirs) |
| Dataverse dry run | `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish` | 19:30 | <1 s | exit 0, left as draft |

The live build ran on main at `31a4b0a`. The #134 capacity screen merged an hour later (`fa67b3f`), so the same raw files were cleaned again with it rather than pulling a second time (the DWR key's daily quota is shared). The CDSS key was used; anonymous CDSS would have stopped near 90 reservoirs as before.

**Retrieval.** 296 series requested (236 DWR, 60 RISE; Northern Water has no series). 284 raw files (700 MB), 11 DWR `ELEV` series answered 404 "no records" (`fetch_nodata.json`; those stations report storage only), and 1 failed with HTTP 500 (`LBBRESCO_ELEV`, Lower Beaver Brook elevation; its storage was retrieved). No 403: **the throttling that cost 28 reservoirs on the earlier pull did not occur.** `data/original/manifest.json` sha256 `cfdd161a9ed9b5503867338685245f593ca1e58cfb581b9befc528bae54b282e`.

## The deliverable (after the #134 screen)

| file | rows | bytes | sha256 |
|---|--:|--:|---|
| `data/processed/reservoir-storage.csv` | 2,135,851 | 243,701,816 | `c72fe40b59e186e6f30c6bd6767b7c8efe957907289c86cef9bebe5eb3b78604` |
| `data/processed/provenance.csv` | | 106,454 | `6ffb0f0ce1d77c9c25d928cae750662fcf7457b65fe54037ae5973bd9da71722` |
| `data/processed/reservoirs.csv` | 138 | 26,269 | `9801c06008ddedc13204ab63eaee75dcd66d02b2a737583d242dacf98f0cde9e` |

The checksums identify this run's files; a rebuild on another day will differ because the sources add a day of data and revise recent values.

| source | variable | rows | reservoirs | null values |
|---|---|--:|--:|--:|
| dwr_cdss | storage_af | 705,667 | 118 | 22,835 |
| dwr_cdss | elevation_ft | 368,331 | 70 | 1,365 |
| reclamation_rise | storage_af | 384,871 | 20 | 1,002 |
| reclamation_rise | elevation_ft | 383,106 | 20 | 1,328 |
| reclamation_rise | release_cfs | 293,876 | 20 | 9 |

Span: 1938-10-01 to 2026-12-08 (DWR from 1985-04-30). 135 reservoirs carry at least one non-null value: all 20 RISE and 115 of 118 DWR.

## Gates

**Coverage — 132 of 135 expected reservoirs present; the gate fails (exit 4).** The three missing:

| reservoir | reason | what it means |
|---|---|---|
| Garnet Mesa (`4103652A`) | `no_data` | CDSS returns only null storage values and no `ELEV`. Not a retrieval loss; the gate will fail every month until this is handled ([#201](https://github.com/CUPIDS-Lab/co-water-data/issues/201)). |
| Pomona (`POMLAKCO`) | `screened` | Reports only a gage height under `ELEV`, which the #40 screen removes. |
| Spring Creek (`SPCRESCO`) | `screened` | The same. |

Pomona and Spring Creek return once [#133](https://github.com/CUPIDS-Lab/co-water-data/issues/133) publishes stage as `gage_height_ft` (maintainer decision, 2026-12-09). So, apart from Garnet Mesa, **the keyed build retrieved every reservoir the gate expects.**

**Reconciliation — 14 of 14 anchors within 1%** (`data/audit/reconcile.json`, unchanged from the committed file): the 4 RISE and 4 DWR reservoirs against Reclamation's published storage. See the [reconciliation record](2026-12-09-reservoir-reconciliation.md).

**Plausibility screen — 313,821 rows removed** (listed in `data/audit/screened_out.csv`):

| rule | rows | note |
|---|--:|---|
| `elevation_out_of_range` | 311,009 | almost all gage heights reported under `ELEV` (#133) |
| `storage_above_capacity` | 1,504 | #134; 29 reservoirs, 821 of them DWR Upper Blue in the 1990s |
| `elevation_off_series` | 590 | |
| `negative_release` | 380 | RISE pump-back and pumped-storage sites |
| `storage_from_screened_elevation` | 204 | #134; includes RISE Horsetooth's 27 storage zeros |
| `elevation_spike` | 134 | |
| `negative_storage` | 0 | |

The screen reports sensibly: every Dillon (3.6-20.3 million acre-ft) and Bear Creek (391,113 acre-ft) value named in #134 is removed; gage-height days keep their storage. `flat_storage_runs.csv` lists 99 flat-lined storage runs above the normal pool for review (71 are Boss Lake's whole-acre-foot readings); they stay published. Without #134, the live build removed 312,113 rows (the first four rules only).

## Bulletproofing checklist, applied

| item | status |
|---|---|
| Record counts against expected totals | ✅ 138 seed reservoirs; 135 with data; the 3 gaps explained above. No silent row limit: DWR pages hold 50,000 rows and every series fit in one page; RISE paginated. |
| `GROUP BY` for duplicates and inconsistent keys | ✅ composite key `(source, reservoir_id, datetime, variable)` enforced unique by the schema; cross-source duplicates are intentional (13 reservoirs, data dictionary). |
| Plausible ranges and dates | ✅ screens above, now including per-reservoir capacity (#134). |
| Missing vs. zero vs. sentinel | ✅ #39; RISE nulls stay NA, zeros stay 0. |
| Recompute a second way | ✅ full-series comparison in the reconciliation record (8 reservoirs). |
| Random sample against the raw source | ✅ 40 random non-null rows (24 RISE, 16 DWR, seed 20261209) matched their raw API responses in `data/original/` exactly. They were not re-checked against the agency web pages: DWR was over its daily limit by then. |
| Surprising results traced | ✅ the coverage gaps and the largest screen counts are traced above. |
| **Independent replication by a second person** | ❌ **open.** Needs a person other than the builder to re-run the pipeline from a clean clone and compare counts and the reconcile table. |
| Data notebook | ✅ this file, the reconciliation record, the decision log. |

The data-quality checklist (`docs/responsible-data/data-quality-checklist.md`) still needs its **human review** for this dataset. The facts it asks about are in the data dictionary's known issues and in this record.

## Dataverse draft dry run

`DRY_RUN=1 … deposit_dataverse.py --no-publish` validated `dataset.json` (title, author, contact, description and subject present; the State of Colorado disclaimer is in the description) and listed 30 uploads: **3 data files** (`reservoir-storage.csv`, `provenance.csv`, `reservoirs.csv`), 16 code files (the `reservoir` package and the notebook), and 11 documentation files (docs, `data/lookups/*` including the new `reservoir_capacities.csv`, README and AGENTS). It ended "Left as DRAFT". No network call was made and no dataset was created.

Two findings for the real deposit:

- **The kit cannot version an existing dataset.** Every run calls `create_dataset`. The persistent id it saves (`dataverse/.dataverse-deposit.json`) is never read back and is git-ignored. Once deposits are switched on, the monthly refresh would open a new dataset each month instead of a new version of one DOI. This is the last checkbox of #36, and it affects all 14 kits: [#200](https://github.com/CUPIDS-Lab/co-water-data/issues/200).
- `reservoir-storage.csv` is 244 MB, well under Harvard Dataverse's 2.5 GiB per-file limit.

## What remains for #36

1. Independent replication by a second person, and the data-quality checklist review.
2. #200: the deposit kit must add a new version to the published dataset.
3. #201 (Garnet Mesa) and #133 (gage height), so a complete monthly refresh can exit 0.
4. The human-reviewed v1.0 deposit and publish, then recording the DOI in the pipeline README and the root `README.md`.
