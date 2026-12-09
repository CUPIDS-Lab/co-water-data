---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Snowpack QA gates before the first Dataverse publish (#79)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "main at d032941"
author: "Claude (Claude Code session)"
generated_by: "Claude Code session"
basis: "One complete live build of pipelines/snowpack on 2026-12-09 (NRCS AWDB, no key; all 199 seed stations, full period of record), checks run on its raw and processed files, one extra AWDB request for NRCS's published medians, and a Dataverse dry run. No deposit was made."
related:
  - docs/audits/qa/2026-12-09-reservoir-qa-gates.md
  - docs/audits/qa/2026-06-23-pipelines-qa.md
  - pipelines/snowpack/docs/data-dictionary.md
  - docs/responsible-data/data-bulletproofing-checklist.md
  - docs/responsible-data/data-quality-checklist.md
tags: [audit, bulletproofing, dataverse, snowpack]
---

# Snowpack QA gates (2026-12-09)

The record of the first **complete** live build of `pipelines/snowpack`, run to clear the QA gates in [#79](https://github.com/CUPIDS-Lab/co-water-data/issues/79) before the first Harvard Dataverse publish. It follows the [reservoir QA gates](2026-12-09-reservoir-qa-gates.md). Nothing was published. The processed data are not committed.

**Result in short.** The pull was clean: 199 of 199 stations, no errors. The SNOTEL data match NRCS exactly. Two defects remain: snow-course dates ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222), blocking) and the basin normal ([#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)).

## The run

All commands ran in `pipelines/snowpack` on main at `d032941`.

| step | command | when (UTC) | time | result |
|---|---|---|--:|---|
| environment | `uv sync --locked --extra dev` | 20:27 | | ok |
| tests | `uv run pytest -q` | 20:27 | 2 s | 33 passed, exit 0 |
| live build | `uv run python -m snowpack.pipeline --mode live --fresh` | 20:27:35-20:37:01 | 566 s | exit 0 |
| NRCS medians (cross-check) | one AWDB `data` request, `WTEQ`, `centralTendencyType=MEDIAN`, 118 SNOTEL stations, 2026-12-08 | 20:39 | <2 s | HTTP 200 |
| Dataverse dry run | `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py` | 20:40:59 | <1 s | exit 0, `path = CREATE` |

The fetch took about 8 minutes (20:27:35-20:35:42). Cleaning and the audits took 79 s. AWDB needs no key and did not throttle: the pipeline's 0.3 s delay between requests was the only pacing. No DWR or CDSS call was made.

**Retrieval.** 199 requests, one per station (118 SNOTEL, 81 snow courses), each for the full period of record. 199 raw files, 196,342,681 bytes (SNOTEL 192,200,938; snow courses 4,119,330). 0 errors, 0 no-data (`fetch_errors.json` is `[]`). `data/original/manifest.json` sha256 `35e5d3f9e9f916f0d8e9fc6fdb9236ad6fa08b50661a8b5d4c6eac832112189c`. Every file matched its manifest checksum, and all 199 `provenance.csv` checksums are in the manifest.

## The deliverable

| file | rows | bytes | sha256 |
|---|--:|--:|---|
| `data/processed/snowpack.csv` | 3,995,229 | 393,142,895 | `4abe1402e9dd106524b27fd7fe3e3b39bce5ef90ab614ac29bacec6b28a60733` |
| `data/processed/provenance.csv` | 199 | 76,893 | `5a7a22cb85eac2d286bea43735a979b719dd84a5cb09b1fe0de9025da021ebe2` |
| `data/processed/snapshots/basin_pct_normal_2026-12-09.csv` | 11 | 1,059 | `c32696a2a947e0b1afeecbef9cbccfff0af931baf83cacd2f33697ef2b1f30c3` |
| `data/processed/snapshots/station_swe_2026-12-09.csv` | 118 | 13,831 | `7085edd79db02d9b1cea03a52f16e92e235127cf25d3960f500a727f289dc282` |

The checksums identify this run's files. A rebuild on another day will differ: NRCS adds a day of data and revises provisional values. The two snapshot files are the append-only pair the monthly refresh commits (#78). This QA run did **not** commit them.

| source | variable | rows | stations | null values | first | last |
|---|---|--:|--:|--:|---|---|
| nrcs_snotel | swe_in | 1,504,433 | 118 | 38 | 1978-09-30 | 2026-12-08 |
| nrcs_snotel | precip_accum_in | 1,504,427 | 118 | 85 | 1978-10-01 | 2026-12-08 |
| nrcs_snotel | snow_depth_in | 941,066 | 118 | 54 | 1996-11-05 | 2026-12-08 |
| nrcs_snowcourse | swe_in | 22,746 | 81 | 0 | 1936-01-28 | 2026-04-30 |
| nrcs_snowcourse | snow_depth_in | 22,557 | 81 | 0 | 1936-01-28 | 2026-04-30 |

Span: **1936-01-28 to 2026-12-08**. Median station record: 46 years. All values are in inches.

**Basin % of normal** (the headline product), as of 2026-12-08: **statewide 84%** (114 SNOTEL stations). By basin: Arkansas 104%, Colorado 66%, Dolores-San Miguel 114%, Gunnison 105%, North Platte 61%, Rio Grande 130%, San Juan 126%, South Platte 62%, White 58%, Yampa-Green 48%. Early December figures swing a lot on small totals.

## Gates

**Coverage: 199 of 199 stations.** All 118 SNOTEL stations reported in December 2026. Two snow courses in the "active" seed have no recent survey: Lostman (`06K49`, last 2024-02-28) and Upper San Juan (`06M03`, last 2023-04-28). SNOTEL daily completeness, first to last day: SWE median 100% (lowest 97.8%), precipitation median 100% (lowest 95.9%), snow depth median 98.8% (lowest 70.2%, Tower).

**Key and schema.** 0 duplicate `(source, site_id, datetime, variable)` keys. One name per station. One unit per variable. No time-of-day parts. ASCII, no carriage returns.

**Ranges.** No negative values (the parser maps AWDB's negative sentinels to NA). Highest SWE 79.7 in, highest depth 184 in, highest water-year precipitation 85.3 in: all Tower (`825:CO:SNTL`) in 2011, Colorado's snowiest station in a record year. Plausible, but an expert should confirm.

**Physically impossible pairs (published as served).** On 9,014 station-days SWE exceeds snow depth (9,005 SNOTEL, 9 snow course), about 1% of days with both. 8,047 have depth 0, mostly in October and November, when the depth sensor reads bare ground and the pillow reads a little SWE. Only 815 have depth 0 and SWE of 1 in or more. `precip_accum_in` drops within a water year on 130 of 1,500,102 day-steps (9 by more than 1 in). These are source artifacts; the pipeline keeps the values and their NRCS flags. They are now listed in the data dictionary's known issues. Whether to add a flag column is a maintainer decision.

**Snow-course dates: fails ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222), blocking).** The parser dates each snow-course value by its `collectionDate`. Comparing that with each value's survey period (`year`, `month`, `monthPart`) in the raw files:

| problem | values | stations |
|---|--:|--:|
| `collectionDate` more than 45 days from its period (published on the wrong date) | 190 | 22 |
| no `collectionDate` (dropped by the parser) | 45 | 20 |
| two or three surveys share one `collectionDate` (all but one dropped) | 28 | 12 |

Examples: Lake Irene's 1986 May and June surveys are dated 1985-09-01 to 1985-11-01, so the deliverable shows 41.0 in of SWE on 1985-09-01. `06L09` has 122 values dated the September before their April survey. Five 2024-2026 surveys are dated exactly a year early. So 73 values are lost without a trace (in 10 of the 26 collisions the dropped value differs from the kept one). This is about 0.6% of the snow-course record, but a DOI would freeze it.

**SNOTEL against NRCS's own numbers: passes.** For 2026-12-08, the pipeline's current SWE equals the value AWDB serves with its medians at all 117 stations it returned.

**Basin % of normal, recomputed with NRCS's medians: partly passes ([#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)).** Where both have a 1991-2020 median (104 stations), they agree within 0.5 in at 103 (within 0.1 in at 75). Statewide the result is 84% both ways. But NRCS publishes no median for 14 stations, and the pipeline computes one anyway for 10 of them (7 stations that began in 2004-2016, plus Phantom Valley, Stillwater Creek and Trapper Lake). That moves some basins: Dolores-San Miguel 114% here vs 98% with NRCS medians only, Gunnison 105% vs 99%, Arkansas 104% vs 101%, Rio Grande 130% vs 126%.

**SNOTEL against snow courses: passes as a sanity check.** `reconcile_cross_source` found 27 co-located pairs. 20 agree within its tolerance (25% or 2 in) on at least half their shared dates. The pipeline log's "worst agreement 1% (Lake Irene)" is not a data error: that pair joins Lake Irene SNOTEL (10,680 ft) to the Milner Pass snow course (9,730 ft) 1.9 km away, matched by distance, not name. Kiln with Nast Lake (920 ft lower) and Niwot with University Camp are the same kind of pair. Wild Basin is a real site difference: the two sites are 90 m apart, and SNOTEL reads higher on all 82 shared dates (median 4.65 in). Park Cone, read by the same parser, agrees within 0.7 in. Matching pairs by distance across about 1,000 ft of elevation makes the log line misleading; a future audit could require a similar elevation.

**Provenance: passes.** `provenance.csv` has one row per raw file (199), with source URL, sha256, parser, license ("Public domain (U.S. federal — USDA NRCS)") and `extraction_quality=clean` on every row. `retrieved_at` is one timestamp (20:35:42Z, the end of the pull) on every row, not the time of each request.

## Bulletproofing checklist, applied

| item | status |
|---|---|
| Record counts against expected totals | ✅ 199 of 199 seed stations; every SNOTEL series reaches 2026-12-08. No row limit: AWDB returns a station's full record in one response. ❌ for snow-course values: 73 dropped (#222). |
| `GROUP BY` for duplicates and inconsistent keys | ✅ key unique; one name per station; SNOTEL and snow courses are distinct sites by design (data dictionary). The day de-duplication hid the #222 collisions. |
| Plausible ranges and dates | ⚠️ ranges plausible; 190 snow-course values misdated (#222); 9,014 SWE-above-depth days documented, not flagged. |
| Missing vs. zero vs. sentinel | ✅ negatives → NA; 177 SNOTEL NAs kept as NA; off-season zeros are real zeros. |
| Recompute a second way | ⚠️ statewide % of normal matches NRCS medians (84%); some basins do not (#223). |
| Random sample against the raw source | ✅ 40 random non-null rows (all SNOTEL, seed 20261209) and 20 random snow-course rows (same seed) matched their raw AWDB responses exactly. They were checked against the saved API responses, not against NRCS web pages; the 117-station current-value check above is the comparison with NRCS's service. |
| Surprising results traced | ✅ Lake Irene, Wild Basin, Tower 2011 and the impossible pairs are traced above. |
| **Independent replication by a second person** | ❌ **open.** Needs a person other than the builder to re-run the build from a clean clone and compare the counts and the % of normal table. |
| Data notebook | ✅ this file and the data dictionary's known issues. |

## Data-quality checklist: what the data show

The checklist needs a **person's review** for this dataset. These are the facts an agent could check:

- **Source issues.** Snow-course dates (#222). Impossible SWE-above-depth days and small precipitation dips (above). No sentinel values remain. Names, date formats and units are consistent. No truncation.
- **Your issues.** No encoding problems. The grain is daily per station (snow courses are surveys, mostly monthly January to May). % of normal uses a day-of-year median, so it accounts for season. A person still has to state the sampling limits: SNOTEL and snow courses are sited for water-supply forecasting in high terrain, not as a random sample of the state.
- **Expert questions.** Tower 2011 extremes; the Wild Basin offset; whether short-record stations belong in basin normals (#223).
- **Programmer questions.** None beyond #222 and #223.

## Dataverse dry run

`DRY_RUN=1 … deposit_dataverse.py` validated `dataset.json` and printed `path = CREATE (needs --create)`: no dataset is recorded in `dataverse/persistent-id.txt`. Target `https://dataverse.harvard.edu`, collection `cupids-lab`. It listed 29 uploads: **4 data files** (`snowpack.csv`, `provenance.csv` and the two 2026-12-09 snapshots), 16 code files (the `snowpack` package and the notebook), and 9 documentation files (data dictionary, recipes, survey notes, `variables.csv`, the three `data/lookups` files, README and AGENTS). No network call was made and no dataset was created. `snowpack.csv` is 393 MB, well under Harvard Dataverse's 2.5 GiB per-file limit.

## What remains before a v1.0 publish

1. Fix the snow-course dates ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222)) and decide the basin normal ([#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)); then rebuild.
2. Independent replication by a second person, and a person's review of the data-quality checklist.
3. A trial deposit on `demo.dataverse.org` by a person (`DEPOSIT.md`), then reverting the demo id in `persistent-id.txt`.
4. Confirm the real collection alias. `cupids-lab` is still a placeholder.
5. The first real deposit with `--create` by a person, commit `persistent-id.txt`, review the draft, publish with `--publish`, and record the DOI in the pipeline README and the root `README.md`.

Other observation: `uv run pytest` writes two `basin-percent-normal-*.md` reports into the real `data/audit/` (git-ignored). Harmless, but the tests are not fully hermetic.
