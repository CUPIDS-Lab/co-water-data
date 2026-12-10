# Colorado climate stations (daily)

A tidy, documented, reproducible dataset of **Colorado daily climate-station observations** — temperature (max / mean / min), precipitation, snowfall / snow depth / snow water equivalent, pan evaporation, solar radiation, vapor pressure, and wind run — liberated from the **CO DWR / CDSS** Climate Station Time Series (day) API into a single long-format CSV. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#44](https://github.com/CUPIDS-Lab/co-water-data/issues/44). Stamped out from the sibling [`streamflow`](../streamflow/) pipeline (#10): same architecture, different domain — one API serving many networks and **twelve** measures rather than two sources and one variable.

Acronyms and specialist terms (DWR, CDSS, NOAA, GHCN, CoCoRaHS, CoAgMet, NCWCD, SNOTEL, …) are spelled out in the repo [glossary](../../docs/reference/GLOSSARY.md).

| source | site_id | site_name | datetime | variable | value | unit | qa_flag |
|---|---|---|---|---|---|---|---|
| cdss_climate | 3 | BUCKHORN MTN 1 E | 2024-06-01 | precip_in | 0.00 | in | C:0 D:1700 |
| cdss_climate | 1886 | CENTER, CSU SLV EXPT STA | 2024-06-01 | solar_rad_mj_m2 | 27.45 | mJ/m^2 | |
| cdss_climate | 1886 | CENTER, CSU SLV EXPT STA | 2024-01-09 | temp_min_f | -6.74 | degF | |

*(illustrative rows; run the pipeline for live values. Note the three different units — harmonization is **per concept**, not global.)*

## What's in it

Daily observations across **twelve measurement types** for a curated, **active** cross-section of Colorado climate stations — eight from each of the five observing networks the CDSS climate API federates (**NOAA** COOP/GHCN, **CoCoRaHS** citizen observers, **NRCS**/SNOTEL, **CoAgMet** agricultural mesonet, **NCWCD** Northern Water) — each pulled for its **full period of record**.

| measType | variable | unit |
|---|---|---|
| MaxTemp / MeanTemp / MinTemp | `temp_max_f` / `temp_mean_f` / `temp_min_f` | degF |
| Precip | `precip_in` | in |
| Snow / SnowDepth / SnowSWE | `snowfall_in` / `snow_depth_in` / `swe_in` | in |
| Evap | `evap_in` | in |
| Solar | `solar_rad_mj_m2` | mJ/m^2 |
| VP | `vapor_pressure_kpa` | kPa |
| Wind | `wind_run_km` | KM (wind run/day) |
| FrostDate | `frost_date` | *(unconfirmed — see caveats)* |

The committed seed (`data/lookups/stations.csv`) is a **40-station** cross-section (`build_stations_seed.py`). It is **expandable to "all active CO climate stations"** — `python scripts/build_stations_seed.py --all` — a station-filter change, not a refactor. The CDSS catalog holds **12,704 records → 4,962 distinct stations** (multiple period-of-record segments per `stationNum`).

### ⚠️ The caveats to read first

