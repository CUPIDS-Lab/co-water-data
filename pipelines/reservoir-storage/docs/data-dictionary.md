# Data dictionary — `reservoir-storage.csv`

Hand-maintained, one entry per column. The machine-enforced side of this
contract is the pandera `CanonicalLong` model in `src/reservoir/schema.py`; the
mechanical sanity check is the auto-generated `docs/variables.csv` (from
`audit.variables_report`). If the dictionary and `variables.csv` disagree, the
parser is usually wrong.

**Grain:** one row per `(source, reservoir_id, datetime, variable)` (tidy long).
**Provenance:** join `(source, vintage)` → `data/processed/provenance.csv`.

## `source`
- **Type:** `string`
- **Description:** Which API the observation came from.
- **Vocabulary:** `dwr_cdss` · `reclamation_rise` · `northern_water`.
- **Crosswalk:** joins to `provenance.csv` and to `data/lookups/reservoirs.csv`.

## `vintage`
- **Type:** `string`
- **Description:** Extract identifier. `"current"` for these live pulls; the
  actual retrieval timestamp is in `provenance.csv:retrieved_at`.

## `reservoir_id`
- **Type:** `string`
- **Description:** Source-native station/site identifier (CDSS `abbrev`, RISE
  reservoir slug, ArcGIS `STATION_ID`).
- **Known caveats:** Not harmonized across sources — the same physical reservoir
  may carry different ids per source. A cross-source id crosswalk is future work
  (`reservoirs.csv` is the seed).

## `reservoir_name`
- **Type:** `string` (nullable)
- **Description:** Human-readable reservoir name as reported by the source.

## `datetime`
- **Type:** `datetime` (UTC, day-resolution)
- **Description:** Observation date. Sources report at different sub-daily times;
  align on the **date**, not the timestamp.
- **Known caveat:** Some days carry **multiple readings** in the source — a sub-daily
  timestamp or a later same-day revision (e.g. RISE ruedi 2026-03-06 at 06:00Z and
  07:00Z; DWR same-day `AF`/`ACFT` revisions). The pipeline floors to the date and
  keeps the **latest reading** per `(reservoir, date, variable)`, so there is exactly
  one row per day. Revised/superseded same-day values are dropped (the differences are
  typically negligible).

## `variable`
- **Type:** `string`
- **Description:** What is measured.
- **Vocabulary / units:** `storage_af` (acre-ft) · `pct_capacity` (percent) ·
  `elevation_ft` (ft) · `release_cfs` (cfs) · `inflow_cfs` (cfs).
