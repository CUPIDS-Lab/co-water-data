# Survey notes — Colorado stream/river flow

The Survey phase output (data-liberation phase 1): understand the source before touching code. Seeds the README and `AGENTS.md`. Tracks issue [#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10). Stamped out from the sibling `reservoir-storage` pipeline (#9).

## What this data is

Daily **mean discharge** (streamflow, cubic feet per second) at Colorado stream gages, current and historical, pulled from two public APIs:

| Source | What | Access | License | Erosion/enclosure |
|---|---|---|---|---|
| **USGS NWIS** ✅ | The national streamflow record — daily mean discharge, deepest history (many CO gages to the early 1900s) | Daily-values REST service (WaterML-JSON), `waterservices.usgs.gov/nwis/dv` | Public domain (U.S. federal) | Federal funding dependence; legacy NWIS services being migrated to `api.waterdata.usgs.gov` |
| **CO DWR / CDSS** ✅ | State surface-water daily series; **continues** many USGS gages past their federal discontinuation | REST API v2 (JSON), `dwr.state.co.us/Rest` | Public / "as-is" | State-controlled (lower erosion risk) |

## Unit of observation (the consequential choice)

**One row per `(source, site_id, datetime, variable)`** — tidy long. Discharge is a *variable* (long), not a column (wide). Wide views come from `filter-pivot-recipes.md`. A new gage or a new variable (e.g. gage height) is *more rows*, not a schema change; cross-source comparison is a `groupby`.

- **Vintage convention:** `vintage = "current"` (continuously-updated live pulls); the snapshot date is in `provenance.csv:retrieved_at`.
- **Composite key:** `(source, site_id, datetime, variable)`, enforced unique in the pandera schema. `site_id` is the USGS site number for `usgs_nwis` and the CDSS `abbrev` for `dwr_cdss`.

## ⚠️ The headline harmonization trap: the two sources OVERLAP

Unlike the reservoir pipeline's disjoint DWR/RISE sources, here the two sources **substantially overlap**: DWR surface-water daily frequently **re-serves the USGS gage** — its row-level `dataSource` is literally `USGS`. The same physical gage appears once under `usgs_nwis` (keyed by site number) and once under `dwr_cdss` (keyed by abbrev), joined by `usgs_site_no` in `sites.csv`.

- They are **not independent measurements** — do not average/sum the two as if they were. For single-series analysis, de-duplicate to one source per gage (USGS is the system of record; DWR is the convenient state mirror that often *extends* it past USGS discontinuation — e.g. South Platte at Denver: USGS ends 2007-09-29, DWR carries it to the present).
- It is also a **gift**: the overlap is a built-in accuracy check. Across the 33 paired gages the two agreed on 97.6–100 % of shared days (median 100 %; often byte-identical, since DWR literally re-serves USGS). `audit.reconcile_cross_source` quantifies it; a divergence flags an id-mapping/unit error or a provisional-vs-approved lag.

Full caveats in `data/lookups/concepts.yaml`.

## Structural quirks (confirmed against the live APIs, 2026-06-22)

- **USGS dv (WaterML-JSON):** `value.timeSeries[].values[0].value[] = {value, qualifiers, dateTime}`; discharge is parameter `00060`, daily mean is statistic `00003`; unit `ft3/s` = cfs. Missing data is the per-series `noDataValue` sentinel (e.g. -999999) and ice/no-record days come back absent → preserved as NA. **Not paginated** — full POR arrives in one (multi-MB) JSON.
- **DWR surfacewatertsday — three gotchas vs the reservoir telemetry endpoint:** (1) the value field is **`value`**, not `measValue`; (2) the date keys are **`min-measDate` / `max-measDate`** (MM/DD/YYYY) — `startDate` returns *"not a valid URL query key"*; (3) `measType` is the spelled-out **`Streamflow`** — `DISCHRG` returns zero records. Row flags are `flagA`..`flagD`.
- **CDSS ice sentinel:** ice-affected/missing days are encoded as the *impossible* discharge **`-999`** with a `U`/`Ice` flag. The parser maps any negative discharge → NA (preserving the flag), harmonizing with USGS's NA.
- **No-data conventions:** USGS returns HTTP 200 with an empty `timeSeries` list; CDSS returns **HTTP 404** ("zero records"). Both are handled as no-data, not errors.

## Public-interest stake

Streamflow is the backbone series of Colorado water reporting — runoff forecasts, drought, Colorado River Compact accounting, in-stream flow rights, flood response. Long gage records are irreplaceable; the legacy USGS NWIS web services are being migrated, so immutable originals + archived endpoints are the insurance, and a tidy, documented CSV is what a newsroom or researcher can actually cite.

## Prior work / corroboration

- The Hub's own `docs/context/source-inventory.md` (Theme 1 — Water) catalogs USGS and CDSS as authoritative Colorado water sources.
- The sibling `reservoir-storage` pipeline (#9) already uses CDSS — its retrieval/parsing patterns are reused here for a different CDSS endpoint.
- USGS and DWR re-serving the same gages is itself the corroboration: the cross-source reconciliation is an independent-of-us accuracy check.

## ⚠️ Verify-against-live-API checklist (first real run)

- [x] **USGS NWIS:** ✅ confirmed live (2026-06). dv service, `00060`/`00003`; full POR in one response; live sample pulled 33 gages (1.14M rows, to 1900).
- [x] **USGS Water Data OGC API (replacement, #74):** ✅ confirmed live (2026-12-09). `ogcapi/v1/collections/daily/items`, `monitoring_location_id=USGS-<no>`, `parameter_code=00060`, `statistic_id=00003`, `limit` ≤ 50,000 (100,000 → HTTP 400), cursor pagination via `links[rel=next]`, empty `features` (HTTP 200) for no data, bad API key → HTTP 403 `API_KEY_INVALID`.
  - **Parity with the legacy service (all 33 seed gages, full record, 2026-12-09):** 1,152,135 legacy days vs 1,152,133 OGC days; identical first/last dates for every gage. Values agree on **1,152,093 of 1,152,133** shared days (99.997%). The 40 differences and the 2 legacy-only days are recent provisional values (09251000, Dec 2025; 09260000, Jul 2026) that the legacy service still shows and the OGC API leaves empty. Flags differ on 5,775 days only because the OGC API reports more qualifiers (5,069 `OTHERAGENCY`, plus `Ice`, `EQUIP`, `BACKWATER`, …); see `docs/data-dictionary.md` `qa_flag`.
  - **Live pagination:** Palisade (09106150) at `limit=5000` → 3 pages, 13,217 rows, no duplicate days, same days as a single-page pull.
- [x] **DWR/CDSS surface water:** ✅ confirmed live (2026-06). `surfacewatertsday`, `measType=Streamflow`, `min-measDate`/`max-measDate`, value field `value`; full pull retrieved 33 gages (1.16M rows) with the API key.
- [x] **Cross-source overlap:** ✅ confirmed — DWR `dataSource=USGS` on shared gages; 33 paired gages agreed 97.6–100 % on shared days (median 100 %).
- [x] **Ice/missing sentinel:** ✅ `-999` + `U/Ice` → NA (27 rows in the sample); no impossible negatives remain.
- [x] **⚠️ CDSS throttle (resolved):** a *keyless* burst of large full-history DWR requests trips a **persistent HTTP 403** IP throttle. Resolved by the **`CDSS_API_KEY`** in the git-ignored `dwr_api.json` (raises the limit) — the full 33-DWR pull then completes with **zero errors**; keyless, raise `STREAMFLOW_RATE_LIMIT` and lean on the retry/back-off. USGS has no such limit.

## Reconciliation — confirming our numbers

Two layers, both optional and non-blocking:

1. **Cross-source (automatic, this pipeline's signature check):** `audit.reconcile_cross_source()` joins `usgs_nwis` ↔ `dwr_cdss` on `(usgs_site_no, date)` for shared gages and reports the share agreeing within 5 %. ~100 % is expected (DWR re-serves USGS); a low rate flags an id/unit error. Writes `data/audit/reconcile-cross-source.json`.
2. **Against the agency page (manual spot-check):** `audit.reconcile(expected_now)` compares our latest `discharge_cfs` to the current daily mean read off [waterdata.usgs.gov](https://waterdata.usgs.gov) (USGS) or [dwr.colorado.gov](https://dwr.colorado.gov) (DWR). Tolerance is the looser of 5 % or 1 cfs (daily-mean vs the page's possibly-instantaneous reading).

```python
expected = {   # current daily-mean discharge, cfs — refresh before running
    ("usgs_nwis", "09095500"): 12400.0,   # Colorado R near Cameo
    ("usgs_nwis", "08220000"):  1840.0,   # Rio Grande near Del Norte
}
```

## Enumeration: the seed is every Colorado discharge station (#76)

The 2026-06 seed was a hand-picked list of 33 mainstem gages with no recorded reason for the choice. It missed the Colorado River below the Grand Valley diversions near Palisade (USGS 09106150, DWR `COLPALCO`): active, discharge (`00060`), daily values from 1990-10-01, and the gage The Colorado Sun cited for the August 2026 record low. `--sites 09106150` fetched 0 series, because `--sites` only filters the seed. Nothing filtered Palisade out; it was never picked, probably because Cameo (09095500) is just upstream. Palisade is below the Grand Valley diversions, so it measures what is left in the river after them, which Cameo does not. (PR #73 proposed adding it by hand; the enumerated seed supersedes that.) A live pull of the two series on 2026-12-08 wrote 26,434 rows, the USGS and DWR copies agreed on 100 % of shared days, and the data reproduce the story's daily means for Aug 4–6, 2026 (58.8, 65.6 and 83.2 cfs, provisional; the lowest since April 2013). The story's 42.9 cfs is a 15-minute reading, which this pipeline does not pull.

`scripts/build_sites_seed.py` now enumerates (2026-12-09 counts):
- **USGS:** `time-series-metadata` with `bbox=-109.1,36.9,-102.0,41.05`, `parameter_code=00060`, `statistic_id=00003`, `computation_period_identifier=Daily` → 1,343 daily-mean discharge series (one per location, all `Primary`), then `monitoring-locations` by id in batches of 150 → 1,293 in Colorado (`state_code=08`): 1,227 `ST`, 29 `ST-DCH`, 21 `ST-CA`, 5 `SB-TSM`, 4 `FA-DV`, 3 `SP`, 2 `LK`, 1 `FA-STS`, 1 `FA-OF`. No `ST-TS`. The bounding box is what makes this one query: `time-series-metadata` has no state filter, but it has a geometry.
- **CDSS:** `surfacewater/surfacewaterstations` (one call, 2,728 stations, all `measUnit=cfs`; 325 with no `abbrev`, 323 of them USGS gages DWR lists without serving) and `telemetrystations/telemetrystation` (one call, 1,442 active stations, with `stationType` Stream Gage / Diversion Structure / Storage Structure / Groundwater Level). 1,199 surface-water stations appear in the telemetry list; the telemetry type never contradicted the USGS site type where both exist.
- Classes come from those structured types, then from the cross-linked USGS gage, then from `data/lookups/station_class_review.csv`; the rest are `unclassified` and stay in scope. Name tests are not used: "COLO RIVER BELOW GRAND VALLEY DIV" (river) and "COLORADO RIVER AT K BARGER DITCH" (river) would both fail one.
- **Big Thompson.** The canyon-mouth gage ended in 2007 at USGS (06738000) and on 2013-09-11 at DWR (`BTCANYCO`, the 2013 flood). DWR ran `BTBLCMCO` (below the canyon mouth) from 2013-10-18 to 2014-03-28 and has run `BTABCMCO` (above the canyon mouth at Cedar Cove, about 2 km upstream) since 2014-04-01; `BTABCMCO` is the active successor and is in scope.
- **USGS gaps DWR fills.** USGS daily values end 2007-09-29 for 06714000, 06738000, 06752000 and 06754000, and 2024-12-31 for the last five Colorado Rio Grande-basin gages (08220000, 08245000, 08246500, 08249000, 08251500). Their DWR copies are current, so those pairs sit in different tiers.

`streamflow.stations` keeps the per-gage helpers (`usgs_locations_url(["09106150"])`, `usgs_daily_series_url`, `resolve_dwr_abbrev_url`) for looking up a single station without rebuilding the seed.
