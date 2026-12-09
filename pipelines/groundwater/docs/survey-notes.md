# Survey notes — groundwater (checked 2026-12-09)

What the DWR REST groundwater endpoints return, established with light probing. Every probe named its columns with `fields=`, except the help pages, which list column names without data.

## `groundwater/waterlevels/wells`

- **Filter required:** `wellId`, `division`, `waterDistrict`, `county`, `designatedBasin`, `managementDistrict`, `publicationName`, `modified` or `locationSearch`.
- **23,000 wells**, 3 without coordinates. Division 1 holds 13,432; every division fits one 50,000-row page.
- **`fields=` works**, and unknown names are ignored silently (`designatedBasinName` is not a column here; it is `designatedBasin`). The parser therefore reindexes to the expected list rather than trusting the response.
- **Personal and precise-location columns in the full record:** `wellName` (often a surname), `contact` ("person(s) or entity associated with the well"), `section`, `q160`/`q40`/`q10`, `coordinatesNs`/`coordinatesEw` and directions (spelled differently from the permits' `coordsNs`), and `locationNumber` (the Bureau of Reclamation location string, which encodes the section and quarters). This PR adds the footage spellings and `locationNumber`/`locnum` to the GOVERNANCE.md rule-2 table and to `co_pipeline_core.personal_info`.
- **`measurementBy`** holds agencies only (all wells): USGS 19,514 · DWR 3,305 · Thornton 90 · CSU 71 · SPDSS 18 · CCWCD 1 · RGWCD 1. **`dataSource`** has 25 values: agencies (USGS 15,966, DWR 2,292, RGWCD 15, ...) and report citations (`USGS 2004a` 3,954, `CCWCD 2005`, `CSU 2005`, `Smith 1964`, ...). No person's name as a data subject, so both are kept.
- **`publicationName`** is set for 1,813 wells: the DWR basin water-level publications (NORTHERN HIGH PLAINS, DENVER BASIN, LOWER SOUTH PLATTE ALLUVIUM, CSU SUPPLEMENTAL NETWORK, WEST SLOPE, ...). These are the wells DWR itself publishes as monitoring networks; they are the monitoring-network exception for coordinates.

## `groundwater/waterlevels/wellmeasurements`

- **Only `wellId` or `modified` can filter it** (`division` is rejected), and **`min-modified` must be within the last two years** (`01/01/2020` → "must be within the last two years for this search").
- Rows modified since 2024-12-19: about 53,000. The response time depends on the window, not the page size: the two-year window, asked 10 or 1,000 rows at a time, often didn't return within two minutes (once, 10,000 rows of three columns came back in 31 s), while a 30-day window (`min-modified` + `max-modified`, 686 rows for November 2026) returned in 2 s. The monthly run therefore asks 25 windows of 30 days.
- Full history therefore costs one request per well: about 23,000 requests, beyond the anonymous 1,000 a day.
- `measurementDate` comes with a local offset (`1983-05-26T00:00:00-06:00`); the parser keeps the local date.

## `groundwater/geophysicallogs/wells`

- Same filters as the wells endpoint (division works). About 6,100 wells, most in divisions 1 and 2 (division 2: 934; division 7: 1). `logType` is a comma-delimited code list (`,SP,R,C,`). Location columns `coordsns`/`coordsew`, `locnum`, `section`/quarters, and `wellName`, are left out.

## `groundwater/geophysicallogs/geoplogpicks`

- Only `wellId` or `modified` (two-year limit), like measurements. 286 picks modified since 2025-01-01. Carries a free-text `comment`, not fetched.

## Anonymous limits

1,000 calls and 600,000 rows a day per IP, shared with every other process on that IP; 403 `"Error: Exceeded Daily Data Limit"` when hit. A large page (division 1 wells is 12 MB of JSON) can take minutes to arrive. A 50,000-row two-year `wellmeasurements` page did not arrive within 25 minutes.

## USGS cross-walk (USGS Water Data OGC API, checked 2026-12-09, #155)

- **DWR's `usgsSiteId`:** 20,847 of the 23,000 wells carry one. 20,832 are 15-digit USGS site numbers (20,828 distinct; four ids sit on two wells each). The other 15 are `RGDSSP01`…`RGDSSP15`, Rio Grande Decision Support System ids, not USGS sites; the cross-walk leaves them out.
- **`monitoring-locations`** accepts a comma-separated `id=USGS-…` list (200 per request keeps the URL near 4 KB), `skipGeometry=true` and a `properties=` list, so a request can leave out coordinates and the station name. 20,774 of the 20,828 ids are listed (54 are not: typos or retired sites). Site types: `GW` 20,658, `GW-TH` (test hole) 111, one each of `GW-CR`, `GW-IW`, `LA-EX`, `SB-GWD`, `SB-TSM`.
- **`field-measurements-metadata`** with `parameter_code=72019` (depth to water below land surface) gives each site's span of USGS field measurements: 20,719 sites have one. It has no row count.
- **The USGS station name of a well is a local well number** such as `NB03400429CBB1`: township, range, section and three quarter letters. It is never requested.
- **A 15-digit site number encodes the location.** Its first 13 digits are the latitude (`DDMMSS`) and longitude (`DDDMMSS`) given when the site was set up. Compared locally with DWR's full-precision coordinates (nothing written): for the 20,115 rounded (non-network) wells that carry one, the median distance is 46 m and 96.6% are within 250 m; for the 717 network wells, 65 m and 78.2%. So `usgsSiteId` in `wells.csv` locates a rounded well to well inside its 0.01° cell. The audit counts these wells. GOVERNANCE.md publishes USGS site numbers as authoritative IDs; #186 asks the maintainer to confirm that for an ID that encodes a location.
- **Spans.** Of 20,723 DWR wells whose USGS id has a 72019 record, USGS's record starts before DWR's `porStart` at 111 wells and ends after DWR's `porEnd` at 526; DWR's record runs past USGS's at 1,031 (later measurements by DWR or others).
- **Calls and time:** 210 requests (105 batches x 2 collections), 2 min 41 s with `USGS_API_KEY` and the 0.5 s pause.
- **DWR's copy of USGS measurements is complete.** A random sample of 200 rounded wells with a single USGS id and a USGS 72019 record (156 `dataSource` USGS, 43 `USGS 2004a`, 1 DWR): USGS's `field-measurements` held 2,852 measurement days and DWR's `porCount` 2,855. They matched exactly at 184 wells; USGS had more at 10 (27 days in all), DWR more at 6 (30 days). 2,859 of the 2,860 USGS values were Approved. Four USGS requests, no DWR calls.
