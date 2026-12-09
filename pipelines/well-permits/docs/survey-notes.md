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

## `wellpermits/wellpermitactionhistory` (#140, checked 2026-12-09 with a key)

- **Required filters:** `(division or waterDistrict or county or designatedBasinName or managementDistrictName) and actionName and min-actionDate and max-actionDate`. Dates as `MM/DD/YYYY`; `actionName` with `%20` for spaces. `fields=receipt,permit,actionName,actionDate` returns only those keys.
- **Action names** are the 11 rows of the reference table `permitactionname` (#94).
- **Rows per division × action name, whole record (1850 to 2026-12-31, raw):** 1,628,087 in total. By division: 1: 741,330 · 2: 399,690 · 3: 123,588 · 4: 73,321 · 5: 158,014 · 6: 49,327 · 7: 82,817. By action: Application Received 549,429 · Well Constructed 353,178 · Permit Issued 249,417 · Change in Owner Name / Mailing Address 225,876 · Pump Installed 193,436 · Well Plugged and Abandoned 45,101 · Hydrogeology Review Completed 4,611 · Well Inspected, Key Phase 3,470 · Well Inspected, Routine 3,155 · Dry Hole Constructed 221 · Amended Final Permit Issued 193. These come from 77 one-row count queries (`pageSize=1`, so `PageCount` is the row count). Five combinations return 404 (no rows). One, Division 1 "Permit Issued" over the whole range, returned **HTTP 500**: DWR can't count that window in one query, so the fetch splits windows that fail. Division 1 "Permit Issued" isn't in the totals above.
- **Speed:** Division 6 "Permit Issued", whole record, 14,860 rows in one 50,000-row page, took 14 s.
- **One row per contact,** like `wellpermit`: those 14,860 rows hold 1,167 exact duplicates once the contact columns are left out (13,693 distinct receipts, one "Permit Issued" each).
- **Dates:** older actions are local midnight (`1976-12-06T00:00:00-07:00`). Recent ones carry the time of entry (`2026-12-09T04:55:32.737-07:00`). The earliest is 1901. An action from the snapshot morning was returned, so the window ends the day after the snapshot.
- **Receipts** are 7 or 8 characters (`0005392`, `04002469`), like the permit table's.
- **Reconciliation (Division 6 "Permit Issued"):** 13,692 of the 13,693 receipts are in the Socrata permit mirror `wumm-7awb` (603,563 distinct receipts). The exception, `04007902`, was issued on the morning of 2026-12-09, after the mirror's last refresh.
- **Budget:** at least 1.4 million raw rows without owner changes (1,402,211, plus the uncounted Division 1 "Permit Issued"), in roughly 150 requests. That is well within a keyed day (5,000,000 rows and 2,000 requests on 2026-12-09) but more than twice the anonymous 600,000 rows. The keyed allowance is shared by every process using the key, and it ran out during this survey (403 `"Error: Exceeded Daily Data Limit"`), so a full statewide sweep has not been run yet.

## Socrata `wumm-7awb` (DWR Well Application Permit)

- Mirror of the REST table, refreshed daily (rows updated 2026-12-08 07:56 MST). Columns are spelled differently: `div`, `wd`, `utm_x`, `coordsew_dir`, and the well's street address is `address` / `city` / `stateorprovince` / `postal_code`; `location` is a point at full precision. `co_pipeline_core.personal_info.SOCRATA_ALIASES` catches these.
- Per-division counts (`$select=div,count(*)&$group=div`): 1: 348,548 · 2: 136,562 · 3: 43,633 · 4: 25,602 · 5: 51,269 · 6: 18,115 · 7: 28,099 · no division: 2,704 · total 654,532.
- **The 2,351-row gap (#99):** Socrata total minus the REST division total = 654,532 − 652,181 = 2,351 = 2,704 rows with no division − 353 rows that REST has within divisions and Socrata lacks (records added or changed since the mirror's refresh). The no-division rows are mostly denied general-purpose applications (1,151) and geoexchange loop fields (754). Neither source is missing data the other has; REST is used because it is the source of record and can select columns.

## Socrata `4rcf-bncv` (DWR Final Permit; Ground Water Commission)

- 7,050 rows (status: Final Permit Completed 6,931 · Pending 96 · Evaluation Complete 5 · blank 18), divisions 1 and 2. Not on REST. Marked Public Domain; attributed to "DNR - Division of Water Resources".
- Location is only UTM, PLSS section/quarters, footage from section lines, and a `location` point — all dropped by the rule — so final permits are published with county, division, district, township and range only.
- `claimant` holds owner names; `comment` is free text. Neither is selected.
