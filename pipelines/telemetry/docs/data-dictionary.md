# Data dictionary — telemetry

One CSV per table in `data/processed/`. Text is UTF-8; blank = missing. Column names are DWR's own (REST API v2, `telemetrystations/*`), with one rename: `latdecdeg`/`longdecdeg` → `latitude`/`longitude`. Identifiers (`abbrev`, `wdid`, `gnisId`, `usgsStationId`) are text with leading zeros; read them as strings. `clean.read_table(name)` reads a table back with these types. Parameter codes are stripped of DWR's stray whitespace (`"STORAGE "` → `STORAGE`); a blank code is written `(none)`.

## Units and definitions (read this first)

A **series** is one station (`abbrev`) x one **parameter** code. DWR's reference list of codes (`telemetryparams`, vendored in [`dwr-reference`](../../dwr-reference/) and read through `co_pipeline_core.reference.load("telemetryparams")`) carries only the code: no unit, no description. Units therefore come from the series itself: `series.parameterUnit` from the inventory and `telemetry_daily.measUnit` on each value. The same code can carry different units at different stations (19 codes on 2026-12-09), and 55 codes are not in DWR's list at all (`parameters.in_reference` = False). The common codes:

| code | what it measures | units DWR reports (series, 2026-12-09) |
|---|---|---|
| `DISCHRG` (`DISCHRG1`…`4`, `Q_LRN`, `TOT_Q`) | Discharge (flow); numbered codes are separate channels or gages at one station | cfs (one `DISCHRG` series says ft) |
| `GAGE_HT` (`GAGE_HT1`…, `GH1`) | Gage height (water surface stage above the gage datum) | ft |
| `WLEVEL`, `WL` | Groundwater level at a monitoring well | ft |
| `STORAGE`, `ELEV` | Reservoir content and water surface elevation (where reservoir-storage does not carry the reservoir) | ACFT, ft |
| `PRECIP`, `PRECIP_T`, `RAIN` | Precipitation (`PRECIP_T` is a running total) | `PRECIP` in (3 say ft); `PRECIP_T` ft, in or deg; `RAIN` blank |
| `AIRTEMP`, `WATTEMP` | Air and water temperature | degF or blank |
| `HUMID`, `WSPD`/`WND_SPD`, `WDIR`/`WND_DIR`, `SOLAR`, `BAR_P`, `EVAP` | Weather: relative humidity, wind speed and direction, solar radiation, barometric pressure, evaporation | %, mph, deg, w/m^2, kPa, in |
| `COND`, `DO`, `DO_SAT`, `PH`, `TURBID`, `TDS` | Water quality: specific conductance, dissolved oxygen, oxygen saturation, pH, turbidity, total dissolved solids | uS/cm or blank, mg/L, mg/L, pH or blank, NTU, blank |
| `BATTERY`, `RSSI`, `PANLTEMP` | Station health (battery voltage, radio signal strength, logger panel temperature) | V, deg or % (as published), blank |

Those descriptions are DWR's conventional meanings, not a definition DWR publishes per code; check `parameterUnit` before using a series.

## `stations` (from `telemetrystationdatatypes`, one row per station)

