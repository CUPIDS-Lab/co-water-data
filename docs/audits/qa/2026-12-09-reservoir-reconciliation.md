---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Reservoir-storage reconciliation and publication blockers (#38-#41)"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "pipelines/reservoir-storage after #129 (#39), #138 (#40), #144 (#41) and the #38 PR"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "Live pull of all 20 RISE and 90 of 118 DWR reservoirs on 2026-12-09; reference values from Reclamation's Upper Colorado Basin reservoir data pages. Re-checks the 2026-06-22 audit's reservoir findings."
related:
  - docs/audits/qa/2026-06-22-qa-audit.md
  - pipelines/reservoir-storage/docs/survey-notes.md
  - pipelines/reservoir-storage/docs/data-dictionary.md
  - docs/responsible-data/data-bulletproofing-checklist.md
tags: [audit, reconciliation, bulletproofing, reservoir]
---

# Reservoir-storage reconciliation (2026-12-09)

The record of the first passing reconciliation of `pipelines/reservoir-storage`, and of how the other blockers from the [2026-06-22 audit](2026-06-22-qa-audit.md) were resolved. Re-run and date a new file after material data changes.

## The data checked

A live pull on 2026-12-09: all 20 RISE reservoirs (60 series, 1,062,380 rows) and 90 of the 118 DWR reservoirs (167 series). The other 28 DWR reservoirs were not retrieved: CDSS answered HTTP 403 once the anonymous daily limit was reached. The pipeline now reports these in `data/audit/coverage_gaps.json` and exits 4 (#41); a complete DWR pull needs `CDSS_API_KEY`.

## Reconciliation (the gate) — passing

14 dated anchors, 4 RISE and 4 DWR reservoirs, each a storage value read from Reclamation's Upper Colorado Basin reservoir data pages (`usbr.gov/uc/water/hydrodata/reservoir_data/<site>/csv/17.csv`) and committed in `data/lookups/reconcile_anchors.csv` by `scripts/build_reconcile_anchors.py`. **All 14 are within 1%** (`data/audit/reconcile.json`): the RISE values match to within 5 acre-ft (RISE serves whole acre-feet; the largest gap is 4.5 acre-ft on Powell's 6.56 million), and the DWR values differ by 0.009% to 0.446%, the gap between DWR's daily mean and Reclamation's end-of-day value. The full table is in [`survey-notes.md`](../../../pipelines/reservoir-storage/docs/survey-notes.md#reconciliation--confirming-our-numbers-against-the-agencies).

What this proves: for RISE, that retrieval and parsing (item ids, units, day alignment, pagination) reproduce what Reclamation publishes; the reference comes from the same Reclamation database, so it does not test the gauge. For DWR, that a second agency's record of the same reservoir agrees on these days.

## Recompute a second way — full series

Each anchor reservoir's whole record compared with the reference, day by day:

| source | reservoir | shared days | span | within 1% | since 2016 |
|---|---|--:|---|--:|--:|
| reclamation_rise | powell | 23,175 | 1963–2026 | 100.00% | 100.0% |
| reclamation_rise | blue-mesa | 21,227 | 1966–2026 | 100.00% | 100.0% |
| reclamation_rise | taylor-park | 24,906 | 1958–2026 | 100.00% | 100.0% |
| reclamation_rise | crystal | 18,168 | 1977–2026 | 100.00% | 100.0% |
| dwr_cdss | DILRESCO | 6,788 | 1987–2026 | 88.16% | 99.59% |
| dwr_cdss | GRERESCO | 14,343 | 1986–2026 | 91.64% | 96.80% |
| dwr_cdss | GRARESCO | 14,596 | 1986–2026 | 98.23% | 99.70% |
| dwr_cdss | RUERESCO | 14,392 | 1986–2026 | 96.49% | 99.82% |

**Discrepancies not resolved here.** DWR and Reclamation disagree by more than 1% on 2-12% of days, mostly 1985-2004 (early telemetry). Some of that is mean-versus-end-of-day on days of fast change; the rest cannot be attributed from the published data alone. They are two agencies' records, both published as reported, and documented in the data dictionary's known issues. Dillon's DWR storage reads 3.6-20.3 million acre-ft on 1996-07-18/19 and 1999-10-13/14, the days of its impossible elevations; the elevations are screened (#40) but the storage computed from them is not yet: [#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134).

## The 2026-06-22 findings, re-checked

| Finding | Status | Where |
| --- | --- | --- |
| Reconciliation stubbed and failing | ✅ passing, 14/14 anchors | #38, this file |
| Impossible values (70,235 ft, negative elevations, negative releases) | ✅ screened out, listed in `data/audit/screened_out.csv` | #40 (PR #138) |
| RISE zeros read as missing | ✅ fixed; 4,544 rows NA → 0 | #39 (PR #129) |
| `qa_flag` "None None" | ✅ fixed (`A:O B:Eqp` tags) | #41 (PR #144) |
| 53 of 138 reservoirs, unexplained | ✅ explained (CDSS 403 throttling) and gated (exit 4) | #41 |
| Same reservoir under two names | ✅ 13-row crosswalk, kept as distinct series | #41 |
| False precision | ✅ assessed and documented | #41 |
| Hand-check a random sample | ✅ covered by the full-series comparison above (8 reservoirs, every shared day) | this file |
| Independent replication by a second person | ◻ not done; needs a second reviewer | #36 |
| Storage implausible for one reservoir | ◻ open | #134 |
| DWR gage heights reported as `ELEV` | ◻ excluded; publishing decision open | #133 |
