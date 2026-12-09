# Data dictionary — `streamflow.csv`

Hand-maintained, one entry per column. The machine-enforced side of this contract is the pandera `CanonicalLong` model in `src/streamflow/schema.py`; the mechanical sanity check is the auto-generated `docs/variables.csv` (from `audit.variables_report`). If the dictionary and `variables.csv` disagree, the parser is usually wrong.

**Grain:** one row per `(source, site_id, datetime, variable)` (tidy long). **Provenance:** join `(source, vintage)` → `data/processed/provenance.csv`.

**Monthly merge (#128):** `streamflow.csv` is the deposited full history with each month's recent window (from October 1 of the previous water year) merged on. Where both hold a row for the same `(source, site_id, datetime, variable)`, the window's row wins: values within the window were retrieved that month, older values when the history was pulled. `provenance.csv` lists both retrievals (`retrieved_at`). A value an agency deleted upstream stays until the next full-history pull.

**Files (#76 refresh tiers):** `streamflow.csv` + `provenance.csv` hold the **active** in-scope gages (the monthly refresh); `streamflow-discontinued.csv` + `provenance-discontinued.csv` are the one-off extract of discontinued gages; `streamflow-all.csv` + `provenance-all.csv` come from `--tier all`. All share this schema; which gages are in which tier is `status` in `data/lookups/sites.csv`.

## `source`
- **Type:** `string`
- **Description:** Which API the observation came from.
- **Vocabulary:** `usgs_nwis` · `dwr_cdss`.
- **Crosswalk:** joins to `provenance.csv` and to `data/lookups/sites.csv`.

## `vintage`
- **Type:** `string`
- **Description:** Extract identifier, which also selects the parser. `usgs_nwis`: `"ogcapi"` (USGS Water Data OGC API, from 2026-12; #74) or `"current"` (legacy WaterServices dv JSON, decommissioned 2027-02-22). `dwr_cdss`: `"current"`. The actual retrieval timestamp is in `provenance.csv:retrieved_at`, and the parser used in `provenance.csv:parser_module`.

## `site_id`
- **Type:** `string`
- **Description:** Source-native gage identifier — the **USGS site number** (e.g. `09095500`) for `usgs_nwis`, the **CDSS abbrev** (e.g. `COLCAMCO`) for `dwr_cdss`.
- **⚠️ Known caveat (read this):** the two sources use **different id namespaces** for the **same physical gage**. DWR re-serves many USGS gages; to join them, use `usgs_site_no` in `data/lookups/sites.csv` (USGS `site_id` == its `usgs_site_no`; the DWR row carries the same `usgs_site_no` as a cross-link). Do **not** treat the USGS row and its DWR mirror as two independent observations.

## `site_name`
- **Type:** `string` (nullable)
- **Description:** Human-readable gage name as reported by the source (e.g. "COLORADO RIVER NEAR CAMEO, CO.").

## `datetime`
- **Type:** `datetime` (UTC, day-resolution)
- **Description:** Observation **date** (daily mean). Floored to midnight so the two sources' timestamps align on the date.
- **Known caveat:** absence of a date means **the gage was not operating / not reporting** that day (or ice/no-record) — it is **not** zero flow. Periods of record differ per gage (see `data/audit/coverage-*.md`).

## `variable`
- **Type:** `string`
- **Description:** What is measured.
- **Vocabulary / units:** `discharge_cfs` (cfs) — the only variable populated in this build. `gage_height_ft` (ft) is declared in the schema for extensibility (adding it is a parser change, not a contract change) but is not yet pulled.

## `value`
- **Type:** `Float64` (nullable)
- **Description:** The measurement (daily mean discharge), in the unit given by `unit`. **NA is preserved** for missing/suppressed/ice-affected days — never silently zero-filled. CDSS's impossible `-999` ice sentinel is mapped to NA.

## `unit`
- **Type:** `string`
- **Description:** Unit of `value`. Derived from `variable`; `cfs` (or `ft` for the declared-but-unpopulated `gage_height_ft`).

## `qa_flag`
- **Type:** `string` (nullable)
- **Description:** Source quality/approval code, preserved not dropped.
  - **USGS:** approval status `A` approved / `P` provisional, then any qualifiers, space-joined (e.g. `A e`, `P e Ice`). Qualifiers the legacy service reported keep their NWIS codes: `e` estimated, `Ice` ice-affected, `Ssn` seasonal, `R` revised, `ZFL` zero flow. The OGC API (vintage `ogcapi`) reports more qualifiers than the legacy service did; those are kept verbatim: `OTHERAGENCY` (computed by another agency), `EQUIP` (equipment malfunction), `BACKWATER`, `DRY`, `FORCEINTERPOLATION`, `RATINGDEV`, `DAYUNKNOWN`. So a flag can be longer for the same day across vintages (e.g. `A` → `A OTHERAGENCY`) while the value is identical.
  - **DWR:** `flagA`..`flagD` space-joined (e.g. `U Ice` for ice-affected).
- **Why it matters:** recent values are provisional and may be revised; a USGS↔DWR disagreement on recent dates is usually a provisional/approved lag.

## `concept`
- **Type:** `string` (nullable)
- **Description:** Cross-source concept key (`streamflow.discharge_cfs`) from `data/lookups/concepts.yaml`. **Concepts carry caveats** — the overlap (DWR re-serves USGS), regulated-not-naturalized flow, and provisional-vs-approved. Read the catalog before comparing or combining series across sources.


---

## Station metadata — `data/lookups/sites.csv`

Sidecar metadata about each station (one row per `(source, site_id)`), joined to the observations above by `site_id`. **Generated, not hand-edited:** `scripts/build_sites_seed.py` enumerates every Colorado station with a daily-discharge record (USGS Water Data OGC API `time-series-metadata` + `monitoring-locations`; CDSS `surfacewaterstations` + `telemetrystation`) and applies the scope rule in `src/streamflow/scope.py` (#76). Only stations with `scope = in` are pulled by default; the others are listed so every exclusion carries its reason.

| Column | Type | Description |
| --- | --- | --- |
| `source` | string | `usgs_nwis` · `dwr_cdss`. |
| `site_id` | string | Source-native station id (USGS site number, 8 or 15 digits / CDSS abbrev) — matches the output `site_id`. |
| `site_name` | string | Official station name. **Blank for DWR stations on a well, well group or augmentation plan** (personal information, #93 and `GOVERNANCE.md`: those names can be a private person's); `notes` says so. |
| `basin` | string | Major-river basin, from the USGS hydrologic unit code (`1018` North Platte, `1019` South Platte, `1025` Republican, `11` Arkansas, `13` Rio Grande, `1401` and `14030001` Colorado, `1402` Gunnison, rest of `1403` Dolores-San Miguel, `1404`/`1405` Yampa-Green except `14050005`–`07` White, `1408` San Juan). A DWR row takes its USGS gage's basin; a DWR-only station takes the basin most USGS-linked stations in its water district have, else its water division's. |
| `usgs_site_no` | string | USGS cross-link — the DWR row of a re-served gage carries the same number (the join key). Blank when CDSS gives no USGS number (non-USGS ids such as Northern Water's `WS1853` are dropped). |
| `dwr_station_num` | int | **DWR rows only:** DWR's numeric station id (`stationNum` in CDSS `surfacewaterstations`, requested with `fields=`; #181). One per `abbrev`, a whole number, on every DWR row (2,403 on 2026-12-09). DWR keys its daily data on `abbrev`, which stays `site_id`. Blank on USGS rows. |
| `latitude` / `longitude` | float | Decimal degrees (USGS NAD83 ≈ WGS84). USGS from `monitoring-locations`; the DWR row from its own record — the two agree to ~5 decimals for a shared gage. Ten CDSS records have none. |
| `elevation_ft` | float | Gage-datum elevation, feet (USGS `altitude`, NAVD88/NGVD29). **DWR rows borrow the USGS value** — the surfacewaterstations record has no elevation, and it is the same physical gage. Blank for DWR-only stations. |
| `county` | string | County. |
| `division` / `water_district` | int | **DWR rows only:** the station's DWR water division (1–7) and water district, from the CDSS `surfacewaterstations` record (`division`, `waterDistrict`; requested with `fields=`, #122). Blank on USGS rows and where CDSS gives none (1 DWR row). An out-of-state station can carry a code that is not a Colorado district (`WILHERNM`, district 99). |
| `start_date` / `end_date` | date | Daily-discharge period of record (USGS daily-mean series metadata / DWR station POR). |
| `operator` | string | Who runs the station: `USGS` for USGS rows; the CDSS `dataSource` for DWR rows (`USGS` = DWR re-serves a USGS gage; `DWR`; `NCWCD` Northern Water; `BOR`/`NWBOR` Reclamation; `AURO` Aurora; `COSP` Colorado Springs; `UAWCD`, `LPWCD`, `SLWCD` conservancy districts; …). |
| `station_class` | string | `river` · `conveyance` (ditch, canal, feeder, pipeline, tunnel) · `storage` · `spring` · `lake` · `groundwater` · `facility` · `tunnel-mine` · `other` · `unclassified` (no structured type; stays in scope until reviewed). |
| `class_basis` | string | Where the class came from: `usgs:<site type>` (e.g. `usgs:ST`, `usgs:ST-CA`), `dwr-telemetry:<stationType>` (DWR's own type for active stations; `dwr-telemetry:<stationType>/<structureType>` when the structure is a well, seep, spring, mine, recharge area or augmentation plan, which overrides "Stream Gage"), `usgs-mirror:<site type>` (the cross-linked USGS gage's type), `review` (a row in `data/lookups/station_class_review.csv`) or `none`. Never the station name. |
| `scope` | string | `in` (pulled by default) · `deferred:conveyance` / `deferred:storage` (diversion and structure records, deferred to #97) · `out:non-stream` · `out:outside-colorado` (CDSS `state`, checked against the coordinates). |
| `status` | string | `active` when `end_date` is within 365 days of the build date (keeps seasonal gages), else `discontinued`. Picks the refresh tier: `active` is refreshed monthly; `discontinued` is pulled once into `streamflow-discontinued.csv`. |
| `notes` | string | Provenance note (e.g. "re-serves USGS 09106150"). |
| `coord_precision_deg` | float | `0.01` where `latitude`/`longitude` were rounded to 0.01 degree because the station is on a well or well group (#93 rule 3, `co_pipeline_core.personal_info.generalize_coords`); blank = as published by the source. |

### Published station table — `data/processed/sites.csv`

Written by every pipeline run (`clean.run`) from the seed above: the same rows and columns, plus two names joined from the shared DWR reference lookups through `co_pipeline_core.reference` (#122), inserted after `water_district`:

| Column | Type | Description |
| --- | --- | --- |
| `division_name` | string | DWR's name for `division` (`divisionName` in the reference table `waterdivision`): South Platte, Arkansas, Rio Grande, Gunnison, Colorado, Yampa/White, San Juan/Dolores. Blank when `division` is blank. |
| `water_district_name` | string | DWR's name for `water_district` (`waterDistrictName` in `waterdistrict`; district numbers are unique statewide). Blank when `water_district` is blank or not a Colorado district (2 DWR rows on 2026-12-09, both out of state). |

`basin` (this pipeline's own major-river basin) and `division_name` (DWR's administrative division) are different groupings: use `basin` to compare with USGS and the other pipelines' basins, `division_name` / `water_district_name` to match DWR administration (calls, water rights, structures).

### Reviewed classes — `data/lookups/station_class_review.csv`

The one hand-edited input to the seed: `source, site_id, station_class, note, reviewed_on`. A row overrides the automatic class (`class_basis = review`). Use it for stations nothing structured classifies (`unclassified`) and for structured types that mislead (USGS types the Adams Tunnel `SB-TSM`, a mine tunnel; DWR telemetry types a canal wasteway "Stream Gage"). The first 27 rows were entered on 2026-12-09 from each station's full name and operator, one station at a time, and still need a human check. Edit it, then regenerate `sites.csv` with the builder.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
