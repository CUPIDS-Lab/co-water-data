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
  `elevation_ft` (ft) · `gage_height_ft` (ft) · `release_cfs` (cfs) · `inflow_cfs` (cfs).
- **`elevation_ft` is feet above sea level.** CDSS reports some stations' gage
  height (stage on a local datum) under the same `ELEV` parameter; those values are
  published as `gage_height_ft`, never as `elevation_ft`.
- **`gage_height_ft` is a stage on each station's own local datum (#133)** — the
  water level above the station's gage zero, not above sea level. **Values are not
  comparable across reservoirs, nor with `elevation_ft`** (not even at the same
  reservoir in another period); compare a station only with itself. Only DWR rows
  carry it. CDSS publishes no gage datum or stage-to-elevation offset, so the
  classification is inferred from the values: a DWR `ELEV` value below 3,000 ft is a
  gage height when it lies in -500 to 1,000 ft and belongs to a run of at least 30
  consecutive below-3,000 ft days that are not all one value. The rule works per
  period, so a station that switched (Cheesman: stage until 2012-09-11, elevation
  from 2012-09-12) carries `gage_height_ft` for one period and `elevation_ft` for the
  other, never both on one day. Concept `reservoir.gage_height_ft`.

## `value`
- **Type:** `Float64` (nullable)
- **Description:** The measurement, in the unit given by `unit`. NA preserved
  (suppressed/absent readings) — never silently zero-filled. A real `0` stays `0`
  (#39).
- **Screening:** values that fail the plausibility screen (`src/reservoir/screen.py`,
  #40) are removed, not corrected: `storage_af < 0`, `release_cfs < 0`,
  `elevation_ft` outside 3,000-12,500 ft (and not a gage height), more than 200 ft
  from its 31-day centered rolling median, or more than 1,000 ft from its series
  median; a `gage_height_ft` more than 100 ft from its 31-day centered rolling median
  or more than 300 ft from its series' median stage (#133); and storage above the
  reservoir's capacity or on a day with a screened elevation (#134). Each run lists
  the removed rows in `data/audit/screened_out.csv`.

## `unit`
- **Type:** `string`
- **Description:** Unit of `value`. Derived from `variable`; one of
  `acre-ft` · `percent` · `ft` · `cfs`. Both `elevation_ft` and `gage_height_ft` are
  in `ft`: read `variable`, not `unit`, to tell them apart.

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
  vertical-datum caveat on elevation and the local-datum caveat on
  `reservoir.gage_height_ft`; read the catalog before comparing across
  sources.

## Known issues (2026-06-22 QA audit, updated 2026-12-09)

Defects found auditing the built CSV against `data-bulletproofing-checklist.md` and `data-quality-checklist.md`. Documented here so downstream users are not surprised; tracked in issues #38–#41. The blocking items (#38-#40) cleared on 2026-12-09; publication itself is gated by #36.

- **Reconciliation — passing 2026-12-09 ([#38](https://github.com/CUPIDS-Lab/co-water-data/issues/38)).** All 14 dated anchors (4 RISE + 4 DWR reservoirs, values from Reclamation's Upper Colorado Basin reservoir data pages) agree within 1%; see `docs/survey-notes.md` and `docs/audits/qa/2026-12-09-reservoir-reconciliation.md`. A full-series comparison of the same reservoirs found the RISE records identical to Reclamation's on every shared day, but **DWR and Reclamation disagree by more than 1% on 2-12% of days** (mostly 1985-2004; 96.8-99.8% agreement since 2016). They are two agencies' records and are published as reported. Dillon's DWR storage reads 3.6-20.3 million acre-ft on 1996-07-18/19 and 1999-10-13/14, the days of its screened impossible elevations; since [#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134) those storage rows are screened out too (see below).
- **Impossible values — screened 2026-12-09 ([#40](https://github.com/CUPIDS-Lab/co-water-data/issues/40)).** `reservoir.screen` now removes them before the CSV is written and lists each removed row, with its rule, in `data/audit/screened_out.csv`. On the 2026-12-09 pull (20 RISE + 90 of 118 DWR reservoirs; the rest hit the CDSS daily limit) it removed 225,915 of 2,129,743 rows: 224,991 `elevation_out_of_range`, 458 `elevation_off_series`, 86 `elevation_spike`, 380 `negative_release`, 0 `negative_storage`. Dillon's 70,235.71 ft (1996-07-19), 14,326 ft and 14,908 ft readings are among them. Almost all of the out-of-range rows are **gage heights**: 34 of the 77 DWR stations with an `ELEV` series report a stage on a local datum (about -107 to 200 ft) for their whole record, and 17 more for part of it (Cheesman for 61% of its record). A gage height is not a pool elevation, so it is not published as `elevation_ft`; since #133 it is published as `gage_height_ft` instead of being removed (next item). The 380 negative releases are all RISE: Willow Creek (227), Pinewood (78), Morrow Point (31), Marys Lake (18), Ruedi (14), Turquoise (11) and Horsetooth (1). Willow Creek, Pinewood and Marys Lake are pump-back or pumped-storage sites, so a negative value may record water pumped in through the outlet; it is still not a release.
- **Gage heights reported under `ELEV` — published as `gage_height_ft` 2026-12-09 ([#133](https://github.com/CUPIDS-Lab/co-water-data/issues/133)).** The screen used to remove every DWR `ELEV` value below 3,000 ft; it now reclassifies the stage periods (see `variable` above) and removes only the rest. Re-cleaning the complete keyed build of 2026-12-09 (`docs/audits/qa/2026-12-09-reservoir-qa-gates.md`) publishes **309,665 `gage_height_ft` rows at 59 DWR reservoirs**, from 173 (`ROMOCOCO`) to 13,744 (`HENRESCO`); 23 of them also have `elevation_ft` for another period. Screened rows fall from 313,821 to 4,156: `elevation_out_of_range` drops from 311,009 to 589 (isolated zeros, stuck placeholder runs such as DWR Horsetooth's 44 days of exactly 0 in 1997, short low runs such as its 13 days of 4-1,014 ft in 1999, and the 1,000-3,000 ft daily means of days that mix stage and elevation), plus 215 `gage_height_spike` and 540 `gage_height_off_series` (Upper Blue at 356-998 ft for weeks in 1990-2002 against a median stage of about 50 ft; Lake Minnequa at -385 ft for 37 days in 2024; Pearl Lake at 323-655 ft in 2001-02). Pomona (`POMLAKCO`) and Spring Creek (`SPCRESCO`), which report only a stage, now reach the CSV, so the coverage gate's only gap is Garnet Mesa, now a known-empty station (#201, next items). **Caveats:** the datum is each station's own and CDSS does not publish it, so a stage cannot be converted to elevation or compared between reservoirs; the classification is inferred from values, not from station metadata, so a station whose stage happens to read above 3,000 ft or whose stage period is shorter than 30 days is not caught; and stages within 300 ft of the series median pass even where the reservoir is shallower than that (Pearl Lake still has values near 300 ft against a median of 3.5 ft). The gage datum of each station is a question for DWR.
- **Storage above capacity and storage on bad-elevation days — screened 2026-12-09 ([#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134)).** Two more rules remove storage values that are impossible for their own reservoir. `storage_above_capacity` removes `storage_af` more than 10% above the reservoir's capacity in `data/lookups/reservoir_capacities.csv` (see below); the capacity includes flood-surcharge storage, so a flood-control reservoir's real flood pool passes (Bear Creek: normal pool 2,000 acre-ft, capacity 75,000). `storage_from_screened_elevation` removes `storage_af` on a day whose `elevation_ft` from the same source and reservoir was screened as a spike, off its series, or above 12,500 ft, because the agencies compute storage from elevation; days whose elevation is a gage height (below 3,000 ft) keep their storage. On the complete keyed build of 2026-12-09 (`docs/audits/qa/2026-12-09-reservoir-qa-gates.md`) the first rule removed 1,504 rows at 29 reservoirs and the second 204 rows. Among them: all four of Dillon's 3.6-20.3 million acre-ft readings, Bear Creek's 391,113 acre-ft on 1996-10-15, 821 days of DWR Upper Blue (`BLURESCO`) storage at 4,400-58,500 acre-ft in 1990-1999 against a capacity of 2,635, and the 27 RISE Horsetooth storage zeros beside its 5,000.00 ft placeholder elevations. Not caught: Bear Creek's 44,952 acre-ft on 1996-10-16 (inside the flood pool; its elevation that day, 5,565 ft, was not screened).
- **Flat-lined storage is kept, and listed for review ([#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134)).** A stuck gauge repeats one value (DWR Bear Creek reads exactly 41,932 acre-ft from 2005-04-15 to 2005-05-12; DWR Rio Grande reads 74,034.11 acre-ft for most of 1998-1999), but full, empty and small reservoirs also repeat values for days (Boss Lake reports whole acre-feet). No rule separates them without removing real data, so these values stay published. `data/audit/flat_storage_runs.csv` lists every run of 7 or more identical daily storage values above the reservoir's normal-pool storage (+10%): 99 runs at 7 reservoirs on 2026-12-09, 71 of them Boss Lake. Check it before using a reservoir's storage for a period it covers.
- **Capacity limits of the screen.** Eight DWR reservoirs have no capacity and are not checked against one: six with no matching dam record in either register (`0203358B`, `1403593A`, `DORYLKCO`, `DOZRESCO`, `FILLAKCO`, `RBLRESCO`) and two whose register capacity sits below years of their own record (Cottonwood Lake `COTRESCO`, Tarryall `TARRESCO`; probably an out-of-date register). Cottonwood Lake's 533 acre-ft readings (2019-2021, register 125) are therefore still published. The National Inventory of Dams gives Turquoise Lake (Sugarloaf Dam) a maximum storage of 1,833,700 acre-ft, 14 times its normal storage, so the rule cannot catch an error there.
- **RISE zeros read as missing — fixed 2026-12-09 ([#39](https://github.com/CUPIDS-Lab/co-water-data/issues/39)).** The RISE parser used `result or value`, so a real `0` became NA. It now keeps `0` as `0.0` and only a `null` becomes NA. On the 2026-12-09 full RISE pull (20 reservoirs, 1,062,380 rows) this moves **4,544 rows from NA to 0**: 4,498 `release_cfs` (days with releases shut off), 32 `storage_af` and 14 `elevation_ft`. RISE NA counts fall to 1,002 storage / 9 release / 1,328 elevation, which are real `null` results (e.g. Blue Mesa storage 1966-02-01 to 1968-11-29). The 32 storage zeros are Horsetooth (27 days, 1986-10-20 to 1990-06-21), Marys Lake (4 days, 1987-10-09 to 1987-10-12) and Lake Powell on 1963-06-28 (the first day of record). The Horsetooth zeros coincide with an elevation of exactly 5,000.00 ft and look like placeholders rather than an empty reservoir; they are published as reported. DWR storage zeros (9,600 rows) were never affected: the DWR parser reads `measValue` directly.
- **`qa_flag` corruption — fixed 2026-12-09 ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The DWR parser wrote a null flag as the string `"None"`, so most DWR rows carried `"None None"` or `"O None"`. Null flags are now skipped and each flag is tagged with its field (see `qa_flag` above). On the 2026-12-09 pull, 1,560,940 rows have no flag (NA); the most common flags are `A:O` (273,420), `B:*` (33,232) and `A:U` (15,295).
- **Record counts — explained 2026-12-09 ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The seed enumerates 138 reservoirs (118 DWR + 20 RISE). The 2026-06-22 audit found 53 in the CSV; the cause was never recorded because `fetch` logged neither 404s nor the reservoirs it lost. The 2026-12-09 pull shows what it most likely was: all 20 RISE reservoirs and 90 DWR reservoirs returned data; **27 expected DWR reservoirs were dropped because CDSS answered HTTP 403** once the anonymous daily limit was reached (one more lost only its `ELEV` series to a 403 and one to a 500); 1 (Garnet Mesa, `4103652A`) has only null values (a known-empty station since #201; see below); 1 (Pomona, `POMLAKCO`) reports only a gage height, which the screen removed (published as `gage_height_ft` since #133); 11 DWR stations have no `ELEV` series (404) but do have storage. Three DWR stations whose period of record ended in 2021-22 are not expected to report. `fetch` now lists 404s in `data/audit/fetch_nodata.json`, and the pipeline's **coverage gate** (`audit.coverage_gaps`, exit code 4) compares the CSV with the **expected-non-empty set** (every RISE reservoir with a storage item id, and every DWR station whose seed period of record ends within a year of the newest one: 135 reservoirs) and writes each missing reservoir with its reason (`fetch_error`, `parse_error`, `screened`, `no_data`, `not_fetched`) to `data/audit/coverage_gaps.json`. A throttled run now fails instead of publishing a partial dataset.

- **Garnet Mesa is a known-empty station — 2026-12-09 ([#201](https://github.com/CUPIDS-Lab/co-water-data/issues/201)).** CDSS answers its `STORAGE` request with only null values and its `ELEV` request with 404 "zero records", so it never reaches the CSV and every complete refresh failed the coverage gate (exit 4). By maintainer decision it stays in `data/lookups/reservoirs.csv` and is still fetched every run, but it is listed in `audit.KNOWN_EMPTY` (`src/reservoir/audit.py`, with the reason, the date and the decision link), and the gate does not count it as missing. `coverage_gaps.json` lists every known-empty station each run under `known_empty`, with what this run found (`no_data`, or `fetch_error` if its request failed); `summary-latest.md` shows the same table. If a known-empty station starts returning values it is published like any other, logged with a ⚠, and listed under `known_empty_with_data`: take it off the list then. With #133 (Pomona, Spring Creek) and this, a complete keyed refresh has no coverage gap.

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

## Reservoir capacities — `data/lookups/reservoir_capacities.csv`

The capacity of the dam behind each reservoir, for the `storage_above_capacity` screen (#134). One row per reservoir in `reservoirs.csv`. Built by `scripts/build_reservoir_capacities.py` from two public registers: **CO DWR Dam Safety** (`damsafety/damsafetydaminfojd`: the State's dam id, name, normal storage and NID number) and the **USACE National Inventory of Dams** (`nid.sec.usace.army.mil/api/dams/<NID id>/inventory`: maximum and normal storage). A DWR reservoir is matched to its dam by the telemetry station's WDID; 47 DWR reservoirs (the station's WDID is not on a dam record, or points at a breached or never-built dam) and all 20 RISE reservoirs use a reviewed match listed in the script. Each match was checked against the reservoir's observed storage. Only dam ids, names and storage figures are recorded; the CDSS requests name their columns, so Dam Safety owner and contact fields are never downloaded (#93).

| Column | Type | Description |
| --- | --- | --- |
| `source` / `reservoir_id` / `reservoir_name` | string | As in `reservoirs.csv`. |
| `dwr_dam_id` | string | CO DWR Dam Safety dam id (blank for the out-of-state dams). |
| `nid_id` | string | National Inventory of Dams id (`CO00875`), blank when NID has no record. |
| `dam_name` | string | Dam name in the register (Turquoise Lake's dam is `SUGARLOAF`). |
| `match` | string | `WDID`, `reviewed (Dam Safety)` or `reviewed (NID)`; blank when no dam was matched. |
| `dwr_normal_storage_af` / `nid_normal_storage_af` | float | Storage at the normal pool, acre-ft, per each register. |
| `nid_max_storage_af` | float | NID maximum storage, acre-ft: storage below the highest attainable pool, **including flood surcharge**. |
| `nid_storage_af` | float | NID's summary storage (the larger of its maximum and normal storage). |
| `capacity_af` | float | The screen's ceiling: the largest of the four figures above. Blank: not checked. |
| `capacity_basis` | string | Which figure `capacity_af` is (`NID maxStorage`, `DWR normalStorage`, ...). |
| `notes` | string | Why a matched reservoir has no capacity. |
| `retrieved` | date | When the registers were read. |

`capacity_af` is a dam-safety figure, not an operating one: it is the most water the reservoir can hold, flood pool included, not the "full" level used for percent of capacity (see the capacity-baseline caveat in `concepts.yaml`). Do not divide by it to report how full a reservoir is.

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
