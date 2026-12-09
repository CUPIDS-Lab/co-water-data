# Pipelines

Each folder here is one **data pipeline**: a small, tested Python program that downloads one kind of Colorado water data from a public agency, cleans it into a tidy table, records where every row came from, and checks the result. There are fourteen, plus the shared library they all use (`_core/`).

New to the terms? WDID, SWE, cfs, CDSS and the rest are spelled out in the [glossary](../docs/reference/GLOSSARY.md).

## How the pipelines connect

Every pipeline and the agency it reads from. Solid arrows are downloads; dotted arrows are lookups (a pipeline translating codes such as water-division numbers through the shared reference tables).

```mermaid
flowchart LR
  subgraph Sources["Public agency sources"]
    DWR["CO Division of Water Resources<br/>(CDSS web services)"]
    SOC["data.colorado.gov<br/>(state open-data portal)"]
    GIS["CDSS GIS downloads"]
    USGS["U.S. Geological Survey<br/>Water Data API"]
    NRCS["NRCS snow survey<br/>(AWDB)"]
    USBR["U.S. Bureau of Reclamation<br/>(RISE)"]
  end

  subgraph Supply["Water supply"]
    SF[streamflow]
    SN[snowpack]
    RS[reservoir-storage]
    TE[telemetry]
    GW[groundwater]
    WSI[water-supply-indices]
  end

  subgraph Weather["Weather"]
    CS[climate-stations]
  end

  subgraph Rights["Water governance"]
    WR[water-rights]
    AC[admin-calls]
    ST[structures]
    WP[well-permits]
    DS[dam-safety]
    IL[irrigated-lands]
  end

  REF["dwr-reference<br/>(divisions, districts, flags, codes)"]

  USGS --> SF
  DWR --> SF
  NRCS --> SN
  DWR --> RS
  USBR --> RS
  DWR --> CS
  DWR --> TE
  DWR --> GW
  SOC --> WSI
  DWR --> WR
  DWR --> AC
  DWR --> ST
  DWR --> WP
  SOC --> WP
  DWR --> DS
  SOC --> DS
  GIS --> IL
  DWR --> IL
  DWR --> REF

  REF -.-> Supply
  REF -.-> Weather
  REF -.-> Rights

  Supply --> OUT[("Tidy CSV tables<br/>+ provenance + audit")]
  Weather --> OUT
  Rights --> OUT
  OUT --> DV["Harvard Dataverse<br/>(planned, with DOIs)"]
```

All fourteen sit on the shared [`co_pipeline_core`](_core/README.md) library in `_core/`. It does the work every pipeline needs: fetching politely and caching, recording provenance, cleaning, normalizing to one table shape, and profiling the result. A fix there reaches every pipeline at once, and CI re-tests all of them whenever it changes.

## What every pipeline folder holds

```
pipelines/<name>/
  README.md          what the data is, its columns, how to run it
  AGENTS.md          rules for anyone (person or agent) changing it
  src/<package>/     the tested code
  tests/             offline tests (no network needed)
  notebooks/         a thin, readable walk-through of the run
  data/original/     raw downloads, kept exactly as received
  data/processed/    the clean tables (always rebuilt from the sources)
  data/lookups/      small committed station lists and code tables
  data/audit/        profiles and checks of each run
  dataverse/         the kit for depositing the data with a DOI
```

To add a new pipeline, follow [`LANDING.md`](LANDING.md).

## The pipelines in detail

