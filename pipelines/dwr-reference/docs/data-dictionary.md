# Data dictionary — dwr-reference

One CSV per table in `data/lookups/` (committed) and `data/processed/` (each run). Grain: one row per code (or per stream per district). Text is UTF-8; blank = missing. Line breaks inside a text value (DWR sends Windows `\r\n` in some descriptions) are normalized to `\n`; nothing else in a value is changed. REST columns keep DWR's field names verbatim, including the API's capital `T` in `TributaryToGnisId`. Read every table with `co_pipeline_core.reference.load(name)`, which types integer codes as nullable integers and keeps identifiers as text.

## Provenance: `manifest.csv`

| column | meaning |
|---|---|
| `table` | Output table name (the CSV stem) |
| `source` | `dwr_rest` (DWR REST API v2) or `dwr_gis` (CDSS zipped shapefile on the DNR file server) |
| `source_url` | The exact request, including `fields=` and `pageSize=` |
| `retrieved_at` | UTC time of the download (ISO 8601) |
| `rows` | Rows in the table |
| `raw_file` | Path of the saved response under `data/original/` (git-ignored) |
| `raw_bytes`, `raw_sha256` | Size and sha256 of that response. For the zips this is the archive checksum to verify a re-download against. A REST response embeds its own `ResultDateTime`, so its checksum changes on every pull. |
| `csv_sha256` | sha256 of the committed CSV (a test fails if the CSV is edited by hand) |
| `crs` | Coordinate reference system the shapefile declares (`.prj`); blank for REST |
| `source_last_updated` | The "Last Updated" date the CDSS GIS page shows for the layer |

`data/processed/provenance.csv` carries the shared per-extract columns (`co_pipeline_core.provenance`), one row per table with `source` = the table name.

## REST tables

| table | column | type | meaning |
|---|---|---|---|
| `waterdivision` | `division` | int | Water division number, 1–7 |
| | `divisionName` | text | Division name (`South Platte`, `Arkansas`, `Rio Grande`, `Gunnison`, `Colorado`, `Yampa/White`, `San Juan/Dolores`) |
| `waterdistrict` | `division` | int | Division the district belongs to |
| | `waterDistrict` | int | Water district number (1–80; 74 and 75 are not used). The first two digits of a WDID. |
| | `waterDistrictName` | text | District name |
| `county` | `county` | text | County name in upper case, as DWR records it, plus `UNKNOWN`. DWR publishes no county code. |
| `designatedbasin` | `designatedBasinName` | text | Designated groundwater basin name |
| `managementdistrict` | `managementDistrictName` | text | Groundwater management district name, plus `UNKNOWN` |
| `stationflags` | `dataSource` | text | Agency whose flag convention applies (`DWR`, `USGS`, `NOAA`, `NRCS`, `SCS`, `UNKNOWN`) |
| | `flagColumn` | text | Which flag column of a time series (`A`–`D`, i.e. `flagA`…`flagD`) |
| | `flag` | text | Flag value |
| | `description` | text | What the flag means |
| `telemetryparams` | `parameter` | text | Telemetry parameter code (`DISCHRG`, `STORAGE`, `GAGE_HT`, …) |
| `climatestationmeastype` | `measType` | text | Climate measurement type (`Precip`, `MaxTemp`, `SnowSWE`, …) |
| `divrectypes` | `divRecType`, `divRecTypeLong` | text | Diversion-record type code and its name |
| `divrecobservationcodes` | `obsCode` | text | Observation code on a diversion record |
| | `startIyr`, `endIyr` | int | First and last year the meaning applies (`endIyr` blank = still in force). `U` has two rows. |
| | `obsCodeLong`, `obsDescr` | text | Name and description |
| `diversionnotusedcodes` | `notUsedCode`, `notUsedCodeDescr` | text | Reason a structure did not divert |
| `currentinusecodes` | `ciuCode`, `ciuCodeLong` | text | Structure "currently in use" status |
| `permitactionname` | `actionName`, `actionDescr` | text | Well-permit action and description |
| `meterreadingsubmissiontypes` | `submissionType` | text | How a meter reading was submitted |
| `groundwaterpublication` | `publicationName` | text | Groundwater publication series |

## `stream_network` (from `analysisservices/watersourcerouteframework`)

| column | type | meaning |
|---|---|---|
| `division`, `waterDistrict` | int | Where this reach is administered. A stream crossing districts has one row per district. |
| `gnisId` | text (8 digits) | USGS Geographic Names Information System id of the stream |
| `gnisName` | text | Stream name |
| `streamLength` | number (miles) | Length of the stream |
| `tributaryToLevel` | int | Order in the network: 0 = a mainstem that leaves Colorado, 1 = tributary to a mainstem, and so on (up to 8) |
| `TributaryToGnisId` | text | `gnisId` of the stream it joins; blank at level 0 |
| `tribGnisName` | text | Name of that stream |
| `tributaryToStreamMile` | number (miles) | Stream mile on the parent where this stream joins it |

Integrity (checked every run, gating): every `TributaryToGnisId` is itself a `gnisId` in the table, and every `(division, waterDistrict)` is in `waterdistrict`.

## Boundary attribute tables (from the CDSS shapefiles)

DBF fields are renamed to the REST vocabulary; geometry-derived measures (perimeter, area, length) are dropped because they depend on the projection and the geometry stays in the archived zip.

| table | column | DBF field | type | meaning |
|---|---|---|---|---|
| `boundary_water_divisions` | `division` | `DIV` | int | Division number |
| | `divisionName` | `BASIN` | text | Division name (shapefile spelling: `Yampa`, not `Yampa/White`) |
| `boundary_water_districts` | `waterDistrict` | `DISTRICT` | int | District number |
| | `division` | `DIVISION` | int | Division |
| | `basin` | `BASIN` | text | Basin name |
| | `waterDistrictName` | `NAME` | text | District name (shapefile spelling) |
| `boundary_designated_basins` | `designatedBasinId` | `DB` | int | Basin number |
| | `designatedBasinName` | `DB_NAME` | text | Basin name |
| | `formationDate`, `amendedDate` | `FORMATION_`, `AMENDED_DA` | date | When the Ground Water Commission formed / last amended the basin |
| `boundary_management_districts` | `managementDistrictId` | `MDID` | int | District number |
| | `managementDistrictName` | `MD_NAME` | text | District name |
| | `basinDistrictNo` | `BMNDS_NO` | text | `<designated basin>-<district>` (e.g. `1-5`) |
| | `formationDate`, `amendedDate` | `FORMATION_`, `AMENDED_DA` | date | Formation / last amendment |

## Known issues

- Groundwater management districts: 13 polygons (1996) vs 14 names in REST; `UPPER CROW CREEK` has no polygon and two names differ. See the README caveats.
- Climate-station seeds use `water_district` = 0 or blank for a station with no assigned district; those rows do not join, by design.
- `county` has no FIPS code; join on the upper-cased name.

## State of Colorado data disclaimer

The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require this disclaimer, verbatim, on anything that redistributes the data:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
