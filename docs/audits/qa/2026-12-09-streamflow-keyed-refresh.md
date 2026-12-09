---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Streamflow: the keyed monthly refresh at ~1,100 series (#128)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "pipelines/streamflow at origin/main 31a4b0a (after #126 / #76)"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "One live run of the active tier (`--mode live --fresh`, STREAMFLOW_RATE_LIMIT=2 as in CI) with CDSS and USGS API keys, 2026-12-09 18:27-18:58 UTC, on a 4-vCPU, 15 GB machine; an offline re-run of stages 2-5 on the same raw files after the fixes."
related:
  - pipelines/streamflow/AGENTS.md
  - .github/workflows/monthly-data-refresh.yml
  - docs/reference/decision-log.md
tags: [audit, streamflow, refresh, rate-limits, dataverse]
---

# Streamflow: the keyed monthly refresh at ~1,100 series (2026-12-09)

Issue [#128](https://github.com/CUPIDS-Lab/co-water-data/issues/128) asked whether the monthly refresh of the active tier (336 USGS + 786 DWR series since #76) works with the CDSS key: run time, memory, rows, errors, output size, and whether it fits the workflow's 300-minute timeout and Harvard Dataverse's per-file limit.

**Verdict: it does not complete today.** Time and memory fit. The USGS half finished with no errors. The DWR half stopped after 207 of 786 series: DWR answered `403 "Error: Exceeded Daily Data Limit"` with the key in use. A monthly refresh that re-pulls every DWR series' full record needs about 10.7 million DWR rows, roughly four times what this key delivered before the 403. The run also exited 0 with 73% of the DWR series missing; that defect is fixed in the same PR.

## The run

| | |
|---|---|
| Command | `CDSS_API_KEY=… USGS_API_KEY=… STREAMFLOW_RATE_LIMIT=2 uv run python -m streamflow.pipeline --mode live --fresh` |
| Wall time | **30.2 min** (USGS fetch 18.3 min · DWR fetch 8.6 min, then about 1 min of throttled retries · clean + audits 2.5 min) |
| Peak memory (RSS) | **6.5 GB** (5.2 GB after the fix below) |
| Series fetched | 543 of 1,122: USGS 336 / 336, DWR 207 / 786 |
| Errors | 3 DWR series failed with HTTP 403; then the circuit breaker skipped the remaining **576** DWR series (`skipped_after_throttle`) |
| Raw JSON | 2.7 GB (USGS 2.1 GB, DWR 636 MB) |
| Rows | **7,623,033** (USGS 5,175,394; DWR 2,447,639); 543 gages |
| `streamflow.csv` | **962,911,766 bytes** (126 bytes a row); sha256 `6d015780ecf624185fb37e8b595649577669b6a4b4901acb85286875027f00eb` |
| Same data as Parquet (zstd) | 30,844,778 bytes (31 times smaller) |
| Cross-source agreement | 60 USGS/DWR pairs; median 99.3% of shared days agree; 58 of 60 at 95% or more; lowest 06720990 (79.3%) and 09127000 (94.9%) |
| Exit code | **0** before the fix; **4** (partial) after it |

The raw files, CSV and caches were deleted after the measurements.

## The DWR daily limit

DWR limits both calls and rows per day, for anonymous and registered users alike; the anonymous limit is 1,000 calls and 600,000 rows, and DWR's help page does not publish the registered limit (it offers "request a limit increase" from the portal). The run passed 2,447,639 DWR rows in 207 calls, four times the anonymous row limit, so the key was in effect. The 403 came after about 2.53 million DWR rows from this session in all (the streamflow rows plus 81,560 rows of a groundwater refresh run earlier in the session). Other sessions used the same key on 2026-12-09, so the key's own limit may be somewhat higher; it was spent for the day either way (the `UserLimits` endpoint itself answered 403).

What a full DWR pull needs: the 786 active DWR series span 12.15 million station-days by their seed periods of record; the 207 fetched series came to 88% of their span, so the whole tier is about **10.7 million rows**. Of that, 272 series (48% of the station-days) are DWR's copies of USGS gages that are themselves in the active tier.

The issue's two fallbacks do not help:

- **Lowering `STREAMFLOW_RATE_LIMIT`** spaces calls out; the limit is a daily total, so it changes nothing.
- **Splitting the DWR pull over two days with `--no-fresh`** needs the first day's `data/original/` on the second day. CI runners keep nothing between runs, and the Actions cache is evicted after 7 days without use, so a monthly job cannot resume.

## Time and the 300-minute timeout

Projected full run: USGS 18 min + DWR 786 × 2.5 s ≈ 33 min + clean and audits about 6 min, so **about an hour**, well within 300 minutes. The free-disk step is enough: raw JSON for the full tier is about 5 GB.

## Memory

The run peaked at 6.5 GB for 7.6 million rows. `pipeline.run` kept the cleaned frame alive while the four audits re-read the CSV; releasing it first brings the same run to 5.2 GB (offline re-run, same raw files). Scaled to the full tier (about 15.9 million rows) that is roughly 11 GB, inside the 16 GB of a GitHub-hosted runner for a public repository. The earlier note's "6 GB for a synthetic 17M-row clean" measured `clean` alone; the audits, not `clean`, set the peak.

## Dataverse

Harvard Dataverse accepts files up to 2,684,354,560 bytes (2.5 GiB) through its regular upload (as quoted from Harvard Dataverse in a [Dataverse community thread](https://groups.google.com/g/dataverse-community/c/IepajIkGIVI); check the upload page before depositing). The full tier's CSV is projected at about 2.0 GB (15.9 million rows × 126 bytes) and grows by about 52 MB a year (1,122 series × 365 days). It fits for now, by about 25%. Parquet would be about 65 MB. Recommendation for #36: deposit `streamflow.parquet` as the main file, with the CSV gzipped (or split by basin) as the plain-text copy.

## Fixed in the same PR

1. **A partial retrieval exits 4** (`EX_PARTIAL`) instead of 0, and `summary-latest.md` gains an "Incomplete retrieval" table (failed and skipped series per source), which the workflow prints in the run summary. Tests: `tests/test_pipeline_exit.py`.
2. **The cleaned frame is released before the audits** (peak 6.5 → 5.2 GB on this pull).

## What remains (#128 stays open)

- A maintainer with admin access confirms the `CDSS_API_KEY` repository secret and asks DWR, through the portal's "request a limit increase", for a daily row limit above about 11 million rows for the key CI uses; or
- the DWR half changes shape: pull a recent window each month and merge it onto the last full-history deposit (the merge #155 adds for groundwater), or leave out DWR's copies of active USGS gages from the monthly pull (about half the rows; the cross-source check would then need its own small sample). Either is a scope decision for the maintainer.
- Re-run this check once one of those is in place, on a day nothing else uses the key.
