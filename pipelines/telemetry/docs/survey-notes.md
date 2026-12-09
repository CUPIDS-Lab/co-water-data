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

## Hourly and raw series, and the backfill size (probed 2026-12-09, #153)

- `telemetrytimeserieshour` and `telemetrytimeseriesraw` take the same comma-separated `abbrev` and `parameter` values as the daily endpoint, and they also need both `startDate` and `endDate`. Hourly rows carry `measCount`. Raw rows are 15-minute values keyed by `measDateTime`.
- A raw request covering one day returns 97 rows per series, because both midnights are included. A request whose `endDate` equals its `startDate` returns only the midnight value, not the whole day.
- Relative to daily, hourly is about 24 times the rows and raw about 96 times.
  - For the 2,555 in-scope series over the keyed default window (from the start of the previous water year, about 14 months and 1.1 million daily rows), that is about 26 million hourly rows and 105 million raw rows.
  - Over the full period of record, it is about 330 million and 1.3 billion.
  - One month of raw values for every in-scope series is about 7.4 million rows, more than 12 days of the anonymous row limit.
- Full-history daily backfill (`--backfill`): 2,555 series at 1,294 stations, at most 13.7 million station-days.
  - 2,150 series start before the keyed default window, adding about 11.9 million days.
  - By parameter: `GAGE_HT` 6.3 million, `DISCHRG` 3.1 million, `AIRTEMP` 0.64 million, `PRECIP` 0.63 million.
  - The plan is 202 requests (50-station batches, five water years each), about 480 calls once paged.

## Hourly and raw series, and the backfill size (probed 2026-12-09, #153)

- `telemetrytimeserieshour` and `telemetrytimeseriesraw` take the same comma-separated `abbrev` and `parameter` values as the daily endpoint, and they also need both `startDate` and `endDate`. Hourly rows carry `measCount`. Raw rows are 15-minute values keyed by `measDateTime`.
- A raw request covering one day returns 97 rows per series, because both midnights are included. A request whose `endDate` equals its `startDate` returns only the midnight value, not the whole day.
- Relative to daily, hourly is about 24 times the rows and raw about 96 times.
  - For the 2,555 in-scope series over the keyed default window (from the start of the previous water year, about 14 months and 1.1 million daily rows), that is about 26 million hourly rows and 105 million raw rows.
  - Over the full period of record, it is about 330 million and 1.3 billion.
  - One month of raw values for every in-scope series is about 7.4 million rows, more than 12 days of the anonymous row limit.
- Full-history daily backfill (`--backfill`): 2,555 series at 1,294 stations, at most 13.7 million station-days.
  - 2,150 series start before the keyed default window, adding about 11.9 million days.
  - By parameter: `GAGE_HT` 6.3 million, `DISCHRG` 3.1 million, `AIRTEMP` 0.64 million, `PRECIP` 0.63 million.
  - The plan is 202 requests (50-station batches, five water years each), about 480 calls once paged.
