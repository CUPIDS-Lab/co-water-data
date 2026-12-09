# Data Card — Colorado Water Data Hub

A people-centered transparency summary of this project's datasets, in the spirit of the [Data Cards Playbook](https://sites.research.google/datacardsplaybook/). It documents the facts a reader needs to decide whether and how to (re)use the data. This complements — it does not replace — the field-level schema in `DATA-DICTIONARY.md` (catalog) and each pipeline's `docs/data-dictionary.md` (liberated datasets).

## Overview

- **Datasets:** (1) **Colorado Environmental Data Source Catalog** — the shipped catalog, v1 · last updated 2026-06-23; (2) **Reservoir Storage**, (3) **Stream/River Flow**, (4) **Snowpack (SWE)**, (5) **Daily Climate Stations** — liberated, day-resolution, tidy-long datasets in `pipelines/`; (6) **DWR Reference Tables and Boundaries** — the DWR code lists, stream network and boundary attributes other DWR datasets join through, committed lookups in `pipelines/dwr-reference/`; (7) **Water Rights** — the DWR net-amount and decree-transaction tabulation as three relational tables in `pipelines/water-rights/`; (8) **Colorado Well Permits** — a dated, person-free snapshot of DWR well permits and Ground Water Commission final permits in `pipelines/well-permits/`; (9) **DWR Structures and Diversion Records** — the structures master list, water classes and annual/monthly/daily diversion records of the telemetry-network conveyances in `pipelines/structures/`; (10) **Colorado Dam Safety** — DWR dam inventories (jurisdictional, non-jurisdictional, livestock and erosion-control) and dated snapshots of the Active Design Review in `pipelines/dam-safety/`, without owner or staff names; (11) **DWR Telemetry** — daily values of every DWR telemetry parameter not published by another Hub dataset, with units, in `pipelines/telemetry/`; (12) **Administrative Water Calls** — the DWR call history plus a daily archive of the active list (`pipelines/admin-calls/`); (13) **Colorado Water Supply Indices** — the Surface Water Supply Index by basin, sub-basin and component, and dated snapshots of the active substitute water supply plans, in `pipelines/water-supply-indices/`; (14) **Colorado Irrigated Lands** — parcel attributes and acreage by crop and irrigation method from the CDSS irrigated-lands geodatabases, with dated checksum snapshots of the source files, in `pipelines/irrigated-lands/`; (15) **Colorado Groundwater Levels and Geophysical Logs** — DWR water-level wells and measurements, geophysical-log wells and aquifer picks, person-free, in `pipelines/groundwater/`.
- **Summary:** a curated, independently verifiable catalog of 16 authoritative Colorado water and weather data sources, plus tidy liberated datasets of Colorado water supply, weather and water governance.
- **Sensitivity:** public (open government/agency data, published without the personal columns DWR records carry). **Openness:** open. **License:** MIT.
- **Maintainer:** Brian Keegan · brian.keegan@colorado.edu · CUPIDS Lab.
- **Authorship:** created and owned by CUPIDS Lab (University of Colorado Public Interest Data Science Lab); funding via CU (no external grant recorded).

## Motivation & intended use

The catalog exists because Colorado's environmental data is fragmented across dozens of federal/state/local systems and is actively eroding and enclosing; the project documents and liberates it while it is still reachable. It is for people who use Colorado water and weather data — reporters, researchers, students, water managers — and the Colorado public. **What it can plausibly support:** description and comparison — which sources exist, their provenance and risk flags, and how much water was measured, stored, diverted or called for, where, and over time. **What it cannot:** forecasts of supply, or causal claims; administrative records describe how water was administered, not the physical state of a stream.

## Provenance & collection

The catalog was hand-compiled from authoritative federal, state, and local sources and audited in `docs/context/source-inventory.md`; each entry records its provenance tier and a `verification_status`. Liberated datasets come from public agency APIs (reservoir storage from CO DWR/CDSS + USBR Reclamation RISE), reachable and re-released so the pipeline regenerates them. Detailed field provenance lives in the dictionaries.

## Composition

