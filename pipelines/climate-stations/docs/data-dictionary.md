# Data dictionary — Colorado climate stations (daily)

Two tables: the **observations** deliverable (`data/processed/climate-stations.csv`, tidy long) and the **stations** dimension. Join on `site_id`. The committed seed `data/lookups/stations.csv` is the station list the pipeline pulls; the published dimension `data/processed/stations.csv` is the same rows plus the DWR division and district names (#122).

## `climate-stations.csv` — observations (grain: one row per `source` × `site_id` × `datetime` × `variable`)

| column | type | description |
|---|---|---|
| `source` | str | Registry slug — always `cdss_climate`. |
| `vintage` | str | Extract snapshot id (`current`); join key to `provenance.csv`. |
| `site_id` | str | CDSS `stationNum` (stable integer id, as string). Join key to `stations.csv`. |
| `site_name` | str | Human-readable station name. |
| `datetime` | date | Observation date (local calendar date; day grain). |
| `variable` | str | One of the 12 measures below. |
| `value` | float | The measurement (nullable; sentinels/impossible negatives → NA). |
| `unit` | str | Per-variable unit (`degF` / `in` / `mJ/m^2` / `kPa` / `KM`); null for `frost_date`. |
| `qa_flag` | str | CDSS `flagA..flagD` as position-tagged tokens, e.g. `A:T C:N D:0700` (nullable). Decode with `qa_flags.csv` (below). Before #81 the tokens were untagged (`T N 0700`). |
| `concept` | str | Cross-source concept key (see `data/lookups/concepts.yaml`). |

### Controlled vocabulary for `variable`

| variable | unit | measType | notes |
|---|---|---|---|
| `temp_max_f` | degF | MaxTemp | **negatives valid** (not nulled) |
| `temp_mean_f` | degF | MeanTemp | definition varies by network ((max+min)/2 vs integrated) |
| `temp_min_f` | degF | MinTemp | **negatives valid** |
| `precip_in` | in | Precip | 0.0 is a real dry day (not missing); trace often coded |
| `snowfall_in` | in | Snow | new snow over the obs-day |
| `snow_depth_in` | in | SnowDepth | depth on ground (≠ SWE) |
| `swe_in` | in | SnowSWE | ⚠️ re-serves NRCS SNOTEL / snow courses (#11); see `snotel_crosswalk.csv` below |
| `evap_in` | in | Evap | **pan** evaporation (apply pan coefficient) |
| `solar_rad_mj_m2` | mJ/m^2 | Solar | daily **total** (not a flux) |
| `vapor_pressure_kpa` | kPa | VP | actual VP (not VPD) |
| `wind_run_km` | KM | Wind | wind **run** km/day (not speed) |
| `frost_date` | — | FrostDate | ⚠️ semantics unconfirmed; passed through raw |

## `stations.csv` — station dimension (grain: one row per `site_id`)

`data/processed/stations.csv` is written by `clean.run` (and so by every pipeline run) from the committed seed, with the two name columns inserted after `water_district`. The seed itself (`data/lookups/stations.csv`) has every column below except the two names.

| column | type | description |
|---|---|---|
| `source` | str | `cdss_climate`. |
| `site_id` | str | CDSS `stationNum`. |
| `site_name` | str | Station name (HTML-cleaned). |
| `network` | str | Observing network / `dataSource`: NOAA · CoCoRaHS · NRCS · CoAgMet · NCWCD. |
| `site_id_network` | str | Network-native id (GHCN `siteId`). For NRCS stations, resolved to an AWDB triplet by `snotel_crosswalk.csv`. |
| `division` | int | CO water division (1–7). |
| `water_district` | int | CO water district. |
| `division_name` | str | **Published table only.** DWR's name for `division` (`divisionName` in the shared reference table `waterdivision`, read through `co_pipeline_core.reference`, #122): South Platte, Arkansas, Rio Grande, Gunnison, Colorado, Yampa/White, San Juan/Dolores. Blank when `division` is blank or `0`. |
| `water_district_name` | str | **Published table only.** DWR's name for `water_district` (`waterDistrictName` in the reference table `waterdistrict`; district numbers are unique statewide). Blank when `water_district` is blank or `0` (2 of 40 stations on 2026-12-09: one with no codes, one coded `0`). |
| `county` | str | County. |
| `latitude`,`longitude` | float | Decimal degrees (WGS84). |
| `start_date`,`end_date` | date | Period of record (widest across catalog segments). |
| `notes` | str | Free text. |

## Provenance, license, missingness

- **Provenance:** `data/processed/provenance.csv`, one row per `(source, vintage)` — `source_url`, `retrieved_at`, `sha256` of the immutable original in `data/original/`, parser module, extraction quality.
- **License:** CDSS **"as-is"** (Colorado DWR; no warranty/indemnification). An API key is required in practice (anonymous limits since 2025-12-10).
- **Missing vs zero:** `value` NA = missing/sentinel (`<= -999`) or an impossible negative for a non-negative measure. A genuine `0.0` (dry day, no snow) is preserved. Absence of a date for a station = not operating / not reporting (not zero).
- **Not homogenized:** raw values carry time-of-observation and sensor-change biases and are **not network-equivalent**. See `data/lookups/concepts.yaml` for the per-measure caveats.


---

## Station metadata — `data/lookups/stations.csv`

Sidecar metadata about each station (one row per `(source, site_id)`), joined to the observations above by `site_id`. Committed 40-station seed (expandable), regenerated by `scripts/build_stations_seed.py` from the CDSS climate-station catalog.

| Column | Type | Description |
| --- | --- | --- |
| `source` | string | `cdss_climate`. |
| `site_id` | string | CDSS station number — matches the output `site_id`. |
| `site_name` | string | Station name. |
| `network` | string | Federated source network (NOAA COOP/GHCN, CoCoRaHS, NRCS/SNOTEL, CoAgMet, NCWCD). |
| `site_id_network` | string | Native station id within that network. |
| `division` / `water_district` | string | CDSS administrative division / water district. |
| `county` | string | Colorado county. |
| `latitude` / `longitude` | float | Decimal degrees. |
| `start_date` / `end_date` | date | Station period of record. |
| `notes` | string | Provenance note. |

> No `elevation_ft` column yet — the committed seed predates it (the two coordinate-rich seeds carry elevation; adding it here is a tracked parity follow-up).

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## `snotel_crosswalk.csv` — CDSS NRCS stations ↔ NRCS AWDB stations (issue #80)

Grain: one row per CDSS `stationNum` whose `dataSource` is NRCS (250 rows on 2026-12-09). Regenerated by `scripts/build_snotel_crosswalk.py` from the CDSS climate-station catalog and the AWDB station lists for `*:CO:SNTL` and `*:CO:SNOW` (discontinued stations included). Never edit it by hand.

| column | type | description |
|---|---|---|
| `cdss_site_id` | str | CDSS `stationNum`; joins to this pipeline's `site_id`. |
| `cdss_site_id_network` | str | CDSS `siteId`: a snow-course code (`05L05`), a legacy SNOTEL code (`05M07S`), or a GHCN-Daily id (`USS0005M08S`). |
| `cdss_site_name` | str | CDSS station name. |
| `cdss_start_date`,`cdss_end_date` | date | CDSS catalog period of record (widest across its records). Often only recent years for SNOTEL. |
| `awdb_triplet` | str | AWDB station triplet; joins to the snowpack pipeline's `site_id`. |
| `awdb_network` | str | `SNTL` (SNOTEL) or `SNOW` (snow course). |
| `awdb_site_name` | str | AWDB station name. |
| `snowpack_source` | str | Snowpack `source` for the triplet: `nrcs_snotel` or `nrcs_snowcourse`. |
| `in_snowpack_seed` | bool | The triplet is in `pipelines/snowpack/data/lookups/sites.csv` (active stations). `False` means discontinued in AWDB. |
| `in_climate_seed` | bool | The station is in this pipeline's `stations.csv`. |
| `match_method` | str | `id` (snow-course code = AWDB station id) · `name_distance` (legacy SNOTEL code; same normalized name, within 2 km) · `name_only` (no CDSS coordinates; a unique name match) · `distance_only` (no name match; nearest SNOTEL within 0.5 km; review) · `ghcn_id` (GHCN-Daily id; see below) · `unmatched`. |
| `name_match` | bool | CDSS and AWDB names agree after normalization (case and punctuation ignored). |
| `distance_km` | float | Distance between the CDSS and AWDB coordinates; empty when CDSS has none. A check only; it never overrides an exact snow-course id (snow-course pairs differ by up to about 2.5 km because CDSS rounds coordinates). |
| `notes` | str | Review notes, e.g. for GHCN-id records and large coordinate differences. |

**GHCN-Daily ids.** Three CDSS records (`USS0005M08S` Trinchera, `USS0005M13S` South Colony, `USS0007M16S` Upper Rio Grande) use the GHCN-Daily id of a SNOTEL but cover 1936–2000, before that SNOTEL existed; their dates match the discontinued snow course with the same code, so they map to the snow course (`05M08:CO:SNOW`, …). The SNOTEL itself appears under its legacy code.

**Which series to use.** For SWE and snow depth, use the snowpack pipeline's AWDB series for the `awdb_triplet`. CDSS SNOTEL SWE on date *d* is the AWDB value for *d − 1*; snow courses match on the survey date. Details and evidence: the README section *Which SWE series to use*.

## `qa_flags.csv` — QA-flag dictionary (issue #81)

Grain: one row per `(provider, field, code)`. Regenerated by `scripts/build_qa_flags.py` from the GHCN-Daily [`readme.txt`](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt) (section III); never edit it by hand. Decode a `qa_flag` with `climate_stations.qaflags.decode(qa_flag, qaflags.load(path), provider)`.

| column | type | description |
|---|---|---|
| `provider` | str | Who supplied the row to CDSS (the row's `dataSource`): `NOAA`, `CoAgMet`, `NCWCD`, `NRCS`. |
| `field` | str | CDSS flag field, `flagA`–`flagD` (the `A`–`D` tag in `qa_flag`). Empty for providers that send no flags. |
| `flag_role` | str | What the field holds, e.g. `measurement flag (GHCN-Daily MFLAG)`. |
| `code` | str | The flag value. `HHMM` stands for any observation time in `flagD`. |
| `meaning` | str | NOAA's definition, verbatim from the readme (whitespace collapsed). |
| `source` | str | Where the definition comes from. |

**Which provider's flags apply, by network.** CDSS does not document `flagA`–`flagD`. What they hold depends on the row's provider, which is not always the station's network. Observed in CDSS samples on 2026-12-09:

| station `network` | measures sampled | row provider | flags |
|---|---|---|---|
| NOAA | Precip, MaxTemp | NOAA (GHCN-Daily) | `A` measurement, `B` quality, `C` source, `D` observation time. Source `0`/`7` = COOP, `W` = ASOS/WBAN, `N` = CoCoRaHS ids. ASOS rows often lack `D`. |
| CoCoRaHS | Precip, Snow | NOAA (GHCN-Daily) | Same positions; source is `C:N`. Matched GHCN-Daily on 100% of days at five of eight stations. |
| NRCS | SnowSWE, SnowDepth | NRCS | None. |
| NRCS | Precip, MaxTemp | NOAA (GHCN-Daily) | None carried, although GHCN-Daily marks them source `T` (SNOTEL). |
| CoAgMet | Precip, MaxTemp, Solar | CoAgMet (a few Solar rows NRCS) | None. |
| NCWCD | Precip, MaxTemp | NCWCD | None. |

**Missing flag ≠ clean value.** The GHCN cross-check found CDSS carries GHCN-Daily flags only partly: no observation time on most ASOS rows, no flags on SNOTEL rows, and none for parts of some CoCoRaHS records. To screen on NOAA's quality flags, take them from GHCN-Daily (`scripts/ghcn_crosscheck.py` caches it). The parser cannot tell which provider supplied a row (CDSS reports it per row, but the tidy schema has no column for it); since only NOAA-provided rows have ever carried flags, decode any non-empty `qa_flag` as `NOAA`.

