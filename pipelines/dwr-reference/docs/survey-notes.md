# Survey notes — DWR reference tables and boundaries (2026-12-09)

What was confirmed live before building, so the next maintainer knows which facts are observed and which are assumed.

## REST (`https://dwr.state.co.us/Rest/GET/api/v2/`)

- The help page (`https://dwr.state.co.us/rest/get/help`) lists 15 `referencetables/*` endpoints and 4 `analysisservices/*` endpoints. All 15 reference tables and `watersourcerouteframework` answered anonymously with HTTP 200, one page each.
- Row counts: climatestationmeastype 12 · county 65 · currentinusecodes 9 · designatedbasin 8 · diversionnotusedcodes 10 · divrecobservationcodes 10 · divrectypes 6 · groundwaterpublication 19 · managementdistrict 15 · meterreadingsubmissiontypes 9 · permitactionname 11 · stationflags 148 · telemetryparams 51 · waterdistrict 78 · waterdivision 7 · watersourcerouteframework 6,923.
- `fields=` works on these endpoints (`?format=json&fields=division,waterDistrict` returns only those two keys).
- Keys checked for uniqueness on the live data: every table is unique on a single code column except `stationflags` (`dataSource, flagColumn, flag`), `divrecobservationcodes` (`U` appears twice, for 1850–2010 and 2011–; key `obsCode, startIyr`) and `watersourcerouteframework` (`gnisId, waterDistrict`: 6,601 streams, 6,923 stream-district rows).
- `watersourcerouteframework`: 299 rows have no parent (`tributaryToLevel` 0); every other `TributaryToGnisId` is itself a `gnisId` in the table; every `(division, waterDistrict)` is in `waterdistrict`.
- `analysisservices/callanalysisbygnisid`, `callanalysisbywdid` and `watersourcerouteanalysis` are per-location queries, not tables; they belong with the calls pipeline (#96).

## Boundaries

- The CDSS page `https://cdss.colorado.gov/gis-data/gis-data-by-category` lists, under *Boundaries*: Division Boundaries (`DIV3CO.zip`, last updated 2/1/2010), District Boundaries (`Water_Districts.zip`, 3/30/2016), Major River Basins, Basin Roundtables, Groundwater Management Districts (`Groundwater_Management_Districts.zip`, 9/1/1996), Designated Basins (`Designated_Basins.zip`, 9/1/1996) and Produced Water Non-Tributary Boundaries. The page returned 403 to a plain scripted User-Agent and 200 to a browser-style one.
- Its download links are `https://dnrftp.state.co.us/?u=anonymous&p=anonymous&path=/CDSS/GIS/<file>` (a CrushFTP web interface). The direct path `https://dnrftp.state.co.us/CDSS/GIS/<file>` returns the zip (HTTP 200, `application/binary`) with no login; the pipeline uses that.
- The 2015 Socrata entries named in the issue (`82ke-q8t2`, `dhve-zz27`, `s3nm-59qf`, `3c65-28aq`) link to `cdss.state.co.us`, which no longer resolves.
- All four shapefiles declare NAD 1983 UTM Zone 13N. Attribute counts: 7 divisions, 78 districts, 8 designated basins, 13 groundwater management districts.
- Reconciliation with REST: divisions and districts match exactly (including the division of every district); designated basins match by name once punctuation is ignored; management districts differ (REST `UPPER CROW CREEK` has no polygon; `UPPER BIG SANDY`/`Big Sandy` and `UPPER BLACK SQUIRREL`/`Upper Black Squirrel Creek` differ in name).
- The Major River Basin, Basin Roundtable and Produced Water layers, and the stream-network geodatabase (`Source_Water_Route_Framework.zip`), were not in the issue's scope and are not pulled.

## Sibling seeds

- Climate stations: 37 of 40 stations carry a `(division, water_district)` that resolves; 2 are blank and 1 is `0`/`0` (no assigned district).
- Reservoirs: every DWR row whose `basin` is numeric resolves as a water district; WDID-style ids (`0203358B`) agree with that district.
- Every county name in the four sibling seeds resolves (upper-cased) against `county`.