The catalog: 16 sources across **two themes** (water, weather; current vintage `2026-12-09.4`, narrowed from 57 sources and six themes on 2026-12-09) and **three provenance tiers** (federal, state, local/regional), each flagged for `enclosure` and `erosion` risk — grain is one row per source. The reservoir dataset: one observation per site per day, 118 major reservoirs + 20 RISE sites, with full per-site history, per-extract provenance (`run_id`), and a concept catalog of caveats. The **streamflow**, **snowpack**, and **climate-station** datasets share the same tidy-long grain — one observation per `(source, site, day, variable)`, with per-extract provenance and per-concept caveats (66 gage-series; 199 snow stations; a 40-station climate cross-section). The **DWR reference** dataset is one row per code (or per stream per water district): 20 tables — 15 DWR REST reference tables, the 6,923-row stream network, and the attribute tables of four boundary shapefiles (7 divisions, 78 districts, 8 designated basins, 13 groundwater management districts) — with a sha256 manifest; the boundary zips themselves are archived in the Dataverse deposit, not in git. The **administrative-calls** dataset is event-grained: one row per call (36,094 calls since 1950, keyed on DWR's `call_number`), plus one row per call per day in the append-only daily snapshots of the active list; structure names containing the word WELL are blanked under the #93 personal-information rule. See the respective dictionaries for the field-level schema rather than duplicating it here.

The water-rights dataset (`pipelines/water-rights/`): one row per net-amount right (~173,000 statewide), one row per decree transaction (~311,000), and one row per structure (WDID); amounts in cfs or acre-feet as stated per row; one dated snapshot per monthly refresh. See its `docs/data-dictionary.md`.

The well-permits dataset (`pipelines/well-permits/`): one row per permit location record (about 650,000) plus one per Ground Water Commission final permit (about 7,050), as of its `snapshot_date`.

The structures dataset (`pipelines/structures/`): one row per structure (about 211,000 statewide), one per water class of the conveyances in scope, and one per diversion record (annual and monthly acre-feet; daily cfs) keyed by WDID, water-class number, period and recording interval. See its `docs/data-dictionary.md`.

The dam-safety dataset (`pipelines/dam-safety/`): one row per dam (4,630 jurisdictional and non-jurisdictional dams), one per livestock water tank or erosion-control dam filing (19,016), and one per Active Design Review project per dated snapshot (120 on 2026-12-09).

The telemetry dataset (`pipelines/telemetry/`): one row per station (about 1,440), per station x parameter series (3,363, each with a `scope`), and per in-scope series and day (2,555 series), each value with its unit and DWR's flags; optional archive tables of field discharge measurements, rating tables and shift curves. See its `docs/data-dictionary.md`.

The water-supply-indices dataset (`pipelines/water-supply-indices/`): one row per SWSI basin-month (1,239), sub-basin-month (7,257) and component-sub-basin-month (22,659), October 2010 to June 2025 as published on 2026-12-09, and one row per active substitute water supply plan per dated snapshot (308 on 2026-12-09).

The irrigated-lands dataset (`pipelines/irrigated-lands/`): one row per irrigated parcel per mapped year (822,295 rows on 2026-12-09: South Platte 1956–2020, Arkansas 1954–2024, Rio Grande 1936–2021, Republican 2010–2024), with crop, irrigation method, acres, water district and DWR's parcel ID numbers (`parcel_id`, `master_id`) but no geometry; 4,908 rows of acres by basin, year, district, crop and irrigation method; and one row per upstream zip with its SHA-256. Some Arkansas years map only about five of 13 districts; the audit flags them.

The groundwater dataset (`pipelines/groundwater/`): one row per water-level well (23,000) and per geophysical-log well (about 6,100), one per well and measurement date, and one per logged well and aquifer pick. The monthly version holds measurements modified in the last two years; a history version holds each well's full record. See its `docs/data-dictionary.md`.

## Recommended & out-of-scope uses

**Recommended:** discovering and citing Colorado environmental data sources; reproducible analysis of Colorado water supply, weather and water administration. **Out of scope:** treating the catalog as exhaustive (it is curated, not complete); relying on a `needs_followup` source without confirming it; re-identifying well owners or other people named in the source agencies' records.

## Sensitive attributes & fairness

The catalog and liberated datasets contain **no personal data** by design: the water-rights dataset carries structure names from public DWR records, but well names are dropped and well coordinates generalized to 0.01° at collection; the well-permit records DWR publishes name owners and addresses, and the well-permits dataset never requests those columns, rounds coordinates to 0.01° and reports how many 0.01° cells hold a single well; the structures dataset keeps names only for ditches, canals, tunnels and reservoirs, blanking well names, aliases and UTM coordinates and rounding well coordinates before any raw page is written; the groundwater dataset never requests well names, contacts or precise-location columns and rounds coordinates to 0.01° except for wells on DWR's published monitoring networks, per `GOVERNANCE.md` § Personal information in public agency records (#93). Residual risk: in sparsely settled areas a 0.01° cell can still hold a single well, so each well-bearing pipeline's audit counts those cells. Pair every identifier/retention affordance with the access tiers and remedy process in `GOVERNANCE.md`, and complete the `responsible-data-checklist.md` before ingesting or sharing a dataset that carries personal columns — affordances without duties are theater.

## Known limitations & caveats

The catalog is curated, not exhaustive, and is a point-in-time snapshot of a moving target (sources erode). Specific issues, mirrored in `DATA-DICTIONARY.md` and `data-quality-checklist.md`: NREL was renamed the National Laboratory of the Rockies on 2025-12-01, so both `nrel.gov` and `nlr.gov` are valid hosts for the same lab (#75; an earlier vintage wrongly called the rename spurious); some sources remain `needs_followup`; reservoir data carries vertical-datum and capacity-baseline caveats and real historical gaps.

## Maintenance & governance

Maintained by CUPIDS Lab (Brian Keegan); liberated datasets refresh **monthly** via CI (draft-only Dataverse deposit, human-published). Report a problem via brian.keegan@colorado.edu (`GOVERNANCE.md` §Remedy). Access conditions, the retention schedule, and what survives the pilot are in `GOVERNANCE.md` and `CHARTER.md`; decisions are logged in `decision-log.md`.

## Citation

Brian Keegan et al., *Colorado Water Data Hub*, CUPIDS Lab, 2026.
