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

## `value`
- **Type:** `Float64` (nullable)
- **Description:** The measurement, in the unit given by `unit`. NA preserved
  (suppressed/absent readings) — never silently zero-filled.

## `unit`
- **Type:** `string`
- **Description:** Unit of `value`. Derived from `variable`; one of
  `acre-ft` · `percent` · `ft` · `cfs`.

## `qa_flag`
- **Type:** `string` (nullable)
- **Description:** Source quality/approval code (CDSS `flagA`/`flagB`, RISE flag).
  Provisional vs. approved is preserved, not dropped.

## `concept`
- **Type:** `string` (nullable)
- **Description:** Cross-source concept key (`reservoir.storage_af`, …) from
  `data/lookups/concepts.yaml`. **Concepts carry caveats** — especially the
  vertical-datum caveat on elevation; read the catalog before comparing across
  sources.

## Known issues (2026-06-22 QA audit)

Defects found auditing the built CSV against `data-bulletproofing-checklist.md` and `data-quality-checklist.md`. Documented here so downstream users are not surprised; tracked in the repo `ROADMAP.md`. **Do not treat the current `data/processed` output as publication-ready until the blocking items clear.**

- **Reconciliation not run (blocking — [#38](https://github.com/CUPIDS-Lab/co-water-data/issues/38)).** No passing reconciliation exists; `data/audit/reconcile.json` holds placeholder values. The values have not been independently confirmed against the agencies' current-storage pages.
- **Impossible values present (blocking — [#40](https://github.com/CUPIDS-Lab/co-water-data/issues/40)).** The output contains an elevation of ~70,235 ft (Dillon, 1 row), ~2,903 negative elevations, and ~134 negative `release_cfs`. No range gate screens these yet.
- **RISE zeros read as missing — fixed 2026-12-09 ([#39](https://github.com/CUPIDS-Lab/co-water-data/issues/39)).** The RISE parser used `result or value`, so a real `0` became NA. It now keeps `0` as `0.0` and only a `null` becomes NA. On the 2026-12-09 full RISE pull (20 reservoirs, 1,062,380 rows) this moves **4,544 rows from NA to 0**: 4,498 `release_cfs` (days with releases shut off), 32 `storage_af` and 14 `elevation_ft`. RISE NA counts fall to 1,002 storage / 9 release / 1,328 elevation, which are real `null` results (e.g. Blue Mesa storage 1966-02-01 to 1968-11-29). The 32 storage zeros are Horsetooth (27 days, 1986-10-20 to 1990-06-21), Marys Lake (4 days, 1987-10-09 to 1987-10-12) and Lake Powell on 1963-06-28 (the first day of record). The Horsetooth zeros coincide with an elevation of exactly 5,000.00 ft and look like placeholders rather than an empty reservoir; they are published as reported. DWR storage zeros (9,600 rows) were never affected: the DWR parser reads `measValue` directly.
- **`qa_flag` corruption ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The DWR flag join emits the literal string `"None None"` in ~268k rows (`"O None"` in ~134k) instead of empty/NA.
- **Record-count shortfall ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The CSV covers ~53 reservoirs vs. the 138 enumerated (the rest returned 404/no-data); the shortfall is not yet documented, so a silent drop is indistinguishable from real no-data.
- **Cross-source name casing ([#41](https://github.com/CUPIDS-Lab/co-water-data/issues/41)).** The same reservoir appears as `Blue Mesa Reservoir` (RISE) and `BLUE MESA RESERVOIR` (DWR); no crosswalk yet.
- **Documented & accepted (not defects):** real historical gaps per site; multi-reading-per-day flooring (tested); vertical-datum and capacity-baseline caveats (`concepts.yaml`).


---

## Station metadata — `data/lookups/reservoirs.csv`

Sidecar metadata about each reservoir (one row per `(source, reservoir_id)`), joined to the observations above by `reservoir_id`. Hand-curated seed; the metadata columns are filled in place by `scripts/build_reservoirs_seed.py` from the CDSS telemetrystation catalog (dwr) and the RISE `location` records (rise) — it does **not** re-enumerate, so the curated set is preserved.

| Column | Type | Description |
| --- | --- | --- |
| `source` | string | `dwr_cdss` · `reclamation_rise`. |
| `reservoir_id` | string | CDSS abbrev / RISE slug — matches the output `reservoir_id`. |
| `reservoir_name` | string | Reservoir name. |
| `basin` | string | CDSS water-district number (dwr rows) or named basin (rise rows) — heterogeneous by source (pre-existing). |
| `rise_item_ids` | json | RISE catalog-item ids per variable (`storage_af`/`elevation_ft`/`release_cfs`); drives the RISE pull. Empty for dwr rows. |
| `latitude` / `longitude` | float | Decimal degrees, WGS84. dwr from CDSS telemetrystation; rise from the RISE `location` GeoJSON point. |
| `elevation_ft` | float | Fixed site elevation, feet — **rise rows only** (RISE `location.elevation`). Blank for dwr rows: a reservoir's pool elevation is a measured variable (the `ELEV` series), not static metadata, and the telemetrystation record exposes none. |
| `county` | string | Colorado county — **dwr rows only** (the RISE location carries no county). |
| `start_date` / `end_date` | date | CDSS station period of record — **dwr rows only** (RISE POR is per-series, not on the location). |
| `notes` | string | Provenance note. |

> **Out-of-state RISE reservoirs are expected.** Lake Powell, Flaming Gorge and Navajo sit outside Colorado by design — they regulate Colorado-basin water. (A coordinate check during enrichment also corrected `willow-creek`, whose RISE item ids had referenced the *Montana* Willow Creek; they now point to Willow Creek Reservoir (CO), RISE location 515.)

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
