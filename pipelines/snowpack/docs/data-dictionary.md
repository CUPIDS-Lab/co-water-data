# Data dictionary — `snowpack.csv`

Hand-maintained, one entry per column. The machine-enforced side of this contract is the pandera `CanonicalLong` model in `src/snowpack/schema.py`; the mechanical sanity check is the auto-generated `docs/variables.csv` (from `audit.variables_report`). If the dictionary and `variables.csv` disagree, the parser is usually wrong.

**Grain:** one row per `(source, site_id, datetime, variable)` (tidy long). **Provenance:** join `(source, vintage)` → `data/processed/provenance.csv`.

## `source`
- **Type:** `string`
- **Description:** Which NRCS network the observation came from.
- **Vocabulary:** `nrcs_snotel` (automated SNOTEL, network `SNTL`) · `nrcs_snowcourse` (manual snow course, network `SNOW`).
- **Crosswalk:** joins to `provenance.csv` and to `data/lookups/sites.csv`.

## `vintage`
- **Type:** `string`
- **Description:** Extract identifier. `"current"` for these live pulls; the actual retrieval timestamp is in `provenance.csv:retrieved_at`.

## `site_id`
- **Type:** `string`
- **Description:** Source-native station identifier — the **AWDB station triplet** `<id>:CO:<network>` (e.g. `680:CO:SNTL`, `06L02:CO:SNOW`). This is the key the AWDB `data` endpoint takes.
- **⚠️ Known caveat:** a SNOTEL and a same-named snow course are **nearby but distinct sites**, not one site in two namespaces. Use `audit.colocated_pairs` (same name or <2 km) to pair them; do **not** treat the pair as two independent reads of one point. `station_id` (the bare id) and lat/lon/basin live in `data/lookups/sites.csv`.

## `site_name`
- **Type:** `string` (nullable)
- **Description:** Human-readable station name as reported by AWDB (e.g. "Park Cone").