| column | type | meaning |
|---|---|---|
| `abbrev` | text | DWR station abbreviation (key) |
| `stationName` | text | Station name; **blank on well-type stations** (#93) |
| `stationType` | text | `Stream Gage`, `Diversion Structure`, `Storage Structure`, `Groundwater Level` … |
| `structureType` | text | The structure's type (`Ditch`, `Pipeline`, `Reservoir`, `Well` …); a well or blank marks a well-type station |
| `dataSourceAbbrev` | text | Who operates the station (`DWR`, `USGS`, `BOR`, `NCWCD` …) |
| `wdid` | text | DWR structure ID, joins to the structures pipeline (some stations list two, comma-separated) |
| `usgsStationId` | text | USGS site number, where the station is also a USGS gage |
| `division`, `divisionName` | int, text | Water division and its name (`co_pipeline_core.reference`) |
| `waterDistrict`, `waterDistrictName` | int, text | Water district and its name |
| `county`, `waterSource`, `gnisId`, `streamMile` | text, text, text, float | Location descriptors as DWR lists them |
| `latitude`, `longitude` | float | WGS84 decimal degrees; **rounded to 0.01° on well-type stations** |
| `coord_precision_deg` | float | 0.01 where the coordinates were rounded, blank otherwise |
| `locationAccuracy`, `thirdParty`, `modified` | text | As published |

## `series` (one row per station x parameter)

| column | type | meaning |
|---|---|---|
| `abbrev`, `parameter` | text | Key |
| `parameterUnit` | text | The unit DWR reports for this series |
| `parameterPorStart`, `parameterPorEnd` | date | Period of record (YYYY-MM-DD) |
| `stationType`, `dataSourceAbbrev` | text | From the station |
| `scope` | text | `in` (daily values published here), `out:streamflow`, `out:reservoir-storage`, `out:rise`, `out:blank-parameter`, or `new` (not in the committed seed yet: regenerate it) |
| `scope_basis` | text | Why |

## `parameters` (one row per code)

| column | type | meaning |
|---|---|---|
| `parameter` | text | Key |
| `in_reference` | bool | The code is in DWR's `telemetryparams` list |
| `units` | text | Every unit the code is reported in, ` \| `-separated |
| `series`, `series_in_scope`, `stations` | int | How many series (all, in scope) and stations carry it |
| `station_types` | text | The station types that carry it |

## `telemetry_daily` (from `telemetrytimeseriesday`, in-scope series only)

| column | type | meaning |
|---|---|---|
| `abbrev`, `parameter`, `measDate` | text, text, date | Key |
| `measValue` | float | The daily value: the mean of the day's readings for rates and levels; DWR's daily aggregate for accumulations |
| `measUnit` | text | Unit of `measValue` |
| `flagA`, `flagB` | text | DWR data flags (defined in `dwr-reference`'s `stationflags`, `dataSource` DWR): estimates, edits, ice, equipment problems |
| `measCount` | int | Readings behind the value (96 = a full day of 15-minute data) |
| `modified` | text | When DWR last changed the value |

## `telemetry_hourly/wy<YYYY>.csv` (from `telemetrytimeserieshour`, `--hourly`, in-scope series only, #153)

One file per complete water year (October 1 to September 30, named for the year it ends). If a year would pass Dataverse's 2.5 GiB per-file limit, it is written as one file per DWR division instead (`wy<YYYY>-div<D>.csv`). Rows are ordered by division, parameter and station batch, then by `abbrev`, `parameter` and `measDate` within each batch. `telemetry_hourly/provenance.csv` lists every raw page behind the published years.

| column | type | meaning |
|---|---|---|
| `abbrev`, `parameter`, `measDate` | text, text, text | Key. `measDate` is the hour as DWR publishes it, `YYYY-MM-DD HH:MM` in local (Mountain) time; DWR does not say whether the hour is labeled by its start or its end |
| `measValue` | float | DWR's hourly aggregate of the hour's readings |
| `measUnit` | text | Unit of `measValue` |
| `flagA`, `flagB` | text | DWR data flags, as in `telemetry_daily` |
| `measCount` | int | Readings behind the value (4 = a full hour of 15-minute data) |
| `modified` | text | When DWR last changed the value |

The 15-minute raw values (`telemetrytimeseriesraw`) are not pulled (maintainer decision, #153).

## Archive tables (`--archive`)

- **`discharge_measurements`** (`telemetrydischargemeasurement`): field measurements DWR hydrographers make to check a gage's rating. `discharge` (cfs), `gageHeight` (ft), `gageHeightChange`, `shiftAdjustment` (the rating shift the measurement implies, ft), `percentDifference` (from the rating), `meanVelocity` (ft/s), `sectionArea` (ft²), `channelWidth` (ft), `measDuration` (h), `measMethod`, `measSections`, `meterNo`. `measMadeBy` (staff initials) and `measRemarks` (free text) are never requested. No key: `measNo` is often blank or repeated.
- **`rating_tables`** (`telemetryratingtable`): stage-discharge ratings, `X` = gage height (ft), `Y` = discharge (cfs), `point` = order within the table. `ratingTableName` is often blank in DWR's response; such points cannot be assigned to a station and are kept as published.
- **`shift_curves`** (`telemetryshiftcurve`): `X` = gage height (ft), `Y` = shift (ft), `point` = order within the curve.

## `data/lookups/series.csv` (the committed seed)

Built by `scripts/build_series_seed.py` from `telemetrystationdatatypes` (one call) and the two sibling seeds (`pipelines/reservoir-storage/data/lookups/reservoirs.csv`, `pipelines/streamflow/data/lookups/sites.csv`). Columns: `abbrev`, `parameter`, `parameterUnit`, `stationType`, `structureType`, `dataSourceAbbrev`, `division`, `waterDistrict`, `wdid`, `parameterPorStart`, `scope`, `scope_basis` (no station names). `manifest.csv` records the source URL, retrieval time, row count and the sha256 of the raw page, the CSV and both sibling seeds.

## `provenance.csv`

The shared per-extract columns (`co_pipeline_core.provenance`), one row per saved page: `source` = `<endpoint>/<request>`, `vintage` = the page number. `data/original/manifest.json` adds each page's rows, bytes and the exact `fields=` list.

## State of Colorado data disclaimer

The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require this disclaimer, verbatim, on anything that redistributes the data:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