- **`pipelines/reservoir-storage/`** ([#9](https://github.com/CUPIDS-Lab/co-water-data/issues/9)) — **built.** Liberates Colorado **reservoir storage** (volume, elevation, release) from **CO DWR/CDSS** (the Colorado Division of Water Resources and its data platform, Colorado's Decision Support Systems) and **USBR Reclamation RISE** (the U.S. Bureau of Reclamation's Reclamation Information Sharing Environment) into a tidy, day-resolution CSV with full per-site history (118 major reservoirs + 20 RISE), per-extract provenance, a concept catalog (vertical-datum / capacity caveats), and a reconciliation spot-check. Notebook-driven (`reservoir-pipeline.ipynb`) over a tested `reservoir` package. *Northern Water's hub publishes only boundaries, so its C-BT (Colorado–Big Thompson project) reservoirs are sourced from RISE.* See its [README](reservoir-storage/README.md) and [AGENTS.md](reservoir-storage/AGENTS.md).
- **`pipelines/streamflow/`** ([#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10)) — **built.** Liberates Colorado **stream/river flow** (daily mean discharge, cfs) from **USGS NWIS** (the U.S. Geological Survey's National Water Information System) and **CO DWR/CDSS surface water** into a tidy, day-resolution CSV with full per-gage history (every Colorado river gage with a daily-discharge record, by rule ([#76](https://github.com/CUPIDS-Lab/co-water-data/issues/76)): ~2,850 in-scope USGS and DWR stations across eleven basins, the ~1,120 active ones refreshed monthly), per-extract provenance, a concept catalog, and an automatic **cross-source reconciliation**. Notebook-driven (`streamflow-pipeline.ipynb`) over a tested `streamflow` package. *DWR re-serves many USGS gages (joined via `usgs_site_no`) and often extends them past USGS discontinuation — de-duplicate to one series per gage; the overlap doubles as a built-in accuracy check.* See its [README](streamflow/README.md) and [AGENTS.md](streamflow/AGENTS.md).
- **`pipelines/snowpack/`** ([#11](https://github.com/CUPIDS-Lab/co-water-data/issues/11)) — **built.** Liberates Colorado **snowpack** (snow water equivalent, snow depth, water-year precip accumulation — inches) from the **NRCS AWDB REST API** (the USDA Natural Resources Conservation Service's Air and Water Database) across two networks — **SNOTEL** (snow telemetry: automated daily, record since ~1980) and **snow courses** (manual semimonthly, many back to the 1930s–40s) — into a tidy, day-resolution CSV with full per-station history (199 stations across every CO basin), per-extract provenance, a concept catalog, the headline **basin percent-of-normal** product, and a SNOTEL↔snow-course **co-location reconciliation**. Notebook-driven (`snowpack-pipeline.ipynb`) over a tested `snowpack` package. *SNOTEL and snow courses are nearby-not-identical sites — complementary (snow courses extend the record before SNOTEL), not duplicate; AWDB needs no API key.* See its [README](snowpack/README.md) and [AGENTS.md](snowpack/AGENTS.md).
- **`pipelines/climate-stations/`** ([#44](https://github.com/CUPIDS-Lab/co-water-data/issues/44)) — **built.** Liberates Colorado **daily climate-station** observations — temperature (max/mean/min), precipitation, snowfall / snow depth / snow water equivalent (SWE), pan evaporation, solar radiation, vapor pressure, wind run (**twelve** measurement types) — from the **CO DWR/CDSS** Climate Station Time Series API into a tidy, day-resolution CSV with full per-station history, per-extract provenance, and a concept catalog (units harmonized **per measType**). Notebook-driven (`climate-stations-pipeline.ipynb`) over a tested `climate_stations` package. *One API federates five networks (NOAA COOP/GHCN, CoCoRaHS, NRCS/SNOTEL, CoAgMet, NCWCD); the committed 40-station seed is expandable to the full ~4,962-station catalog; an apiKey is effectively required (anonymous pulls hit a daily-data limit).* See its [README](climate-stations/README.md) and [AGENTS.md](climate-stations/AGENTS.md).
- **`pipelines/dwr-reference/`** ([#94](https://github.com/CUPIDS-Lab/co-water-data/issues/94)) — **built.** Liberates the Colorado **DWR reference tables and boundaries** every other DWR dataset joins through — the 15 DWR REST `referencetables/*` (7 water divisions, 78 water districts, counties, designated basins, groundwater management districts, station flags, telemetry parameters, diversion-record codes …), the statewide **stream network** (6,923 stream-by-district rows: which stream joins which, at what stream mile), and the attribute tables of the four CDSS **boundary shapefiles** — as **committed, versioned lookups** in `data/lookups/` with a sha256 manifest, read by every pipeline through `co_pipeline_core.reference`. *The boundary zips (~4.6 MB) are archived byte-for-byte in the Dataverse deposit, not in git; a live run's **version check** exits non-zero when DWR changes a code list. No API key.* See its [README](dwr-reference/README.md) and [AGENTS.md](dwr-reference/AGENTS.md).
- **`pipelines/water-rights/`** ([#95](https://github.com/CUPIDS-Lab/co-water-data/issues/95)) — **built.** Liberates the **Colorado DWR water-rights tabulation** — net amounts (~173,000 rights) and decree transactions (~311,000 water-court actions, back to the 1850s) — from the **CO DWR/CDSS** REST API, statewide by water division, into three tidy tables (net amounts, transactions, a structure dimension keyed by WDID) with per-page provenance and a dated snapshot per refresh. Units are explicit (cfs vs. acre-feet), and the admin-number arithmetic is documented and checked against DWR's value. Notebook-driven (`water-rights-pipeline.ipynb`) over a tested `water_rights` package. *Not a time series, so it keeps its own schema and cleanup over `_core`; well names are dropped and well coordinates generalized to 0.01° at collection with `co_pipeline_core.personal_info` (GOVERNANCE.md, #93); the API key is optional.* See its [README](water-rights/README.md) and [AGENTS.md](water-rights/AGENTS.md).
- **`pipelines/well-permits/`** ([#99](https://github.com/CUPIDS-Lab/co-water-data/issues/99)) — **built.** A dated archive **snapshot of every Colorado well permit and application** (about 650,000 location records from DWR REST `wellpermits/wellpermit`) plus the **Ground Water Commission final permits** for designated-basin wells (about 7,050, Socrata `4rcf-bncv`), with **personal fields removed**: owner, contact, address and parcel columns are never requested (`fields=` / `$select=`), and well coordinates are rounded to 0.01° (about 1 km) under `GOVERNANCE.md` §Personal information in public agency records. *A snapshot, not a series: the monthly CI only re-checks the REST-vs-Socrata counts (the 2,351-row gap is explained in its survey notes); a maintainer runs `--mode snapshot` with `CDSS_API_KEY` and deposits it.* See its [README](well-permits/README.md) and [AGENTS.md](well-permits/AGENTS.md).
- **`pipelines/structures/`** ([#97](https://github.com/CUPIDS-Lab/co-water-data/issues/97)) — **built.** Liberates **who diverted how much, through which ditch, canal, pipeline or tunnel**: the **CO DWR/CDSS** structures master list (about 211,000 structures statewide, by water division), the **water classes** that code each diversion's source, use and administrative type, and **annual, monthly and (with a key) daily diversion records**, harmonized on WDID + water-class number. Records are pulled for the committed conveyance seed — every structure DWR types a `Diversion Structure` on its telemetry network (645 WDIDs, including the Adams, Moffat, Roberts, Homestake and Boustead transmountain tunnels; the conveyances #76 defers out of streamflow) — and each conveyance's monthly total is cross-checked against its telemetry discharge (Moffat Tunnel, water year 2024: within 0.3%). Well rows carry no name, alias or UTM coordinates and their coordinates are rounded to 0.01° before any raw page is written (#93). Without `CDSS_API_KEY` the monthly records cover the last 10 water years and the cross-check is skipped.
- **`pipelines/dam-safety/`** ([#101](https://github.com/CUPIDS-Lab/co-water-data/issues/101)) — **built.** Liberates the State Engineer's **dam-safety inventory** from **CO DWR/CDSS** REST — 2,737 jurisdictional and 1,893 non-jurisdictional dams (hazard class, emergency action plan status, last inspection and condition, storage restrictions; harmonized on DWR `damId`, the USACE National Inventory of Dams id and the WDID) plus 19,016 livestock water tanks and erosion-control dams filed since 1941 — and keeps **dated, append-only snapshots** of the Socrata-only **Active Design Review** (data.colorado.gov `m6vb-k9fw`), a rolling 45-day window with no history of its own. Notebook-driven (`dam-safety-pipeline.ipynb`) over a tested `dam_safety` package. *Owner, contact, applicant and State staff names are never requested (`GOVERNANCE.md`, #93); no API key.* See its [README](dam-safety/README.md) and [AGENTS.md](dam-safety/AGENTS.md).
- **`pipelines/telemetry/`** ([#100](https://github.com/CUPIDS-Lab/co-water-data/issues/100)) — **built.** Liberates **every parameter DWR telemeters beyond the discharge and storage the Hub already carries** — gage height, precipitation, air and water temperature, groundwater level, water quality, weather, secondary discharge channels and discharge at diversion structures (2,555 station-parameter series at 1,294 of DWR's ~1,440 real-time stations, 2026-12-09) — from **CO DWR/CDSS** REST `telemetrystations/*` as daily values, each with its unit (DWR's `telemetryparams` list has none, and 19 codes come in more than one). A committed series seed marks every station x parameter `in` or left to its home (`out:streamflow`, `out:reservoir-storage`, `out:rise`), so no series is published twice. Optional archive of field discharge measurements, rating tables and shift curves (`--archive`). Well-type stations carry no name and 0.01° coordinates; staff initials and remarks are never fetched. Key optional (anonymous runs pull the last 30 days). See [`pipelines/telemetry/README.md`](telemetry/README.md).
- **`pipelines/admin-calls/`** ([#96](https://github.com/CUPIDS-Lab/co-water-data/issues/96)) — **built.** Liberates Colorado's **administrative water calls** — when a senior right placed a call and juniors in the reach were curtailed — from the **CO DWR REST API**: the full **call history** (every call since 1950, one row per call, with the calling structure's WDID, the calling right's priority admin number and date, the bounding structure, and set/release times) plus a **daily, append-only archive of the active-calls list**, which DWR overwrites in place. A scheduled workflow ([`daily-active-calls-archive.yml`](../.github/workflows/daily-active-calls-archive.yml)) commits one snapshot a day; no API key is needed. Ships call-analysis recipes ("how many days was the call on?"). *The history shows each call's latest edit only, and the table does not model a call's reach; DWR's per-structure call analysis is authoritative for one structure.* See its [README](admin-calls/README.md) and [AGENTS.md](admin-calls/AGENTS.md).
- **`pipelines/water-supply-indices/`** ([#102](https://github.com/CUPIDS-Lab/co-water-data/issues/102)) — **built.** Liberates the four DWR datasets published **only on data.colorado.gov**: the **Surface Water Supply Index (SWSI)**, Colorado's monthly drought indicator, by major basin (7), by HUC8 sub-basin (41) and by component (reservoir storage, last month's streamflow, forecast runoff), October 2010 on; and the **active substitute water supply plans**, with **dated, append-only snapshots** because plans expire and drop off the list. Each SWSI basin maps to its DWR division and to the snowpack basins (#78). Notebook-driven (`water-supply-indices-pipeline.ipynb`) over a tested `water_supply_indices` package, reading Socrata through `co_pipeline_core.socrata`. *The published SWSI stops at June 2025 (#151); plan names are not collected because some are a person's name (#93); no key.* See its [README](water-supply-indices/README.md) and [AGENTS.md](water-supply-indices/AGENTS.md).
- **`pipelines/irrigated-lands/`** ([#103](https://github.com/CUPIDS-Lab/co-water-data/issues/103), [#161](https://github.com/CUPIDS-Lab/co-water-data/issues/161)) — **built.** Archives the **CDSS irrigated-lands geodatabases** for the South Platte, Arkansas, Rio Grande and Republican basins: a committed record of each upstream zip's size, SHA-256 and `Last-Modified`, plus one row per irrigated parcel per mapped year (1936–2024, depending on the basin: crop, irrigation method, acres, water district, the ditches and wells that serve it) and acres by year, district, crop and irrigation method. DWR replaces these files in place, so the archive record and acreage summary are **dated, append-only snapshots** written whenever the bytes change. Notebook-driven (`irrigated-lands-pipeline.ipynb`) over a tested `irrigated_lands` package that reads the geodatabases with `pyogrio`. Divisions 4–7 and District 47, which have no file on the server, come from DWR REST `structures/parcelusets` (one call per water district, #161), cross-checked against the geodatabase each run. *DWR's parcel ID numbers are published for the geodatabase divisions (#103; the REST divisions follow in #193) but no geometry, and the zips are never stored, because some also hold well-owner names (#93); no key needed.* See its [README](irrigated-lands/README.md) and [AGENTS.md](irrigated-lands/AGENTS.md).
- **`pipelines/groundwater/`** ([#98](https://github.com/CUPIDS-Lab/co-water-data/issues/98)) — **built.** Liberates Colorado **groundwater levels and geophysical logs** from **CO DWR/CDSS** REST: the water-level wells (23,000), their manual water-level measurements, the wells with geophysical logs (about 6,100) and their aquifer picks, with **personal fields removed** (well names, contacts, section, quarters, footage and location strings are never requested). Wells on a DWR published monitoring network (`publicationName` set, 1,813) keep full coordinates; every other well is rounded to 0.01° under `GOVERNANCE.md` §Personal information in public agency records. `receipt`/`permit`, `wdid` and `usgsSiteId` join to well permits, water rights and USGS sites. *The monthly CI holds every well and the measurements and picks modified in the last two years (DWR's limit on those endpoints); each well's full record is a keyed `--mode history` run.* See its [README](groundwater/README.md) and [AGENTS.md](groundwater/AGENTS.md).

> **Publication is gated by QA.** Before any pipeline's data is deposited, its output must clear the bulletproofing + responsible-data checklists. The 2026-06-22 audit ([`audits/qa/2026-06-22-qa-audit.md`](../audits/qa/2026-06-22-qa-audit.md)) found the reservoir output **not yet publish-ready**. Those findings (#38–#41) are now fixed: impossible values are screened out and a reconciliation against Reclamation's published figures runs on every live build. The first Dataverse deposit (#36) still waits on a complete build with a CDSS API key, independent replication and a draft dry run.
