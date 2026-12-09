# Survey notes — DWR structures and diversion records (2026-12-09)

What was confirmed live before building, so the next maintainer knows which facts are observed and which are assumed. About 40 anonymous calls in all.

## Endpoints (help: `https://dwr.state.co.us/Rest/GET/Help`)

- The structures group lists `structures`, `structures/divrec/waterclasses`, `divrecday`, `divrecmonth`, `divrecyear`, `stagevolume`, `comments` and `structures/parcelusets`. This pipeline uses the first five; `stagevolume` (reservoir stage/volume) and `comments` (free text, which can name people) are not pulled.
- `structures` filters by `division`, `waterDistrict`, `county`, `ciuCode`, `gnisId`, `waterSource`, `wdid`, dates and a lat/long radius; `fields=` works. District 4 alone is about 1,900 structures (10 pages of 200); district 6 is 2,340 (one page of 50,000).
- The record endpoints (`divrecyear` / `divrecmonth` / `divrecday`) **do not filter by division or district**: only by `wdid` (several, comma-separated: "NOTICE - Changed: Can now search by multiple WDID's in one request"), `waterClassNum`, `wcIdentifier`, `obsCode`, dates and values. So the pipeline batches WDIDs (50 a request). A batch of 130 WDIDs drew HTTP 500 once; 50 did not.
- Date filters: `min-dataMeasDate` / `max-dataMeasDate`, `MM/YYYY` on `divrecmonth` (checked: `10/2023`–`09/2024` returned exactly 12 months per class) and `MM/DD/YYYY` on `divrecday`. Telemetry: `startDate` / `endDate` (`MM/DD/YYYY`) and several comma-separated `abbrev` values in one request.
- `PageCount` / `ResultCount` are per page; further pages come with `pageIndex=2…`.

## Sizes (for the 642 distinct WDIDs of the conveyance list; some batches failed, so these are lower bounds)

- `divrecyear`: at least 25,000 rows. `divrecmonth`: at least 274,000 rows (full history). `divrecday`: Adams + Moffat + Roberts alone are 97,793 rows.
- Anonymous limits: 1,000 calls and 600,000 rows a day. A request that matched many rows answered 403 `"Error: Exceeded Daily Data Limit"` even with `pageSize=1`, so the row allowance may count matched rows, not returned rows. Hence the anonymous run's 10-water-year monthly window and the key requirement for daily records and the cross-check.

## Observed data facts

- Annual (and monthly) values come split by `measInterval`: Adams Tunnel's 2012 total diversion has a `Daily` row (299,068 AF, 512 records) and a `Monthly` row (85.9 AF, 9 records). The key therefore includes `measInterval`.
- Total classes: `waterClassNum` = `1`+WDID (DivTotal), `2`+WDID (RelTotal), `3`+WDID (DivComment). `waterclasses` writes `Total (Diversions)`, the record endpoints `Total (Diversion)`.
- `wdidAcctId` (checked live 2026-12-09, #181; one call for Adams, Moffat and Roberts tunnels, 105 classes): it is the `.nnn` account suffix of the WDID in `wcIdentifier` on every class that has one (21, all at Adams Tunnel: accounts 1, 2 and 4) and null on the rest, including the total and comment classes. The same WDIDs returned 37 classes on 2026-12-08 and 105 on 2026-12-09.
- `waterclasses` returned class 118564 at 0602901 twice, identical except for the use description ("Change of Use Return Flows" / "Cumulative Accretion to river").
- Observation codes include lower-case `k` and `c` in old records; `divrecobservationcodes` defines only upper case.
- Telemetry: 1,442 active stations; 677 typed `Diversion Structure` (642 distinct WDIDs; three stations list two WDIDs as `"0304603, 4704603"`, giving 645 WDIDs in the seed). Station types: Diversion Structure 677, Stream Gage 566, Storage Structure 142, Groundwater Level 57.
- Moffat Tunnel (MOFTUNCO / 0604655), water year 2024: the monthly total-diversion record and the summed telemetry discharge agree within 0.3% every month.
- Personal information: in district 4, well rows carry names such as "<surname> WELL 1"; that is why `structureName` is blanked on well rows before the raw page is written.
