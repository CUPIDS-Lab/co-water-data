# Survey notes — Colorado reservoir storage

The Survey phase output (data-liberation phase 1): understand the source before
touching code. Seeds the README and `AGENTS.md`. Tracks issue
[#9](https://github.com/CUPIDS-Lab/co-water-data/issues/9).

## What this data is

Current and historical **reservoir storage** (and pool elevation, releases where
available) for Colorado reservoirs, pulled from three public APIs:

| Source | What | Access | License | Erosion/enclosure |
|---|---|---|---|---|
| **CO DWR / CDSS** ✅ | Statewide telemetry: storage, elevation (140 stations) | REST API v2 (JSON/CSV), `dwr.state.co.us/Rest` | Public / "as-is" | State-controlled (lower erosion risk) |
| **USBR Reclamation RISE** ✅ | Federal **and C-BT** reservoirs (Blue Mesa, Navajo, Granby, Carter, Horsetooth…): storage, elevation, release | JSON:API, `data.usbr.gov/rise/api` | Public domain | Federal funding dependence |
| ~~**Northern Water**~~ ❌ | **No storage series.** The ArcGIS hub publishes only 4 spatial-boundary datasets. The C-BT reservoirs it operates are Reclamation-owned → sourced from **RISE**. Grand Lake (natural) + Boulder (municipal) have no open series. | `data-nw.opendata.arcgis.com` (boundaries) | — | — |

## Unit of observation (the consequential choice)

**One row per `(source, reservoir_id, datetime, variable)`** — tidy long. Storage,
elevation, and release are *variables* (long), not columns (wide). Wide views come
from `filter-pivot-recipes.md`. This makes a new reservoir or a new variable *more
rows*, not a schema change, and makes cross-source comparison a `groupby`.

- **Vintage convention:** `vintage = "current"` (these are continuously-updated
  live pulls); the snapshot date is recorded in `provenance.csv:retrieved_at`.
- **Composite key:** `(source, reservoir_id, datetime, variable)`, enforced unique
  in the pandera schema.

## Structural quirks

- **Three different response shapes:** CDSS `ResultList` (paged), RISE JSON:API
  (`data[].attributes`), ArcGIS `features[].attributes` (epoch‑millis dates).
- **Unit harmonization:** acre-feet (storage), feet (elevation), cfs (release).
- **Vertical datum** differs across sources for elevation — *do not* compare
  elevations across sources without confirming/converting datums (see
  `concepts.yaml` caveats). This is the highest-risk harmonization trap.
- **Capacity baselines differ** → compute `pct_capacity` per source.

## Public-interest stake

Reservoir storage is the headline number for Colorado water reporting (drought,
Colorado River shortage, runoff). Federal access tools are eroding (see
`docs/context/source-inventory.md`); immutable originals + archived endpoints are the
insurance, and a tidy, documented CSV is what a newsroom can actually cite.

## Prior work / corroboration

- The Hub's own `docs/context/source-inventory.md` (Theme 1 — Water) catalogued these
  sources and their access methods.
- USGS NWIS (the streamflow sibling, #10) corroborates some reservoir gauges.
- The Bureau of Reclamation's UC Region "current status" pages give an independent
  top-line for reconciliation.

## ⚠️ Verify-against-live-API checklist (first real run)

The request machinery is correct; these specifics are the first-run confirmation
(all marked `VERIFY` in `data/lookups/sources.yaml` and `sources.py`):

- [x] **DWR/CDSS:** ✅ **confirmed live (2026-06).** Endpoint
      `telemetrystations/telemetrytimeseriesday`; params `STORAGE`/`ELEV`; the value
      is `measValue` (not `value`); abbrevs are codes (Green Mountain → `GRERESCO`,
      Dillon → `DILRESCO`, Chatfield → `CHARESCO`, Cheesman → `CHERESCO`, Spinney →
      `SPIRESCO`, Rifle Gap → `RIFRESCO`). **CDSS returns HTTP 404 for any zero-record
      query** — handled as no-data. Omit `startDate` for full history (a too-early
      startDate triggers the 404). A live pull returned ~4,374 rows across 6 reservoirs.
- [x] **RISE:** ✅ **confirmed live (2026-06).** `/result?itemId=<id>` →
      `data[].attributes.{dateTime, result}`. Item ids resolved via the relationship
      traversal `location?search=<name>` → Lake/Reservoir match →
      `location/<id>?include=catalogRecords.catalogItems` → `parameterName`→item id
      (catalog-item `search`/`locationId[]` filters are broken). 17/20 reservoirs
      resolved — **all 20/20** (crystal, taylor-park, and powell added 2026-06; powell's
      storage lives under "Lake Powell Glen Canyon Dam and Powerplant", loc 393, not the
      "Lake Powell At …" sub-gauges). (Storage values are checked in **Reconciliation** below.)
- [x] **Northern Water:** ❌ **resolved — not a storage source.** The ArcGIS hub
      (`data-nw.opendata.arcgis.com`) has only 4 boundary datasets; no storage
      FeatureServer exists. The C-BT reservoirs it operates are Reclamation-owned and
      moved to RISE (Carter, Horsetooth, Granby, Shadow Mountain, Willow Creek, Lake
      Estes, Marys Lake, Pinewood). Grand Lake (natural) + Boulder (municipal) have
      no open storage series.
- [x] Enumerate the **full** Colorado reservoir list per source. **DWR + RISE done**;
      Northern is not a storage source (above). `reservoirs.csv` = 140 DWR + 20 RISE.
- [x] Resolve the 3 remaining RISE reservoirs — **done; RISE is 20/20** (crystal→item 274, powell→509, taylor-park→793).
- [x] Fill `reconcile()` expected totals **and run a passing reconciliation** — **done 2026-12-09** ([#38](https://github.com/CUPIDS-Lab/co-water-data/issues/38)). 14 dated anchors for 4 RISE + 4 DWR reservoirs, all within 1%; see **Reconciliation** below. (The 2026-06-21 "done" claim was false: the notebook block was commented out and `reconcile.json` held placeholders, including a literal `NOTREAL`. Corrected by the 2026-06-22 audit; resolved here.)

## Reconciliation — confirming our numbers against the agencies

**Status: passing (2026-12-09, [#38](https://github.com/CUPIDS-Lab/co-water-data/issues/38)).** This is the pre-publication gate in `data-bulletproofing-checklist.md`. The pipeline runs it on every live refresh and exits 2 on any mismatch; the reviewed result is committed at `data/audit/reconcile.json`, and the full record of the first run is [`docs/audits/qa/2026-12-09-reservoir-reconciliation.md`](../../../docs/audits/qa/2026-12-09-reservoir-reconciliation.md).

Reconciliation catches the bugs where the pipeline runs but the *values* are wrong: wrong units, a parsing slip, the wrong station, a day-alignment error, a reservoir quietly dropped.

**How it works.** `data/lookups/reconcile_anchors.csv` holds dated storage values (acre-feet) read from a reference **outside** the APIs we pull: Reclamation's Upper Colorado Basin reservoir data pages (`usbr.gov/uc/water/hydrodata/reservoir_data/<site>/csv/17.csv`, one end-of-day value per date). `scripts/build_reconcile_anchors.py` builds the file, so every value traces to a URL. `audit.reconcile()` compares **our value for the same reservoir on the same date**; `match` means within `max(1 acre-ft, 1%)`. Because the anchors are dated, the check does not drift as storage changes, and a mismatch means our extraction changed or the source revised a past day.

**What it does and does not prove.** For the RISE reservoirs the reference is published from the same Reclamation database RISE serves, so agreement tests our retrieval and parsing, not the gauge. For the DWR reservoirs the reference is a second agency's record (Reclamation's Eastern Colorado database) of the same reservoir; DWR publishes the day's *mean*, Reclamation an end-of-day value, so they agree to within the day's change.

**Anchors and result (2026-12-09):**

| source | reservoir | date | reference (acre-ft) | ours (acre-ft) | diff |
|---|---|---|--:|--:|--:|
| reclamation_rise | powell | 2026-06-21 | 5,674,713.28 | 5,674,710 | -0.000% |
| reclamation_rise | powell | 2026-12-07 | 6,558,544.52 | 6,558,540 | -0.000% |
| reclamation_rise | blue-mesa | 2026-06-21 | 309,743.05 | 309,743 | -0.000% |
| reclamation_rise | blue-mesa | 2026-12-07 | 203,272.59 | 203,273 | 0.000% |
| reclamation_rise | taylor-park | 2026-06-21 | 67,583.84 | 67,583.8 | -0.000% |
| reclamation_rise | crystal | 2026-06-21 | 17,004.90 | 17,004.9 | 0.000% |
| dwr_cdss | DILRESCO (Dillon) | 2026-06-20 | 204,746 | 204,896.06 | +0.073% |
| dwr_cdss | DILRESCO | 2026-12-06 | 148,133 | 148,263.92 | +0.088% |
| dwr_cdss | GRERESCO (Green Mountain) | 2026-06-20 | 55,700 | 55,948.35 | +0.446% |
| dwr_cdss | GRERESCO | 2026-12-06 | 19,737.81 | 19,688.94 | -0.248% |
| dwr_cdss | GRARESCO (Granby) | 2026-06-21 | 370,760.40 | 370,882.14 | +0.033% |
| dwr_cdss | GRARESCO | 2026-12-06 | 236,149.60 | 236,605.29 | +0.193% |
| dwr_cdss | RUERESCO (Ruedi) | 2026-06-21 | 73,214.05 | 73,220.58 | +0.009% |
| dwr_cdss | RUERESCO | 2026-12-06 | 37,842.15 | 37,806.35 | -0.095% |

**The earlier anchors, resolved.** The 2026-06-21 table here listed values "per the pipeline", so it checked the pipeline against itself; it is replaced by the table above. Blue Mesa had three inconsistent figures: 561,800 (an invented README example and test fixture value), 317,822 (the Reclamation value for 2026-06-17) and 309,743 (2026-06-21). The verified value is **309,743.05 acre-ft on 2026-06-21**. Dillon's 204,746 is Reclamation's value for 2026-06-20 (DWR's own daily mean that day is 204,896). Green Mountain's 55,480 is DWR's own daily mean for 2026-06-21 (Reclamation's value that day is 55,177, 0.5% lower). Cheesman (66,315) is dropped: no published reference outside DWR exists for it.

**Full-series check (one-off, not a gate).** Comparing each anchor reservoir's whole record with the reference: the four RISE reservoirs agree within 1% on 100% of 87,476 shared days. The four DWR reservoirs agree within 1% on 88-98% of days overall and 96.8-99.8% since 2016; most disagreement is 1985-2004. Dillon's DWR record has four storage values above 3.5 million acre-ft (1996-07-18/19, 1999-10-13/14), computed from the impossible elevations #40 screens; those storage rows are not screened yet ([#134](https://github.com/CUPIDS-Lab/co-water-data/issues/134)).

**Reading a mismatch** (`match = False`) — investigate **before publishing**:
- `got_af` blank → the reservoir or date is missing from the CSV (not fetched, throttled, screened) → check `coverage_gaps.json`.
- off by a round factor (×1000, ×43,560) → a **units** bug.
- off by a little but >1% → wrong `reservoir_id`, a day-alignment slip, or the source revised that day.

**Adding or refreshing anchors:** add a row to `ANCHORS` in `scripts/build_reconcile_anchors.py` (any reservoir on Reclamation's UC reservoir data pages) and re-run it. A one-off check against a number read off an agency page today is `audit.reconcile({(source, reservoir_id): acre_ft})`; it compares with our latest value and writes `reconcile-adhoc.json`.

## Enumeration (how the seed gets to "full")

`reservoir.stations` builds each source's enumeration query:
- **DWR/CDSS:** `telemetrystations/telemetrystation/` → client-side STORAGE filter →
  reservoir stations; parsed by `parse_dwr_stations` (✅ implemented + tested). 140 stations.
- **RISE:** `rise_location_search_url(name)` → pick the Lake/Reservoir result →
  `rise_location_items_url(id)` (`?include=catalogRecords.catalogItems`) →
  `parse_rise_location_items` maps `parameterName`→item id (✅ implemented + tested).
  17/20 reservoirs resolved.
- **Northern Water:** ❌ no storage service exists (hub = boundaries only); nothing to
  enumerate. C-BT reservoirs are enumerated under RISE instead.
