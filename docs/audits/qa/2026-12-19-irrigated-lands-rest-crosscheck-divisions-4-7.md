---
# Versioning
version: "1.0"
status: final
created: 2026-12-19
updated: 2026-12-19
# Provenance
title: "Irrigated lands: the live DWR REST cross-check of Divisions 4-7 against their geodatabases"
doc_type: audit
project: "Colorado Water Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "origin/main @ 6744347 + the claude/irrigated-lands-live-crosscheck branch (a keyed live run on 2026-12-19: ten DNR zips and 42 DWR REST district pulls)"
author: "Claude Code session"
generated_by: "Claude Code session"
basis: "Issue #247 (follow-up to #161): run the Divisions 4-7 REST-vs-geodatabase cross-check live."
related:
  - pipelines/irrigated-lands/src/irrigated_lands/parcel_uses.py
  - pipelines/irrigated-lands/src/irrigated_lands/audit.py
  - pipelines/irrigated-lands/AGENTS.md
  - docs/audits/qa/2026-12-16-irrigated-lands-divisions-4-7-files.md
  - docs/audits/qa/2026-12-09-irrigated-lands-rest-crosscheck.md
tags: [audit, quality, irrigated-lands, geodatabase, dwr-rest, cross-check]
---

# Irrigated lands: the live Divisions 4-7 cross-check (2026-12-19)

**Bottom line.** DWR's REST parcel-use rows and the State's geodatabases agree on 216,568 of 216,583 rows (99.993%) matched by ditch, year and parcel. The 15 rows that differ are DWR's per-ditch share on parcels served by six or seven ditches, off by 0.1-0.3%. Division totals agree within 3 acres. The rows that do not match one-to-one are explained below. The run also found one REST row with no acres. Until this change it stopped the whole `parcel_uses` table from building.

## The run

```bash
cd pipelines/irrigated-lands
CDSS_API_KEY=<key> uv run python -m irrigated_lands.pipeline --mode live --fresh --no-snapshot
```

The first run (2026-12-19, about 06:10 UTC) fetched the ten zips and all 41 publish districts plus the District 3 cross-check district with no fetch errors. Its `clean` stage then failed `parcel_uses` and `parcel_use_acres` (exit 1): `ValueError: parcel_uses: null value in ['division', 'water_district', 'wdid', 'cal_year', 'acres_prorated']`. After the fix below, the stages from `audit-raw` on were re-run from the same saved files, with no new requests. All five tables built.

## One REST row has no acres

Of 244,107 REST rows, one has `acresProrated` and `acresTotal` both null: District 61, ditch `6100574`, `calYear` 2025, parcel `46112984` (corn, sprinkler), `modified` 2026-12-15T10:30. DWR changed it four days before the run. `acres_prorated` is never null in `parcel_uses` (the data dictionary says so). So `build_parcel_uses` now leaves such rows out, and the audit names them (`rest_rows_without_acres` in `audit.json`, and a line in the summary). A null in any other required column still fails the build. Test: `test_rows_without_acres_are_left_out_and_named`.

## Per division

"Compared" counts rows matched on (ditch WDID, year, parcel ID), in the years both sources map. A row agrees when total acres and the per-ditch share both match within 0.1%.

| | Division 4 | Division 5 | Division 6 (with District 47) | Division 7 |
|---|--:|--:|--:|--:|
| districts | 11 | 11 | 8 | 11 |
| years compared | 2000, 2005, 2010, 2015, 2020, 2023 | same | 23 years, 1952-2025 (District 47's file maps them) | 2000, 2005, 2010, 2015, 2020, 2023 |
| rows compared | 69,632 | 63,875 | 44,587 | 38,489 |
| rows that agree | 69,632 | 63,866 | 44,587 | 38,483 |
| only in the geodatabase | 0 | 0 | 12 | 7 |
| only in REST | 0 | 0 | 2,311 | 0 |
| REST years the files lack | 2025 | 2025 | (see below) | 2003, 2025 |
| REST `calYear` 0 rows | 0 | 230 | 2,685 | 0 |
| ... matched to a `CAL_YEAR` 0 parcel | - | 230 (2023 layer) | 0 (the file has none; see below) | - |
| per-ditch acres, geodatabase / REST | 1,650,068.3 / 1,650,065.7 | 1,286,094.8 / 1,286,092.2 | 2,963,604.5 / 2,963,603.0 | 1,055,101.6 / 1,055,100.1 |

The District 3 check against Division 1's file (`rest_crosscheck`) agreed on all 69,339 rows.

## What differs, and why

**The 15 rows that disagree (Divisions 5 and 7).** Every one is a parcel served by six or seven ditches. The geodatabase and REST list the same ditches and the same total acres, but DWR's per-ditch share is 0.1-0.3% smaller than total acres divided by the number of ditches. Example: Division 7 parcel `77806277` (2000), 1,182.81 acres over seven ditches, is 168.97 acres each by division and 168.67 in REST. The same pattern repeats for that ditch group in every year. Districts 36, 50 (Division 5) and 78 (Division 7) have them. DWR's prorating rule is not documented; it may round or weight differently. The difference is at most 0.31 acres a row.

**Division 6: 2,311 rows only in REST.** All are `calYear` 2025 rows from Districts 43, 44 and 54-58. The Division 6 file maps up to 2023. 2025 counts as a compared year only because District 47's own file maps it. So these rows are the Division 6 version of "REST has 2025, the file does not", as in Divisions 4, 5 and 7.

**Division 6: 12 rows only in the geodatabase.** All are District 43 ditches `4302619`, `4302620` and `4302621` (parcels such as `64300676` in 2005, 2010, 2020 and 2023). REST serves no rows for those three WDIDs in any year.

**Division 7: 7 rows only in the geodatabase.** Four parcels in 2000 (ditches `3100826`, `3100523`, `3100554`, `2900853`) and one 2023 parcel, `73008148`, on three ditches. REST has those ditches in other years but not these parcel-years.

**Division 6's `calYear` 0 rows (the #247 question).** There are 2,685 of them (Districts 43: 911, 44: 661, 54: 152, 55: 33, 56: 54, 57: 197, 58: 677), 134,497 acres in all. Every one has `modified` in January 2025. The Division 6 file has no parcel with `CAL_YEAR` 0, so the matcher (which, as in Division 5, looks for `CAL_YEAR` 0 parcels) finds none. Matching on ditch, parcel ID and total acres instead:

- 1,964 of the 2,685 match a parcel in the file, and 1,953 of those are in the **2023** layer (37 in 2000, 9 in 2015, 1 each in 2005 and 2020).
- 2,600 of the 2,685 parcel IDs appear somewhere in the file.
- 2,352 of the 2,685 parcel IDs **also appear in REST's own 2023 rows**.

So, as in Division 5, DWR's undated Division 6 set is mostly the 2023 parcel set, loaded without a year in January 2025, and most of it is also served again under 2023. **Adding `cal_year` 0 acres to a year's acres double-counts.** The data dictionary already says `cal_year` 0 is not a year. This note adds that, in Division 6, it largely repeats 2023. The matcher is unchanged; the numbers above are from a one-off script on the run's saved files.

## Not changed

- No snapshot was written (`--no-snapshot`). The irrigated-acres snapshots stay as of 2026-12-16.
- The matcher's rules are unchanged. Only rows with no acres are now set aside before the table is built.
