# Survey notes — well-permits (checked 2026-12-09)

What the sources actually return, established with light live probing (every probe named its columns, so no personal fields were fetched).

## DWR REST `wellpermits/wellpermit`

- **A filter is required:** `receipt`, `division`, `waterDistrict`, `county`, `designatedBasinName`, `managementDistrictName` or `modified`. An unfiltered query returns HTTP 400.
- **`fields=` works:** `fields=receipt,permit,latitude` returns only those keys. The pipeline sends the full person-free list (`sources.WELLPERMIT_FIELDS`).
- **Paging:** `pageSize` (up to 50,000) and `pageIndex`. `PageCount` is the number of pages at that page size, so `pageSize=1` makes it a row count.
- **Wildcards:** `receipt=0*` matches receipts that start with `0`. `receipt=*` alone is treated as no filter (HTTP 400).
- **Division totals (rows):** 1: 348,771 · 2: 136,620 · 3: 43,656 · 4: 25,610 · 5: 51,298 · 6: 18,122 · 7: 28,104 · total 652,181.
- **Records with no division exist on REST too.** `receipt=0001898` returns a record with `division: null` (county PARK); `0002703A` has neither division nor county. A pull by division misses them, which is why the snapshot is partitioned by the receipt's first character. Prefix counts: `0*` 345,136 · `1*` 61,309 · `2*` 4,225 · `3*` 74,672 · `4*` 3 · `5*` 37 · `6*` 11 · `7*` 4 · `8*` 73 · `9*` 156,475; `A*` returns 404 (zero records). The Socrata mirror shows only `0`–`9`, `C` (11,316) and `U` (1,624) as first characters.
- **One row per contact.** A permit appears once per owner/contact. With the contact columns left out, those rows are identical (e.g. `00000001` and `00000004` each appear twice in the fixture), and `clean` collapses them. Socrata shows the scale: 654,532 rows but 603,519 distinct receipts; receipt `10010689` has 13 rows that differ only in contact and row id.
- **Two location records per permit** are possible: `locationType` is `Well (Application/Permit)` (558,716 Socrata rows), `Well (Construction Report)` (95,353) or `Well (DWR Located)` (463).
- **Padding:** receipts are space-padded to eight characters (`"0000023 "`); the parser strips it.
- **Anonymous limits:** 1,000 calls and 600,000 rows a day per IP. The limit shows as HTTP 403 with the body `"Error: Exceeded Daily Data Limit"`, and other agents and pipelines on the same IP draw on the same allowance, so it can appear after only a few calls. 404 means zero records.

## `wellpermits/wellpermitactionhistory` (not ingested)

Requires `(division or waterDistrict or county or designatedBasinName or managementDistrictName) and actionName and min-actionDate and max-actionDate`. A full pull therefore needs the list of action names and a date-window sweep per name; it is a follow-up. It also carries `actionComment`, free text that would need review for names.

## Socrata `wumm-7awb` (DWR Well Application Permit)

- Mirror of the REST table, refreshed daily (rows updated 2026-12-08 07:56 MST). Columns are spelled differently: `div`, `wd`, `utm_x`, `coordsew_dir`, and the well's street address is `address` / `city` / `stateorprovince` / `postal_code`; `location` is a point at full precision. `co_pipeline_core.personal_info.SOCRATA_ALIASES` catches these.
- Per-division counts (`$select=div,count(*)&$group=div`): 1: 348,548 · 2: 136,562 · 3: 43,633 · 4: 25,602 · 5: 51,269 · 6: 18,115 · 7: 28,099 · no division: 2,704 · total 654,532.
- **The 2,351-row gap (#99):** Socrata total minus the REST division total = 654,532 − 652,181 = 2,351 = 2,704 rows with no division − 353 rows that REST has within divisions and Socrata lacks (records added or changed since the mirror's refresh). The no-division rows are mostly denied general-purpose applications (1,151) and geoexchange loop fields (754). Neither source is missing data the other has; REST is used because it is the source of record and can select columns.

## Socrata `4rcf-bncv` (DWR Final Permit; Ground Water Commission)

- 7,050 rows (status: Final Permit Completed 6,931 · Pending 96 · Evaluation Complete 5 · blank 18), divisions 1 and 2. Not on REST. Marked Public Domain; attributed to "DNR - Division of Water Resources".
- Location is only UTM, PLSS section/quarters, footage from section lines, and a `location` point — all dropped by the rule — so final permits are published with county, division, district, township and range only.
- `claimant` holds owner names; `comment` is free text. Neither is selected.
