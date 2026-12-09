# Survey notes — DWR water-rights endpoints (checked live 2026-12-09)

The confirmed API contract this pipeline relies on. About 15 anonymous calls were used to establish it.

- **Endpoints.** `GET https://dwr.state.co.us/Rest/GET/api/v2/waterrights/netamount/` ("current status of a water right based on all of its court decreed actions") and `.../waterrights/transaction/` ("court decreed actions that affect amount and use(s)"). Help pages: `/Rest/GET/Help/Api/GET-api-v2-waterrights-netamount` and `-transaction`; URL generators `/Rest/GET/Help/WaterRightNetAmountGenerator` and `WaterRightTransactionGenerator`.
- **Filters** (from the generators): `county`, `division`, `waterDistrict`, `wdid`, `min-lastModified`, and a lat/long radius search. Common arguments: `format`, `fields`, `pageSize` (default 50,000, max 500,000), `pageIndex`, `dateFormat`, `encoding`.
- **`fields=` works**: a request for 28 named fields returned exactly those 28 keys per row.
- **Envelope:** `{PageNumber, PageCount, ResultCount, ResultDateTime, ResultList: [...]}`. `PageCount` drives the `pageIndex` walk.
- **Status codes:** 404 with the body "This URL is properly formatted, but returns zero records from CDSS." means zero records (checked with `wdid=9999999`). 403 means the daily limit is used up. Headers `X-Rate-Request-Remaining` / `X-Rate-Row-Remaining` report what is left; `https://dwr.state.co.us/Rest/GET/UserLimits` reports it as JSON. Anonymous limits: 1,000 requests and 600,000 rows a day.
- **Sizes:** water district 6 (Boulder Creek) has 2,731 net-amount rows and 4,994 transactions; district 2 (South Platte main stem) has 7,336 and 14,579. Statewide per #95: 173,322 net amounts and 311,288 transactions.
- **Dates** come as local midnight with an offset (`1860-10-01T00:00:00-06:00`). `priorAdjudicationDate` uses `0001-01-01` for "none".
- **Units:** `decreedUnits` is `C` (cfs) or `A` (acre-feet) on net amounts; transactions carry `maxDecreedRate` (cfs) and `totalVolumetricLimit` (AF) side by side.
- **Keys:** `waterRightNetAmtNum` and `WaterRightNum` are unique. `(wdid, adminNumber, orderNumber)` repeats when a right has both a cfs and an AF row; adding `decreedUnits` makes it unique (districts 2 and 6).
- **Admin numbers:** recomputing from `appropriationDate` and `priorAdjudicationDate` matched DWR's `adminNumber` on every row of districts 2 and 6 (10,067 net amounts, 19,230 transactions with an appropriation date).
- **Structure types** (from the Net Amounts tool's filter list): Aquifer NNT/NT Reservation, Augmentation/Replacement Plan, Basin Determination, Ditch, Ditch System, Entity, Erosion Control Dam, Exchange Plan, Livestock Water Tank, Measuring Point, Mine, Minimum Flow, Other, Pipeline, Power Plant, Pump, Reach, Reach (Aggregating), Recharge Area, Recharge Area Group, Reservoir, Reservoir System, Seep, Spring, Stream Confluence, Stream Gage, Well, Well Field, Well Group. In districts 2 and 6, wells, well fields and well groups are 7,329 of 9,091 structures.
- **Personal fields seen:** well `structureName` values are often surnames ("<NAME> SUMP 1"); `comments` holds free text such as transfer notes naming subdivisions and people. Neither is published (see the data dictionary).
- **Not documented by the API:** the `adjudicationType` codes (`O`, `S`, `AP`, `AB`, `TF`, `TT`, `C`, `EX`, ...) and `planType` codes (`A`, `R`, ...). Kept verbatim.
