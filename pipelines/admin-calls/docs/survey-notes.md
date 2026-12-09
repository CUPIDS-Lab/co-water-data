# Survey notes — DWR administrative calls endpoints

Confirmed live on 2026-12-09 (anonymous, no API key), from the help pages at
`https://dwr.state.co.us/Rest/GET/Help/Api/GET-api-v2-administrativecalls-active` and
`…-historical` and from test requests.

## Endpoints

| Endpoint | Records (2026-12-08) | Notes |
|---|---|---|
| `administrativecalls/active/` | 42 | Calls in effect now. Overwritten in place by DWR. |
| `administrativecalls/historical/` | 36,094 | Every call since 1950-04-03, **including** the 42 still in effect (`dateTimeReleased` null). The full history is one 30 MB response at the default page size (50,000). |

Both return the standard envelope `{PageNumber, PageCount, ResultCount, ResultDateTime,
ResultList}` and the same 25 fields per call. The help pages list no endpoint-specific
query parameters; the common ones work:

- `format=json`
- `pageSize=<n>` and `pageIndex=<n>` (tested: `pageSize=3&pageIndex=2` returns the second page)
- `fields=a,b,c` (tested: returns only the named fields)

`callNumber` is unique in the history (no duplicates). The active list's call numbers
equal the history's unreleased call numbers exactly (`audit.active_consistency`).

## Field facts checked on the full history

- All `locationWdid`, `priorityWdid` and `boundingWdid` values are 7-digit strings.
- `priorityAdminNumber` is present on every call (range 1.0 – 63552.62243); 16% have a
  non-zero fractional part (subordinated rights).
- `priorityDate` equals `1849-12-31 + floor(priorityAdminNumber)` days on every call.
- `dateTimeReleased` is never earlier than `dateTimeSet`.
- `boundingWdid` is set on 630 calls; `priorityNumber` on 19,761.
- Call types: `CALL` 34,913; `FUTILE CALL` 555; `AUTHORIZED DIVERSION` 349;
  `NONCONSUMPTIVE CALL` 277.
- Structure names containing the word `WELL` (blanked under #93): 3 distinct location names
  and 5 distinct priority names.

## Limits and keys

Anonymous use is limited to 1,000 calls and 600,000 rows per day (HTTP 403 when hit;
HTTP 404 means zero records). A full refresh is two requests and ~36,000 rows; the daily
archive is one request and ~40 rows. No key is needed. If `CDSS_API_KEY` is set, it is
sent in the `Token` header.

## Fixtures

`tests/fixtures/` holds trimmed copies of the live responses of 2026-12-08: 6 of the 42
active calls and 13 historical calls chosen to cover every call type, a bounded call, a
call released across New Year, missing `waterSourceName` and stream mile, a well-named
structure, and two calls still in effect. One substitution: the well's structure name is
replaced with `SAMPLE SUMP WELL` so a well name is not republished in the tests (#93).
