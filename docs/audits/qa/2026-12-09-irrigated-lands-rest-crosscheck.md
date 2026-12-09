---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "Irrigated lands, Divisions 4-7: the DWR REST pull and its cross-check against the geodatabase"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "origin/main @ e3aadd4 + the #161 branch (live DWR REST pull of 2026-12-09)"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "Issue #161: Divisions 4-7 and District 47 for the irrigated-lands pipeline, and the per-WDID structures/parcelusets endpoint."
related:
  - pipelines/irrigated-lands/src/irrigated_lands/parcel_uses.py
  - pipelines/irrigated-lands/AGENTS.md
  - pipelines/irrigated-lands/docs/data-dictionary.md
tags: [audit, quality, irrigated-lands, dwr-rest, cross-check]
---

# Irrigated lands, Divisions 4-7: REST pull and cross-check (2026-12-09)

## Where the files are not

- The DNR file server pattern that serves Divisions 1-3 (`https://dnrftp.state.co.us/CDSS/GIS/Div<N>_Irrigated_Lands_gdb.zip`) returns 404 for `Div4`-`Div7` and `Dist47`.
- `cdss.colorado.gov`, which links per-year shapefile zips for every division, answers 403 to scripted requests. Archived copies of those pages were not fetched as a workaround. The direct URLs still need a person with a browser.

## What the REST endpoint gives

`https://dwr.state.co.us/Rest/GET/api/v2/structures/parcelusets/` requires `wdid` but accepts a water-district wildcard (`wdid=47*`), so one call returns a whole district. The pipeline requests nine columns (`wdid`, `calYear`, `landUse`, `irrigType`, `acresProrated`, `acresTotal`, `assocSwWdid`, `assocGwWdid`, `modified`), with no `structureName` and no `parcelId`.

Live pull, 2026-12-09, keyed: 41 districts, 244,241 rows, no 404s.

| Division | Districts with rows | Rows | Acres prorated, 2020 | Acres prorated, 2025 |
| --: | --: | --: | --: | --: |
| 4 Gunnison | 11 | 78,915 | 275,246 | 199,137 |
| 5 Colorado | 11 | 72,617 | 216,801 | 161,410 |
| 6 Yampa/White (District 47 included) | 8 | 49,583 | 185,986 | 185,253 |
| 7 San Juan/Dolores | 11 | 43,126 | 167,104 | 116,562 |

District 47 (North Platte, Division 6) has 29,788 rows across 22 years: 1952, 1956, 1976, 1987, 2001, 2005 and every year from 2010 to 2025.

The 42nd call, the cross-check district (District 3), got HTTP 403 `Exceeded Daily Data Limit`. The key is shared with other pipelines and agents, and it had been used heavily that day. District 3 had been pulled with the same query earlier the same day (69,339 rows), and that page was used for the cross-check below.

## Data-quality findings

- **No nulls** in any requested column. `acresProrated` never exceeds `acresTotal`. Three District 44 rows (2015) have 0 acres.
- **`calYear` 0** on 2,915 rows (about 115,000 prorated acres), in Districts 36, 37, 39, 43, 44, 45, 51, 54, 55, 56, 57, 58 and 72, all modified 2026-06-30. They look like an undated parcel set. They are kept as published and reported in the audit.
- **Division 6 years.** Only District 47 is mapped in 1952-2001 and in the years between the five-year maps, so those years are not division totals.
- **2023 and 2025** sum lower than 2020 in every division (Division 4: 275,246 to 199,137 acres). Not explained. It may be land leaving irrigation or incomplete mapping.
- **Well-only parcels are absent.** Rows exist per surface-water structure. `assocGwWdid` is nonzero on 224 rows (parcels also served by wells), but a parcel served only by wells has no row.

## Cross-check against the Division 1 geodatabase (District 3)

For each geodatabase parcel in District 3, its `ACRES` were split evenly over its `SW_WDID1`…`SW_WDID9` and summed per ditch and year. The result was compared with the REST rows' summed `acresProrated` for the same ditch and year.

| Measure | Result |
| --- | --: |
| Ditch-years compared | 501 |
| Agree within 0.1% | 501 |
| Equal parcel count (geodatabase parcels = REST rows) | 501 |
| Only in the geodatabase / only in REST | 0 / 0 |
| Summed acres, geodatabase / REST | 1,698,407.0 / 1,698,404.4 |
| Largest relative difference | 0.002% (rounding to four decimals) |

So `acresProrated` is the parcel's acres divided by its number of ditches (`assocSwWdid`), and the endpoint holds the same parcels as the geodatabase. `assocGwWdid` was 0 on every District 3 row. Each live run repeats this check (`rest_crosscheck` in `data/audit/audit.json`).

## What remains

- Direct URLs for the Divisions 4-7 shapefile zips, so they can be archived and checksummed like Divisions 1-3 (needs a browser).
- Parcel IDs on both sources (#178).
- Why 2023 and 2025 sum lower than 2020.