- **Many networks, one schema.** The same measType from NOAA COOP, CoCoRaHS, CoAgMet, and SNOTEL is **not** instrument-, siting-, or QA-equivalent. Each station's `network` is in `stations.csv`; stratify by it before comparing. Manual COOP/CoCoRaHS days are observer-clock days (not midnight-aligned); temps carry time-of-observation bias; precip gauges undercatch snow.
- **`SnowSWE` overlaps snowpack issue [#11](https://github.com/CUPIDS-Lab/co-water-data/issues/11).** SWE here is chiefly NRCS/**SNOTEL** — the same physical sites #11 pulls from the NRCS AWDB API. Every CDSS station with `network = NRCS` is listed in [`data/lookups/snotel_crosswalk.csv`](data/lookups/snotel_crosswalk.csv) with its AWDB station triplet; do not treat the two as independent. (The climate analogue of DWR re-serving USGS in the streamflow pipeline.) See *Which SWE series to use* below.
- **Units differ by measure** (degF / in / mJ/m^2 / kPa / KM) — harmonize per concept. `wind_run_km` is **wind run** (km/day), not speed; `solar_rad_mj_m2` is a **daily total** (MJ/m²/day), not a flux; `evap_in` is **pan** evaporation (apply a pan coefficient for open water).

- **Flags are GHCN-Daily's, and only some survive.** `qa_flag` holds `flagA`–`flagD` as position-tagged tokens (`A:T C:N`). Rows CDSS gets from NOAA carry GHCN-Daily's measurement, quality and source flags and observation time in those four positions; CoAgMet, NCWCD and NRCS rows carry none. CDSS drops some GHCN-Daily flags, so an empty flag does not mean the value passed NOAA's checks. Decode with [`data/lookups/qa_flags.csv`](data/lookups/qa_flags.csv) (`climate_stations.qaflags.decode`).

Full caveats per measure: [`data/lookups/concepts.yaml`](data/lookups/concepts.yaml).

## Movement context

This follows the civic data-liberation tradition (Sunlight → PDF Liberation → PUDL → BoulderPublicData): immutable originals, a per-source parser, a harmonized canonical schema with documented caveats, and reconciliation against truth. Open data ≠ information justice — see the *out-of-scope uses* note in `AGENTS.md`.

## How to run

```bash
cd pipelines/climate-stations
uv sync                      # create the pinned environment
uv run pytest                # verify the scaffold (offline, no network)
uv run jupyter lab           # then run notebooks/climate-stations-pipeline.ipynb top to bottom
```

The pipeline runs four stages (retrieve → audit → cleanup → publish). The headless twin:

```bash
# Sample: a few stations, water-relevant measures, full history each (fast)
uv run python -m climate_stations.pipeline --mode live --fresh \
    --sites 3,1886,10419 --meas-types Precip,SnowSWE,MaxTemp

# Full curated seed: all 40 stations × all 12 measTypes, full POR (larger/slower)
uv run python -m climate_stations.pipeline --mode live --fresh

# Offline smoke test (no network; seeds one station from a fixture)
uv run python -m climate_stations.pipeline --mode demo --fresh
```

`--sites` is the sampling hook (comma-separated `site_id` = CDSS `stationNum`); `--meas-types` restricts the measTypes pulled. A **CDSS API key is required in practice** — anonymous daily/row limits took effect 2025-12-10 (a keyless pull returns `"Error: Exceeded Daily Data Limit"`). Put `{"CDSS_API_KEY": "..."}` in a git-ignored `dwr_api.json` at the pipeline root, or set `$CDSS_API_KEY`. When the daily limit is spent mid-run (`403 "Exceeded Daily Data Limit"` or `"Exceeded Call Limit"`), the fetch stops asking after three throttled requests in a row (`CLIMATE_MAX_THROTTLED`), records the skipped (station, measType) pairs in `data/audit/fetch_errors.json`, finishes with what it has and reports the gap in `summary-latest.md`; `--no-fresh` resumes later without re-downloading saved files. The CLI exits non-zero on a regression (1 zero rows · 2 reconcile mismatch · 3 empty retrieval · 4 partial retrieval: requests skipped after the daily limit).

## How to load (consumers)

```python
import pandas as pd
df = pd.read_csv("data/processed/climate-stations.csv", parse_dates=["datetime"],
                 dtype={"site_id": str})
# one measure, wide over stations:
swe = df[df.variable == "swe_in"].pivot_table(index="datetime", columns="site_id", values="value")
# join the station dimension (network, DWR division / district names, lat/lon, POR):
stations = pd.read_csv("data/processed/stations.csv", dtype={"site_id": str})
df = df.merge(stations[["site_id", "network", "division_name", "water_district_name",
                        "latitude", "longitude"]], on="site_id", how="left")
```

## Archive & DOI (Dataverse)

The processed dataset, the pipeline code, and the docs can be deposited to
**Harvard Dataverse** for a citable DOI. The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md)
(`dataset.json` + `deposit-dataverse.sh` / `deposit_dataverse.py`, added in #53); it keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`. The monthly refresh validates it with
`DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`.

## License

- **Code:** MIT.
- **Data:** Colorado DWR/CDSS climate data are public "as-is" under the State of Colorado's Terms of Service (no warranty); the harmonized dataset is released CC-BY-4.0. Per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## Which SWE series to use (SNOTEL and snow courses)

All 250 CDSS climate stations from the NRCS network are NRCS SNOTEL sites or snow courses that the [snowpack pipeline](../snowpack/) pulls directly from the NRCS AWDB API. [`data/lookups/snotel_crosswalk.csv`](data/lookups/snotel_crosswalk.csv) maps each CDSS `site_id` to its AWDB `awdb_triplet` (115 SNOTEL, 135 snow courses; 194 of the snowpack seed's 199 stations appear). It is regenerated by [`scripts/build_snotel_crosswalk.py`](scripts/build_snotel_crosswalk.py); the matching rules and distance thresholds are in [`src/climate_stations/crosswalk.py`](src/climate_stations/crosswalk.py) and the data dictionary.

**For SWE and snow depth at any crosswalked site, use the snowpack pipeline's series** (`snowpack.csv`, `site_id = awdb_triplet`). Use the CDSS `swe_in`/`snow_depth_in` only where it adds something the snowpack series lacks, and never as an independent second measurement. Why:

- **Same measurement, shifted a day for SNOTEL.** CDSS `SnowSWE` for a SNOTEL site on date *d* equals AWDB `WTEQ` on *d − 1* (checked 2026-12-09: Apishapa, 150 of 150 days in Jan–May 2025; Beartown, 723 of 731 days from June 2024 to June 2026; the other 8 are June 2026 days that AWDB later revised from 0.1 in to 0.0 in while the CDSS copy kept 0.1). On the same date the two agree only about 50–70% of the time. Snow courses match on the survey date (Antero, 7 of 7). Shift the CDSS SNOTEL date back one day before comparing.
- **AWDB is the source of record.** It carries the NRCS quality flags (`qa_flag`, including provisional `P`), the full period of record (SNOTEL since about 1980, snow courses to 1936), and NRCS revisions. The CDSS copy of a SNOTEL often covers only recent years (Beartown: June 2024 on) and carries no flags.
- **Where CDSS still helps:** stations with `in_snowpack_seed = False` are discontinued in AWDB and so absent from the active snowpack seed; pull them with the snowpack seed builder's `--all` flag rather than from CDSS when you can.

## Cross-check against NOAA GHCN-Daily

Most NOAA, CoCoRaHS and SNOTEL rows in CDSS are copies of NOAA's GHCN-Daily archive. [`scripts/ghcn_crosscheck.py`](scripts/ghcn_crosscheck.py) fetches the same stations from the NCEI Access Data Service (public, no key; cached under `data/original/ghcn/`) and runs `audit.reconcile_ghcn`, which reports day-by-day value and flag agreement per series, plus agreement with the CDSS date moved back one day. Run it after a live pull:

```bash
uv run python scripts/ghcn_crosscheck.py --start 2016-01-01   # → data/audit/reconcile-ghcn.json + ghcn-crosscheck-<date>.md
```

The first run (2026-12-09, 22 stations; [`docs/audits/qa/2026-12-09-climate-ghcn-crosscheck.md`](../../docs/audits/qa/2026-12-09-climate-ghcn-crosscheck.md)) found precipitation copied intact (100% of 36,142 NOAA/CoCoRaHS days; 99.97% for SNOTEL), SNOTEL SWE shifted one day (99–100% agreement only after the shift), SNOTEL maximum temperature off from current GHCN-Daily by whole degrees on about half of days, and GHCN-Daily flags only partly carried. It checks the copy, not the instrument: where both agree, they are one report. CoAgMet, NCWCD and snow courses are not in GHCN-Daily.

## Not in this build (tracked in issues)

- **Datasette publication** — declared in `pyproject.toml [publish]`; no pipeline serves a Datasette instance yet ([#89](https://github.com/CUPIDS-Lab/co-water-data/issues/89)).
