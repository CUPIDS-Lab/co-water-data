# Data dictionary — groundwater

Four published tables plus a provenance sidecar, all under `data/processed/`. Every row carries `source`, `snapshot_date` (UTC date of the run) and `run_id` (UTC time the clean step ran). Column names are DWR's own, so they can be looked up in the API help (<https://dwr.state.co.us/Rest/GET/Help>). Depths and elevations are in feet; dates are local calendar dates.

**Personal information.** Never fetched: `wellName`, `contact`, `section`, `q160`/`q40`/`q10`, the footage columns (`coordinatesNs`/`coordinatesEw` and directions on wells; `coordsns`/`coordsew` on log wells), `locationNumber`/`locnum`, and the picks' free-text `comment` (`GOVERNANCE.md` §Personal information in public agency records). `tests/test_personal_info.py` fails if one is added.

## `wells.csv` — water-level wells (`groundwater/waterlevels/wells`)

| Column | Meaning |
|---|---|
| `source`, `snapshot_date`, `run_id` | `dwr_gw_wells`; run stamps |
| `wellId` | DWR's unique well id (key; joins every table here) |
| `wdid` | DWR structure id, when the well is also a diversion structure |
| `receipt`, `permit` | Well-permit receipt and permit number (join to the well-permits pipeline) |
| `usgsSiteId` | USGS site id (cross-walk to USGS groundwater data) |
| `division`, `waterDistrict`, `county` | Administrative location |
| `divisionName`, `waterDistrictName` | DWR's names for `division` and `waterDistrict`, joined from the shared reference tables `waterdivision` / `waterdistrict` through `co_pipeline_core.reference` (#122). Derived; blank for a blank, `0` or unknown code |
| `designatedBasin`, `managementDistrict` | Designated ground water basin and management district, if any |
| `publicationName` | DWR basin water-level publication (network) the well belongs to, e.g. `DENVER BASIN`, `NORTHERN HIGH PLAINS`, `WEST SLOPE`; blank if none |
| `dataSource` | Primary source of the measurements (USGS, DWR, CSU, a district, or a report citation such as `USGS 2004a`) |
| `measurementBy` | Agency that measured the latest level |
| `aquifers` | Aquifer(s) the well is completed in |
| `wellDepth` | Completed depth (ft) |
| `elevation`, `elevationAccuracy` | Ground elevation (ft) and how it was determined |
| `topPerforatedCasing`, `bottomPerforatedCasing`, `baseOfGrout` | Construction depths (ft) |
| `pm`, `township`, `range` | PLSS meridian, township and range |
| `latitude`, `longitude` | Decimal degrees: **full precision** when `monitoring_network` is true, **rounded to 0.01°** otherwise |
| `locationAccuracy` | How DWR located the well (describes the source coordinate) |
| `porStart`, `porEnd`, `porCount` | First and last measurement dates and number of measurements in the full period of record |
| `measurementDate`, `waterLevelDepth`, `waterLevelElevation` | The latest measurement: date, depth to water (ft), water elevation (ft above sea level) |
| `modified` | Last time DWR modified the record |
| `moreInformation` | The well's page on DWR's site |
| `monitoring_network` | True when `publicationName` is set: the well is on a DWR published monitoring network and keeps full-precision coordinates |
| `coord_precision_deg` | `0.01` where coordinates were rounded; blank where they keep the source's precision |

## `water-levels.csv` — measurements (`groundwater/waterlevels/wellmeasurements`)

| Column | Meaning |
|---|---|
| `source`, `snapshot_date`, `run_id` | `dwr_gw_levels`; run stamps |
| `wellId` | Joins `wells.csv` |
| `measurementDate` | Date of the measurement (local) |
| `depthToWater` | Depth from the measuring point to water (ft) |
| `measuringPointAboveLandSurface` | Height of the measuring point above ground (ft) |
| `depthWaterBelowLandSurface` | Depth to water below land surface (ft); negative = above ground (flowing well) |
| `elevationOfWater` | Water elevation (ft above mean sea level) |
| `delta` | Change in water elevation from the previous measurement (ft), as DWR computes it |
| `dataSource` | Source of this measurement |
| `published` | Whether DWR published the measurement in a basin summary (`Yes`/`No`) |
| `publication` | That publication's name |
| `modified` | Last time DWR modified the measurement |

One row per `wellId` + `measurementDate` (the most recently modified when DWR returns two). After `--mode live` this holds the measurements modified in the last 720 days; after `--mode history`, the full record of the wells pulled.

## `geophysical-log-wells.csv` (`groundwater/geophysicallogs/wells`)

As `wells.csv` for the shared columns, plus: `ecmcId` (Colorado Energy and Carbon Management Commission well id, for oil and gas holes), `logType` (DWR's codes for the logs run, e.g. `,SP,R,C,`), `logDate`, `logTop` / `logBottom` (logged interval, ft), `logSwl` (static water level at logging, ft), `aquiferPicks` (aquifers identified in the log). Coordinates are always rounded to 0.01° (`coord_precision_deg = 0.01`): these are not monitoring-network wells.

## `geophysical-log-picks.csv` (`groundwater/geophysicallogs/geoplogpicks`)

`wellId` (joins `geophysical-log-wells.csv`), `aquifer`, `gLogTopDepth` / `gLogBaseDepth` (depth to the aquifer's top and base, ft), `gLogTopElev` / `gLogBaseElev` (their elevations, ft above sea level), `gLogThickness` (total sand thickness, ft), `modified`. One row per `wellId` + `aquifer`.

## `provenance.csv`

One row per saved response page: `source`, `vintage`, `source_url` (the exact request, including its `fields=` list), `retrieved_at`, `sha256`, `extraction_quality`, `extraction_notes`, `parser_module`, `source_license`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