- **`elevation_ft` is feet above sea level.** CDSS reports some stations' gage
  height (stage on a local datum) under the same `ELEV` parameter; those values fall
  outside 3,000-12,500 ft and are screened out (#40), not published as elevations.

## `value`
- **Type:** `Float64` (nullable)
- **Description:** The measurement, in the unit given by `unit`. NA preserved
  (suppressed/absent readings) — never silently zero-filled. A real `0` stays `0`
  (#39).
- **Screening:** values that fail the plausibility screen (`src/reservoir/screen.py`,
  #40) are removed, not corrected: `storage_af < 0`, `release_cfs < 0`,
  `elevation_ft` outside 3,000-12,500 ft, more than 200 ft from its 31-day centered
  rolling median, or more than 1,000 ft from its series median. Each run lists the
  removed rows in `data/audit/screened_out.csv`.

## `unit`
- **Type:** `string`
- **Description:** Unit of `value`. Derived from `variable`; one of
  `acre-ft` · `percent` · `ft` · `cfs`.

## `qa_flag`
- **Type:** `string` (nullable)
- **Description:** Source quality/approval code, preserved as reported.
- **DWR/CDSS:** `flagA` and `flagB`, each tagged with its field and joined by a
  space: `A:O`, `B:*`, `A:O B:Eqp`. The tag matters because the same code can occur
  in either field (`*` does). A null or blank flag is skipped; no flag at all is NA.
  Values seen on 2026-12-09: `flagA` ∈ {`O`, `U`, `*`}; `flagB` ∈ {`*`, `M`, `E`,
  `Eqp`, `B`, `b`, `e`, `p`, `m`, `Ssn`, `+`, `Ice`, `-`}. CDSS documents these only
  as "Flag A"/"Flag B"; their meanings are not decoded here.
- **RISE:** always NA. RISE results carry no flag field (`status` is null on every
  row seen).

## `concept`
- **Type:** `string` (nullable)
- **Description:** Cross-source concept key (`reservoir.storage_af`, …) from
  `data/lookups/concepts.yaml`. **Concepts carry caveats** — especially the
  vertical-datum caveat on elevation; read the catalog before comparing across
  sources.

## Known issues (2026-06-22 QA audit, updated 2026-12-09)

Defects found auditing the built CSV against `data-bulletproofing-checklist.md` and `data-quality-checklist.md`. Documented here so downstream users are not surprised; tracked in issues #38–#41. The blocking items (#38-#40) cleared on 2026-12-09; publication itself is gated by #36.

- **Reconciliation — passing 2026-12-09 ([#38](https://github.com/CUPIDS-Lab/co-water-data/issues/38)).** All 14 dated anchors (4 RISE + 4 DWR reservoirs, values from Reclamation's Upper Colorado Basin reservoir data pages) agree within 1%; see `docs/survey-notes.md` and `audits/qa/2026-12-09-reservoir-reconciliation.md`. A full-series comparison of the same reservoirs found the RISE records identical to Reclamation's on every shared day, but **DWR and Reclamation disagree by more than 1% on 2-12% of days** (mostly 1985-2004; 96.8-99.8% agreement since 2016). They are two agencies' records and are published as reported. Dillon's DWR storage reads 3.6-20.3 million acre-ft on 1996-07-18/19 and 1999-10-13/14, the days of its screened impossible elevations; those storage rows are not screened yet ([#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134)).
- **Impossible values — screened 2026-12-09 ([#40](https://github.com/CUPIDS-Lab/co-water-data/issues/40)).** `reservoir.screen` now removes them before the CSV is written and lists each removed row, with its rule, in `data/audit/screened_out.csv`. On the 2026-12-09 pull (20 RISE + 90 of 118 DWR reservoirs; the rest hit the CDSS daily limit) it removed 225,915 of 2,129,743 rows: 224,991 `elevation_out_of_range`, 458 `elevation_off_series`, 86 `elevation_spike`, 380 `negative_release`, 0 `negative_storage`. Dillon's 70,235.71 ft (1996-07-19), 14,326 ft and 14,908 ft readings are among them. Almost all of the out-of-range rows are **gage heights**: 34 of the 77 DWR stations with an `ELEV` series report a stage on a local datum (about -107 to 200 ft) for their whole record, and 17 more for part of it (Cheesman for 61% of its record). A gage height is not a pool elevation, so it is not published as `elevation_ft`. The 380 negative releases are all RISE: Willow Creek (227), Pinewood (78), Morrow Point (31), Marys Lake (18), Ruedi (14), Turquoise (11) and Horsetooth (1). Willow Creek, Pinewood and Marys Lake are pump-back or pumped-storage sites, so a negative value may record water pumped in through the outlet; it is still not a release.
- **Suspect values the screen does not catch.** The screen only removes values no reservoir can have. Some remaining values are implausible for their reservoir but not impossible in general: DWR Bear Creek (`BCRRESCO`) storage reads 391,113 acre-ft on 1996-10-15 and sits flat at 41,932 acre-ft for days in April 2005, against a usual ~2,000 acre-ft. A per-reservoir capacity check would catch these; it needs capacities the seed does not carry yet. RISE Horsetooth storage reads 0 on 27 days in 1986-1990 alongside a placeholder elevation of exactly 5,000.00 ft (the elevations are screened; the storage zeros are published as reported).
- **RISE zeros read as missing — fixed 2026-12-09 ([#39](https://github.com/CUPIDS-Lab/co-water-data/issues/39)).** The RISE parser used `result or value`, so a real `0` became NA. It now keeps `0` as `0.0` and only a `null` becomes NA. On the 2026-12-09 full RISE pull (20 reservoirs, 1,062,380 rows) this moves **4,544 rows from NA to 0**: 4,498 `release_cfs` (days with releases shut off), 32 `storage_af` and 14 `elevation_ft`. RISE NA counts fall to 1,002 storage / 9 release / 1,328 elevation, which are real `null` results (e.g. Blue Mesa storage 1966-02-01 to 1968-11-29). The 32 storage zeros are Horsetooth (27 days, 1986-10-20 to 1990-06-21), Marys Lake (4 days, 1987-10-09 to 1987-10-12) and Lake Powell on 1963-06-28 (the first day of record). The Horsetooth zeros coincide with an elevation of exactly 5,000.00 ft and look like placeholders rather than an empty reservoir; they are published as reported. DWR storage zeros (9,600 rows) were never affected: the DWR parser reads `measValue` directly.
- **`qa_flag` corruption — fixed 2026-12-09 ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The DWR parser wrote a null flag as the string `"None"`, so most DWR rows carried `"None None"` or `"O None"`. Null flags are now skipped and each flag is tagged with its field (see `qa_flag` above). On the 2026-12-09 pull, 1,560,940 rows have no flag (NA); the most common flags are `A:O` (273,420), `B:*` (33,232) and `A:U` (15,295).
- **Record counts — explained 2026-12-09 ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The seed enumerates 138 reservoirs (118 DWR + 20 RISE). The 2026-06-22 audit found 53 in the CSV; the cause was never recorded because `fetch` logged neither 404s nor the reservoirs it lost. The 2026-12-09 pull shows what it most likely was: all 20 RISE reservoirs and 90 DWR reservoirs returned data; **27 expected DWR reservoirs were dropped because CDSS answered HTTP 403** once the anonymous daily limit was reached (one more lost only its `ELEV` series to a 403 and one to a 500); 1 (Garnet Mesa, `4103652A`) has only null values; 1 (Pomona, `POMLAKCO`) reports only a gage height, which the screen removes; 11 DWR stations have no `ELEV` series (404) but do have storage. Three DWR stations whose period of record ended in 2021-22 are not expected to report. `fetch` now lists 404s in `data/audit/fetch_nodata.json`, and the pipeline's **coverage gate** (`audit.coverage_gaps`, exit code 4) compares the CSV with the **expected-non-empty set** (every RISE reservoir with a storage item id, and every DWR station whose seed period of record ends within a year of the newest one: 135 reservoirs) and writes each missing reservoir with its reason (`fetch_error`, `parse_error`, `screened`, `no_data`, `not_fetched`) to `data/audit/coverage_gaps.json`. A throttled run now fails instead of publishing a partial dataset.
- **Same reservoir in both sources — intentionally distinct series ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** Thirteen reservoirs appear in both sources under different ids and name casing (table below). They are kept as separate series, not merged: DWR's value is the mean of the day's telemetry readings, Reclamation's is an end-of-day value from its own database, and the two can use different capacity tables. On 2026-06-21 their storage agreed within 0.3% at Carter, Granby, Horsetooth, McPhee and Ruedi, and differed by 1.4% at Blue Mesa (a filling reservoir, where the daily mean and the end-of-day value diverge) and by 6% and 20% at Pinewood and Marys Lake (small pumped-storage pools that swing within a day). Use `source` to pick one; do not sum or average across sources.
- **False precision.** DWR values are daily means of up to 96 readings and are published as computed (e.g. 9,016.243774 ft); RISE elevations come to 0.01 ft. Neither is meaningful past the gauge's resolution (typically 0.01 ft for pool elevation) and the vertical-datum caveat on `elevation_ft` dwarfs both. Values are published unrounded so they match the sources exactly; round to 0.01 ft (elevation), 1 acre-ft (storage) and 1 cfs (release) for reporting.
- **Documented & accepted (not defects):** real historical gaps per site; multi-reading-per-day flooring (tested); vertical-datum and capacity-baseline caveats (`concepts.yaml`).



### Reservoirs in both sources

| RISE `reservoir_id` | RISE name | DWR `reservoir_id` | DWR name |
|---|---|---|---|
| `blue-mesa` | Blue Mesa Reservoir | `BLMRESCO` | BLUE MESA RESERVOIR |
| `carter` | Carter Lake | `CARTERCO` | CARTER RESERVOIR |
| `granby` | Lake Granby | `GRARESCO` | GRANBY RESERVOIR |
| `horsetooth` | Horsetooth Reservoir | `HORTOOCO` | HORSETOOTH RESERVOIR |
| `lake-estes` | Lake Estes | `OLYDAMCO` | OLYMPUS DAM AT LAKE ESTES |
| `marys-lake` | Marys Lake | `MARYLACO` | MARY'S LAKE AT ESTES PARK |
| `mcphee` | McPhee Reservoir | `MCPRESCO` | MCPHEE RESERVOIR |
| `pinewood` | Pinewood Reservoir | `PINRESCO` | PINEWOOD RESERVOIR |
| `ruedi` | Ruedi Reservoir | `RUERESCO` | RUEDI RESERVOIR NEAR BASALT |
| `shadow-mountain` | Shadow Mountain Reservoir | `SHARESCO` | SHADOW MOUNTAIN RESERVOIR |
| `turquoise` | Turquoise Reservoir | `TURQLACO` | TURQUOISE LAKE AT SUGARLOAF DAM NEAR LEADVILLE CO |
| `twin-lakes` | Twin Lakes Reservoir | `TWIRESCO` | TWIN LAKES RESERVOIR, CO |
| `willow-creek` | Willow Creek Reservoir | `WILRESCO` | WILLOW CREEK RESERVOIR |

Matched on normalized names (plus Lake Estes, listed by DWR under its dam) in `data/lookups/reservoirs.csv` (2026-12-09); a name match is not a guarantee of the same gauge.

---

## Station metadata — `data/lookups/reservoirs.csv`

Sidecar metadata about each reservoir (one row per `(source, reservoir_id)`), joined to the observations above by `reservoir_id`. Hand-curated seed; the metadata columns are filled in place by `scripts/build_reservoirs_seed.py` from the CDSS telemetrystation catalog (dwr) and the RISE `location` records (rise) — it does **not** re-enumerate, so the curated set is preserved.

| Column | Type | Description |
| --- | --- | --- |
| `source` | string | `dwr_cdss` · `reclamation_rise`. |
| `reservoir_id` | string | CDSS abbrev / RISE slug — matches the output `reservoir_id`. |
| `reservoir_name` | string | Reservoir name. |
| `basin` | string | A named basin, or blank. All RISE rows have one; 7 DWR rows carry a hand-entered name (`South Platte`, `Blue`, `Colorado`, `South Boulder`). Until 2026-12-09 most DWR rows held their water-district number here; that number now lives in `water_district` (#122). |
| `rise_item_ids` | json | RISE catalog-item ids per variable (`storage_af`/`elevation_ft`/`release_cfs`); drives the RISE pull. Empty for dwr rows. |
| `latitude` / `longitude` | float | Decimal degrees, WGS84. dwr from CDSS telemetrystation; rise from the RISE `location` GeoJSON point. |
| `elevation_ft` | float | Fixed site elevation, feet — **rise rows only** (RISE `location.elevation`). Blank for dwr rows: a reservoir's pool elevation is a measured variable (the `ELEV` series), not static metadata, and the telemetrystation record exposes none. |
| `county` | string | Colorado county — **dwr rows only** (the RISE location carries no county). |
| `division` / `water_district` | int | DWR water division (1–7) and water district — **dwr rows only**, from the CDSS telemetrystation record (`division`, `waterDistrict`, requested with `fields=`; #122). Blank on RISE rows. For a DWR id that is a WDID (`0203358B`), `water_district` equals its first two digits (`co_pipeline_core.reference.water_district_of_wdid`; tested). |
| `start_date` / `end_date` | date | CDSS station period of record — **dwr rows only** (RISE POR is per-series, not on the location). |
| `notes` | string | Provenance note. |

> **Out-of-state RISE reservoirs are expected.** Lake Powell, Flaming Gorge and Navajo sit outside Colorado by design — they regulate Colorado-basin water. (A coordinate check during enrichment also corrected `willow-creek`, whose RISE item ids had referenced the *Montana* Willow Creek; they now point to Willow Creek Reservoir (CO), RISE location 515.)

### Published reservoir table — `data/processed/reservoirs.csv`

Written by every pipeline run (`clean.run`) from the seed above: the same rows and columns, plus two names joined from the shared DWR reference lookups through `co_pipeline_core.reference` (#122), inserted after `water_district`:

| Column | Type | Description |
| --- | --- | --- |
| `division_name` | string | DWR's name for `division` (`divisionName` in the reference table `waterdivision`). |
| `water_district_name` | string | DWR's name for `water_district` (`waterDistrictName` in `waterdistrict`; district numbers are unique statewide). |

Both are set on all 118 DWR rows and blank on the 20 RISE rows. If a future DWR row lacks codes, the published table takes the district from a WDID id and the division from the district (reference table `waterdistrict`); a blank or `0` code stays blank.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