## `datetime`
- **Type:** `datetime` (UTC, day-resolution)
- **Description:** Observation **date**. For SNOTEL this is the daily `date`. For snow courses it is the survey's `collectionDate` (floored to the day) **unless that date cannot be used**, in which case it is the survey's **period date** ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222), see below).
- **Snow-course period date.** AWDB files every snow-course value under a semimonthly period (`year`, `month`, `monthPart`) as well as a `collectionDate`. A survey sits in the half-month that *ends* on its nominal date: `monthPart` `2` of month *M* is the first-of-month survey of *M + 1* (the "Feb 1" survey is `month=1, monthPart=2`, collected about Jan 25 to Feb 4), and `monthPart` `1` is the mid-month survey (`month=5, monthPart=1` is "May 15"). `year` is the calendar year of `month`, so `(Y, 12, 2)` is Jan 1 of *Y + 1*. The pipeline dates a survey (its SWE and depth together) from this period date when:
  1. it has **no `collectionDate`** (`qa_flag` token `dated_by_period:missing`);
  2. its `collectionDate` is **more than 45 days** from the period date (`dated_by_period:far`). In the 2026-12-09 build every plausible date was within 37 days and every wrong one at least 60 days off (Lake Irene's 1986 May 1 survey was dated 1985-09-01);
  3. it shares a day with **another survey of the same station** (`dated_by_period:collision`). Every colliding survey not already on its own period date moves to it, so each survey keeps its own row (Yampa View's 1958 Feb 1 and Mar 1 surveys were both dated 1958-03-01; Feb 1 now sits on 1958-02-01). A survey already on its period date stays and is not flagged.

  NRCS repeats a survey's `collectionDate` on each element; where one element leaves it blank and the other has it (6 values in 2010-2021), the survey uses the date it has. Every repaired value is listed in `data/audit/survey_date_repairs.csv` (see *Derived products*).
- **Known caveat:** absence of a date means **the site was not reporting** that day (or the sensor/course predates/postdates the gap) — it is **not** zero snow. Periods of record differ per station (SNOTEL from 1978-09-30, snow courses from 1936-01-28; SNOTEL snow depth from 1996 at the earliest, most stations 2002–2005). See `data/audit/coverage-*.md`.

## `variable`
- **Type:** `string`
- **Description:** What is measured.
- **Vocabulary / units:**
  - `swe_in` (in) — snow water equivalent (WTEQ). The primary variable.
  - `snow_depth_in` (in) — snow depth (SNWD).
  - `precip_accum_in` (in) — **water-year-cumulative** precipitation accumulation (PREC); SNOTEL only. A running total that resets each Oct 1 — *difference* it for daily/monthly precip; never sum it.
  - `snow_density_pct` (pct) and `air_temp_obs_f` (degF) are **declared for extensibility** (adding them is a parser change, not a contract change) but **not populated** in this build. `air_temp_obs_f` carries the documented SNOTEL extended-range temperature-sensor bias — see `concepts.yaml`.

## `value`
- **Type:** `Float64` (nullable)
- **Description:** The measurement, in the unit given by `unit`. **NA is preserved** for missing/not-reporting days — never silently zero-filled. Impossible negatives (AWDB missing sentinels, e.g. `-99.9`) are mapped to NA.

## `unit`
- **Type:** `string`
- **Description:** Unit of `value`. Derived from `variable`; `in` for SWE/depth/precip (`pct`/`degF` reserved for the declared-but-unpopulated variables).

## `qa_flag`
- **Type:** `string` (nullable)
- **Description:** AWDB quality flags, preserved not dropped — `qcFlag` then `qaFlag`, space-joined — plus, on a snow-course value whose date the pipeline repaired, one pipeline token after them.
  - **qcFlag** (quality control): e.g. `V` valid, `E` edited/estimated, `S` suspect.
  - **qaFlag** (quality assurance): e.g. `P` provisional.
  - **Pipeline token** (snow courses only, #222): `dated_by_period:missing`, `dated_by_period:far` or `dated_by_period:collision` — the value is dated from its survey period, for that reason (see `datetime`). Example: `P dated_by_period:missing`. Filter with `qa_flag.str.contains("dated_by_period")`.
- **Why it matters:** recent SNOTEL values are provisional and may be revised; a SNOTEL↔snow-course disagreement on recent dates is usually a provisional/revision lag. Full definitions: NRCS NWCC documentation.

## `collection_date_reported`
- **Type:** `string` date `YYYY-MM-DD` (nullable)
- **Description:** Snow courses only. NRCS's own `collectionDate` for a value the pipeline dated from its survey period because that date was far from the period (`dated_by_period:far`) or shared with another survey (`dated_by_period:collision`). **Empty** when `datetime` is the reported `collectionDate` (all SNOTEL rows and nearly all snow-course rows) and when NRCS reported no date (`dated_by_period:missing`). Kept so no source information is lost: a user who prefers NRCS's dates can restore them.

## `concept`
- **Type:** `string` (nullable)
- **Description:** Cross-source concept key (`snowpack.swe_in`, `snowpack.snow_depth_in`, `snowpack.precip_accum_in`) from `data/lookups/concepts.yaml`. **Concepts carry caveats** — the nearby-not-identical co-location, missing ≠ zero, water-year-cumulative precip, % -of-normal methodology, and the temperature-sensor bias. Read the catalog before comparing or combining series.

---

## Derived products (not columns)

- **Basin percent of normal** — `audit.basin_percent_normal` writes `data/audit/basin-percent-normal-*.md` + `.json`: per-basin `100 × Σ current SWE / Σ median SWE`, the headline snowpack metric. The median is **NRCS's own published 1991–2020 median** for the date (issue #223), fetched from AWDB in one request per refresh (`data` endpoint, `elements=WTEQ`, `centralTendencyType=MEDIAN`, all SNOTEL stations, the 7 days up to the as-of date; `snowpack.medians`). The raw response is saved under `data/original/nrcs_median/`, listed in the manifest, and has its own row in `provenance.csv` (`source = nrcs_median`). Stations NRCS gives no median for are left out of the sums and listed, with the reason `no NRCS median`, in the report and the run summary (`summary-latest.md`). Reconciled against the NRCS basin report by `audit.reconcile_basin_pct_normal`.
- **Dated snapshots (as published)** — see the next section.
- **CDSS climate-station crosswalk** — [`../climate-stations/data/lookups/snotel_crosswalk.csv`](../../climate-stations/data/lookups/snotel_crosswalk.csv) (#80) maps each CDSS climate station from the NRCS network to its `site_id` here (`awdb_triplet`). The CDSS `SnowSWE`/`SnowDepth` at those stations re-serves this pipeline's data (SNOTEL dates shifted one day later), so it is not an independent check. `in_snowpack_seed` marks the triplets in `sites.csv`.
- **Snow-course survey-date repairs** — `data/audit/survey_date_repairs.csv` (#222): one row per snow-course value dated from its survey period, with `period_date`, `collection_date_reported`, `days_from_period`, the published `datetime`, `value` and `repair` (`dated_by_period:missing` / `far` / `collision`). It also lists any value that still shares a day with another survey (`collision_unresolved`, the later one is published; none in the 2026-12-09 data) and any value with neither a date nor a usable period (`undatable`, not published; none). Counts are in `survey_date_repairs.json` and the run summary (`summary-latest.md`).
- **Co-location crosswalk** — `audit.colocated_pairs` writes the SNOTEL↔snow-course pairing (which historical snow course a SNOTEL continues), the basis for the cross-source check.

## Dated snapshots — `data/processed/snapshots/` (issue #78)

**As published vs. as revised.** `snowpack.csv` and the `data/audit/basin-percent-normal*` reports are rebuilt from the current AWDB record on every refresh, so they show the record **as revised**: NRCS replaces provisional SNOTEL values (`qaFlag=P`) and may update a station's history. A story's "X% of median" was computed from the record **as published** on its date. The snapshots keep the as-published figures: on each full live refresh the pipeline writes one dated pair and never touches it again (exclusive-create; the monthly workflow commits new files and refuses to change committed ones). To check a story, use the latest snapshot on or before its publication date, and compare `as_of_date` with the date the story describes. A snapshot records what *this pipeline* computed; it is not the NRCS basin report (see `reconcile_basin_pct_normal`). Snapshots exist only from the first refresh after this feature landed and only on refresh dates (monthly, the 1st); they cannot be back-filled.

**Two methods for the median (issue #223).** Snapshots dated **up to and including 2026-12-09** used a median the pipeline **recomputed** from its own record (the median of whatever 1991–2020 years a station had for that month-day); `normal_basis` is `baseline` or `full_record`. Those snapshots also count stations NRCS publishes no median for (short records), which moved some basins by up to 16 points. **Later snapshots** use **NRCS's published median** from AWDB; `normal_basis` is `nrcs_median`, and stations without an NRCS median are left out of the basin sums. Committed snapshots are never rewritten, so compare `normal_basis` before comparing two snapshots.

`basin_pct_normal_<YYYY-MM-DD>.csv` — one row per basin, plus `STATEWIDE`:

| Column | Type | Description |
| --- | --- | --- |
| `snapshot_date` | date | UTC date of the refresh that wrote the file (also in the file name). |
| `as_of_date` | date | Data date the figures describe: the latest SNOTEL SWE date in the record. Usually a day or two before `snapshot_date`. |
| `basin` | string | Colorado major-river basin (from `sites.csv`), or `STATEWIDE`. |
| `stations` | int | SNOTEL stations with both a current value and a positive median. With `nrcs_median`, stations NRCS gives no median for are not counted. |
| `current_swe_in` | float | Σ current SWE over those stations, in inches (0.01). |
| `normal_swe_in` | float | Σ **median** SWE over the same stations, in inches (0.01): NRCS's published medians (`nrcs_median`) or, up to 2026-12-09, medians recomputed from the record. |
| `pct_of_normal` | int | `100 × current / normal`, rounded. This is "percent of median". |
| `normals_period` | string | Normals period of the median: `1991-2020`. |
| `normal_basis` | string | Where the median comes from. `nrcs_median`: NRCS's published median, served by AWDB (snapshots after 2026-12-09). Up to and including 2026-12-09, recomputed from the pipeline's record: `baseline` (over `normals_period`) or `full_record` (no station had data for that day in the baseline window, so the full record was used). |
| `run_id` | string | Pipeline run id: UTC start time, plus `-gh<run id>-<attempt>` in GitHub Actions. |

`station_swe_<YYYY-MM-DD>.csv` — one row per SNOTEL station with a value in the 7 days up to `as_of_date`. Same `snapshot_date`, `as_of_date`, `normals_period`, `normal_basis`, `run_id` columns, plus:

| Column | Type | Description |
| --- | --- | --- |
| `site_id` / `site_name` / `basin` | string | Station triplet, name, and basin (joins to `sites.csv`). |
| `current_date` | date | Date of the station's current value (≤ `as_of_date`). |
| `current_swe_in` | float | Station SWE on `current_date`, in inches. |
| `normal_swe_in` | float | With `nrcs_median`: NRCS's published median for `current_date` (AWDB serves a median only with a day's value, so a station whose latest value is a few days old is compared with the median for that day); **empty when NRCS publishes no median** for the station ("no NRCS median"). Up to 2026-12-09: the median of the record for `as_of_date`'s month-day over `normals_period`; empty if the station had no record for that day. |
| `pct_of_normal` | int | Station percent of median; empty when the median is zero or missing (such stations are left out of the basin sums). |

## Known issues / limitations

- **SNOTEL snow depth starts later than SWE/precip** — the depth sensor was added after the pillow. In the 2026-12-09 build the first depth value per station falls between 1996 and 2025 (62 of 118 stations in 2002–2005). Early absence is "sensor not installed."
- **Snow-course `collectionDate` is sometimes blank or wrong at the source.** *Fixed* ([#222](https://github.com/CUPIDS-Lab/co-water-data/issues/222)): such values are now dated from their survey period and flagged (see `datetime`). Rebuilt from the 2026-12-09 raw files: 323 values (254 surveys, 36 stations) are dated from their period, 39 for a missing date, 190 for a date more than 45 days off and 94 to separate surveys that shared a day; the 73 values that were dropped before are now published (45,303 → 45,376 snow-course rows). A period date is the survey's nominal date, not the day it was measured, which can be a few days either side. Where two surveys shared a date with equal values (for example Gore Pass's 2013 Mar 15 and Apr 1 surveys), NRCS may have entered one survey twice; both are published, flagged, as served.
- **Some SNOTEL days report more SWE than snow depth** (9,005 station-days, about 1% of days with both). That is physically impossible: most are fall days when the depth sensor reads 0 and the pillow reads a little SWE. The values are published as NRCS serves them; check `qa_flag` and treat them with care.
- **`precip_accum_in` dips within a water year on 130 days** (9 by more than 1 in), a gauge artifact. The values are published as served.
- **`precip_accum_in` is cumulative**, not incremental (see above).
- **Temperature & snow density not pulled** (declared only).
- **Seed is active stations**; discontinued stations (even deeper history) are one flag away (`build_sites_seed.py --all`).
- **% of normal is in-season only** (Nov–Jun); off-season it is a degenerate 0/0.
- **Fixed: the normal is now NRCS's published median** ([#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)). The pipeline used to take the median of whatever 1991–2020 years a station had, so it also computed a "normal" for stations NRCS publishes no median for (short records). On 2026-12-08 that moved some basins by up to 16 points (statewide was 84% either way). Basin % of normal now divides by NRCS's own medians from AWDB and leaves those stations out. Snapshots up to and including 2026-12-09 keep the old method (`normal_basis` `baseline`/`full_record`).
- **Basins are HUC-derived.** Each station's basin comes from its HUC (`stations.huc_to_basin`), which can differ from the station lists in NRCS's basin reports, so a basin figure can still differ from NRCS's report even with NRCS's medians.


---

## Station metadata — `data/lookups/sites.csv`

Sidecar metadata about each station (one row per `(source, site_id)`), joined to the observations above by `site_id`. Full-state enumeration, regenerated by `scripts/build_sites_seed.py` from the NRCS AWDB station service.

| Column | Type | Description |
| --- | --- | --- |
| `source` | string | `nrcs_snotel` · `nrcs_snowcourse`. |
| `site_id` | string | AWDB station triplet (e.g. `303:CO:SNTL`) — matches the output `site_id`. |
| `station_id` | string | Numeric AWDB station id. |
| `site_name` | string | Station name. |
| `basin` | string | Colorado major-river basin (derived from `huc`). |
| `network` | string | `SNTL` (SNOTEL, automated daily) · `SNOW` (snow course, manual semimonthly). |
| `huc` | string | Hydrologic unit code. |
| `elevation_ft` | float | Station elevation, feet. |
| `latitude` / `longitude` | float | Decimal degrees. |
| `county` | string | Colorado county. |
| `begin_date` / `end_date` | date | Station period of record. |
| `notes` | string | Provenance note. |
