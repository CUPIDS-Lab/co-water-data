---
# Versioning
version: "1.0"
status: final
created: 2026-12-10
updated: 2026-12-10
# Provenance
title: "Streamflow: the keyed monthly window at 1,122 series (#128)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "pipelines/streamflow at origin/main b9611b8 (after #204)"
author: "Claude Code session"
generated_by: "Claude Code session"
basis: "One live run of the active tier's monthly window (`--mode live --fresh --recent`, no `--base`) with the CDSS key, 2026-12-10 07:26-07:43 UTC, on the default rate limit."
related:
  - docs/audits/qa/2026-12-09-streamflow-keyed-refresh.md
  - pipelines/streamflow/AGENTS.md
  - pipelines/streamflow/README.md
  - .github/workflows/monthly-data-refresh.yml
tags: [audit, streamflow, refresh, rate-limits]
---

# Streamflow: the keyed monthly window at 1,122 series (2026-12-10)

Issue [#128](https://github.com/CUPIDS-Lab/co-water-data/issues/128) asked whether the monthly refresh of the active tier works with the CDSS key. On 2026-12-09 the full-record pull did not: DWR's daily limit stopped it after 207 of 786 DWR series ([audit](2026-12-09-streamflow-keyed-refresh.md)). The maintainer decided the monthly run would pull a recent window and merge it onto the deposited history (#204). This run checks that window.

**Verdict: the window works.** All 1,122 series came back in 16.5 minutes with no errors, no throttling and exit code 0. DWR sent about 309,000 rows in 786 calls, about half the anonymous daily row limit. The full history and the `--base` merge are still to come (see "What remains").

## The run

| | |
|---|---|
| Command | `CDSS_API_KEY=… uv run python -m streamflow.pipeline --mode live --fresh --recent` |
| Window | from 2025-10-01 (October 1 of the previous water year) to the latest value |
| Wall time | **16.5 min** (992 s), fetch through audits |
| Series fetched | **1,122 of 1,122**: USGS 336 / 336, DWR 786 / 786; 0 no-data; 0 errors |
| `fetch_errors.json` | empty (`[]`); no `skipped_after_throttle` entry |
| Raw JSON | 135 MB |
| Rows | **435,786** (USGS 127,020 to 2026-12-09; DWR 308,766 to 2026-12-08) |
| Null values | USGS 3,694; DWR 11,429 |
| `streamflow.csv` | 55,233,405 bytes (127 bytes a row); sha256 `c7f856f1215f8bf80aaa0623cfe9b1d6418c6c4b218c06f0e50024b2bd6f0eb5` |
| Exit code | **0** |

The README's estimate was 340,000 to 550,000 DWR rows for a window of 14 to 23 months. This December window (14 months) came to 308,766, under the estimate, because some series have gaps. Both numbers are under the anonymous limit of 1,000 calls and 600,000 rows, so the monthly window does not need the key's higher limit. It still sends the key.

The raw files and CSV were deleted after the measurements. They are the window only, not a deposit.

## Cross-source agreement on a window

The audit paired 271 USGS gages with DWR's copies. On the 2026-12-09 full-record run the median pair agreed on 99.3% of shared days. On this window the **median is 83%**: 64 of 271 pairs agree on 95% or more of days, and 116 agree on less than 80%. The lowest pair is 06720990 at 6% (it was also the lowest on 2026-12-09, at 79.3%). The tolerance is 5% or 0.5 cfs, whichever is larger. The typical difference is small: the median absolute difference is about 1 cfs on most of the low pairs.

The disagreement follows DWR's approval flag (the first token of `qa_flag`):

| DWR flag | shared days | agree |
|---|--:|--:|
| `A` | 10,586 | 100% |
| `A e` | 2,955 | 100% |
| `P` | 3,036 | 97.7% |
| `P e` | 1,423 | 88.3% |
| `U` | 83,392 | 76.3% |
| `O` | 406 | 6.4% |

And by month: October 2025 agrees on 99.5% of shared days; from November 2025 on, 74% to 85%. In short, DWR's approved values match USGS exactly. Most disagreement is in values DWR has not approved, mainly the current water year. That is the provisional-versus-approved lag that `data/lookups/concepts.yaml` already describes. It is not an id-mapping or unit error. The pipeline does not fail a run on cross-source agreement, so this does not change the exit code. Readers of a window-only summary should not compare its agreement figure with the full-record one.

Other checks:

- 257 negative daily means, all at USGS 09014050 (Grand Lake outlet). That channel connects Grand Lake and Shadow Mountain Reservoir, and its flow can reverse, so the negative values are real. They are kept.
- The latest DWR value is one day behind the latest USGS value (2026-12-08 against 2026-12-09).

## What remains on #128

- **A maintainer confirms the `CDSS_API_KEY` repository secret** (admin access needed). This run used the session's key, not the CI secret.
- **The one-time DWR history backfill**: five division batches, about five keyed days, on one machine that keeps `data/original/` (README, "One-time DWR history backfill"). Then deposit the history, publish it, and set `STREAMFLOW_BASE_URL` and `STREAMFLOW_BASE_PROVENANCE_URL`. Until those are set, the monthly CSV holds the window only.
- **Then check one monthly run with `--base`**: the merge, the run time and memory against the full history.
- **The deposit format** (#36): the full history is about 2.0 GB as CSV. The 2026-12-09 audit recommends Parquet as the main file, with the CSV gzipped or split by basin.
