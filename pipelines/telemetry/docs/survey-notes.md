# Survey notes — DWR telemetry (2026-12-09)

What was confirmed live before building, so the next maintainer knows which facts are observed and which are assumed. About 15 anonymous calls in all.

## Endpoints (help: `https://dwr.state.co.us/Rest/GET/Help`)

- `telemetrystations/telemetrystationdatatypes` lists every station x parameter with `parameterUnit` and period of record: 3,369 rows in one page, all `stationStatus` Active, about 1,440 stations. `fields=` works.
- `telemetrytimeseriesday` takes several comma-separated `abbrev` and `parameter` values in one request and returns every requested parameter at every requested station. `startDate` and `endDate` (`MM/DD/YYYY`) must both be given: `startDate` alone answered 404; no dates returns about the last 365 days.
- `telemetrydischargemeasurement` filters by `abbrev`; one station (PLAKERCO) has 322 pages at `pageSize=2`. The response carries `measMadeBy` (staff initials) and `measRemarks` (free text); neither is requested.
- `telemetryratingtable` (about 470,000 rows) and `telemetryshiftcurve` (about 138 rows) do **not** accept `abbrev` (HTTP 400); `ratingTableName` is often blank. `shiftadjustedratingtable` requires `abbrev` and `parameter` and is not pulled.
- `PageCount` / `ResultCount` are per page; further pages come with `pageIndex=2…`. Anonymous limits: 1,000 calls and 600,000 rows a day; 403 is `"Error: Exceeded Daily Data Limit"`, 404 is zero records.

## Observed data facts

- 106 parameter codes (one blank) against 51 in DWR's `telemetryparams` list, which has no units. 19 codes appear with more than one unit or a blank unit (`DISCHRG`: cfs at 1,184 series, ft at one; `PRECIP_T`: ft, in or deg). Some codes look like typos (`DISHCRG`, `GAG_HT`, `WATTEMPT`) and are kept as published.
- Parameter codes can carry trailing spaces (`"STORAGE "`); the pipeline strips them.
- 132 series at 44 stations come from `BOR` / `NWBOR` (Reclamation).
- 66 inventory rows are at `structureType` Well (groundwater-level stations).
- Scope on 2026-12-09: 2,555 series in scope at 1,294 stations; 486 `DISCHRG` series left to streamflow, 189 `STORAGE`/`ELEV` to reservoir-storage, 132 to RISE, 1 with a blank code.
- A three-day daily request for seven stations returned 51 rows with `measCount` 96 (15-minute data) and DWR flag `O`.
