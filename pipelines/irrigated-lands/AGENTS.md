# AGENTS.md — irrigated-lands pipeline

The architecture brief. Read this before changing what is downloaded, the columns read, the output columns or the snapshots.

## What this project is

Issue [#103](https://github.com/CUPIDS-Lab/co-water-data/issues/103) of the DWR data-liberation epic (#104): the CDSS irrigated-lands geodatabases for Divisions 1–3 and the Republican River basin, archived as checksums and dated snapshots, with person-free parcel attributes and acreage summaries. Issue [#161](https://github.com/CUPIDS-Lab/co-water-data/issues/161) adds Divisions 4–7 (District 47 included) from DWR REST `structures/parcelusets`.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                               # offline
uv run python -m irrigated_lands.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m irrigated_lands.pipeline --mode live --fresh  # five zips, ~1.2 GB, discarded after reading; ~42 REST calls
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | The five zips, the layer-name pattern, the attribute columns read; the REST endpoint, divisions, cross-check districts and fields (`rest:`) |
| `src/irrigated_lands/sources.py` | `Artifact` + `discover()`; the column list goes through `personal_info.check_fields` |
| `src/irrigated_lands/fetch.py` | Stream each zip to a temp dir outside the repo, sha256 it, extract, delete; `manifest.json` |
| `src/irrigated_lands/parsers.py` | `pyogrio` over `/vsizip/`: find the `.gdb`, list `*_Irrig_<year>` layers, read selected attributes; report personal fields not read |
| `src/irrigated_lands/parcel_uses.py` | Divisions 4–7: one `wdid=<WD>*` call per water district, pages to `data/original/parcel_uses/<purpose>/`, `manifest.json`, 404 = empty, 403 = stop; `parcel_uses` and `parcel_use_acres`; `crosscheck()` against the geodatabase |
| `src/irrigated_lands/schema.py` | Columns, keys, required fields, types, `validate()` |
| `src/irrigated_lands/clean.py` | Five CSVs + `provenance.csv` (one record per zip and per REST page); division and district names from `co_pipeline_core.reference` |
| `src/irrigated_lands/snapshots.py` | `gis_archive_<date>.csv` + `irrigated_acres_<date>.csv`, exclusive-create, only when a sha256 changed |
| `src/irrigated_lands/audit.py` | Archive table, coverage (partial years), consistency, REST pull and cross-check, personal fields not read; informational |
| `src/irrigated_lands/pipeline.py` | CLI: retrieve → audit-raw → clean (+ snapshot) → audit → publish; exit 0/1/3 |
| `data/processed/snapshots/` | **Committed**, append-only. Never edit or delete one |

## Design decisions

- **The zip never lands under `data/`.** Several zips hold well layers with `WELL_NAME` and UTM coordinates, and a geodatabase can't select columns before download. So the zip goes to `tempfile.TemporaryDirectory()` (outside the repository), and only the person-free extract is written to `data/original/parcels/` (GOVERNANCE.md rule 1). Don't change this to cache zips in `data/original/`, and don't upload them as CI artifacts.
- **The archive is a record, not a copy.** `gis_archive.csv` (URL, bytes, sha256, `Last-Modified`, retrieval time) is what is kept and committed. The State's file stays the copy of record.
- **Snapshots only on change.** A pair is written when some zip's sha256 differs from the latest committed `gis_archive_*.csv`. The monthly refresh re-downloads everything (~2 minutes) but commits nothing in an unchanged month.
- **Attributes only.** No geometry is read; no published table has coordinates. Reading the layers' shapes would need a decision on rule 3 first.
- **`cal_year` from the layer name.** Eight rows' `CAL_YEAR` attribute disagrees (two Republican rows say 0); `source_cal_year` keeps the attribute.
- **Partial years are flagged, not dropped.** A district counts as mapped at 1,000 acres or more; a year with fewer mapped districts than the basin's fullest year and under 60% of its largest acreage is partial. Division 2's 2003 and 2013–2024 (except 2015, 2020) cover about five of 13 districts.
- **Divisions 4–7 by water-district wildcard (#161).** `structures/parcelusets` requires `wdid` but takes `wdid=47*`, so a district is one call (page size 100,000; the largest, District 72, is 37,813 rows). `fields=` leaves out `structureName` (which `parcel_uses.fields()` refuses) and includes `parcelId` (#193); `minimize()` drops any column not requested before a page is written. Districts come from the `waterdistrict` reference table, so a new district is picked up without editing the YAML.
- **REST rows are per parcel per ditch.** `acresProrated` is the parcel's acres split evenly over its surface-water WDIDs (`assocSwWdid` is that count, published as `sw_wdid_count`); `acresTotal` is the whole parcel. Parcels served only by wells are absent. `cal_year` 0 is kept as published.
- **A failed district fails the table.** A 404 is recorded as zero records; a 403 (daily limit) stops the pull and writes `data/audit/fetch_errors_rest.json`, and `parcel_uses.load()` raises `MissingDistricts`, so `parcel_uses` is not built from a partial pull (exit 1). The REST pull shares the daily `CDSS_API_KEY` limits with the other DWR pipelines in the monthly refresh.
- **Cross-check each run.** `crosscheck_districts` (District 3) are pulled to `data/original/parcel_uses/crosscheck/` and matched parcel by parcel with the geodatabase on (ditch WDID, year, parcel ID) in the audit (`rest_crosscheck` in `audit.json`); they are not published.
- **`republican_shapefiles` is hashed, not read.** It holds the same `Repub_Irrig_<year>` layers as the Republican geodatabase.

## Survey notes (2026-12-09)

- Working URLs: `https://dnrftp.state.co.us/CDSS/GIS/{Div1,Div2,Div3,Republican}_Irrigated_Lands_gdb.zip` and `Republican_Shapefiles.zip` (found through the OpenWaterFoundation repositories). `Div4`–`Div7` and `Dist47` under the same pattern return 404. `cdss.colorado.gov`, which links per-year shapefiles for every division, answers 403 to scripts. The 2015 data.colorado.gov entries in #103 point at retired hosts.
- Division 2's geodatabase is nested (`Div2_Irrigated_Lands_FGB/ARKDSS.gdb`); the others sit at the zip root. Division 3's 851 MB is mostly RGDSS model layers (native vegetation, soils, model grid); its 17 irrigated-lands layers are a small part.
- Layer metadata (`maps.dnrgis.state.co.us/metadata/Div3_Irrig_2020.html`): NAD83 UTM zone 13N; no access or use limitations; no warranty; informational, not a Water Court source.
- The REST endpoint `structures/parcelusets` returns the same parcels per WDID (crop, irrigation method, prorated acres) and requires `wdid`, but a water-district wildcard (`wdid=47*`) works, so Divisions 4–7 are 41 calls. Keyed limits from the response headers: 2,000 requests and 5,000,000 rows a day (`X-Rate-Request-Limit`, `X-Rate-Row-Limit`). On 2026-12-09 the pull hit `Exceeded Daily Data Limit` at the 42nd call (the shared key had been used by other pipelines that day).
- Cross-check, District 3 (#161, 2026-12-09): 69,339 REST rows; 501 of 501 ditch-years agree with the Division 1 geodatabase within 0.1%, with equal parcel counts. Parcel by parcel (#193, evening): all 15,309 rows of the first page match a geodatabase parcel on (ditch WDID, year, `parcelId` = `PARCEL_ID`) with equal acres, crop and method. This time District 3 came back in 5 pages of about 15,300 rows although `pageSize` was 100,000 (the fetch follows `PageCount`, so only the call count changes), and the shared key hit `Exceeded Daily Data Limit` on page 2. `assocGwWdid` was 0 on every District 3 row, and well-only parcels are absent from REST.
- Still unchecked: direct URLs for the Divisions 4–7 per-year shapefile zips on `cdss.colorado.gov` (403 to scripts; needs a person with a browser). With them, the zips could be archived and checksummed like Divisions 1–3.

## Test coverage

Offline, from trimmed real geodatabases (attributes only; free text blanked; parcel ids as DWR publishes them, restored from the live zips on 2026-12-09; written with GDAL's OpenFileGDB driver): `test_parsers` (root and nested `.gdb`, only `*_Irrig_*` layers, parcel ids read as published), `test_sources` (five zips, a name or parcel column can't be configured), `test_pipeline_integration` (demo end to end, layer year, id lists, parcel ids as whole numbers, summary sums, archive record vs manifest, snapshot only on change), `test_snapshots` (append-only, change detection), `test_audit` (partial years, unread personal fields), `test_personal_info` (GOVERNANCE.md rule 6; no zip under `data/`), `test_disclaimer` (#92), `test_parcel_uses` (Divisions 4–7 and District 47 requested, wildcard URL, no `structureName`, `parcelId` requested (#193), 404 recorded as empty, 403 stops and fails the load, tables build and add up, `cal_year` 0 kept, parcel-by-parcel cross-check agreement and disagreement, cross-check page with real parcel ids, audit section; trimmed real pages in `tests/fixtures/rest/`).

## Known limitations

- Divisions 4–7 and District 47 come from REST, not files: there is no checksummed archive record or dated snapshot for them, and well-only parcels are missing. Their shapefile zips' direct URLs are still unknown (#161).
- REST carries `parcelId` but no `MASTER_ID`, so a Division 4–7 parcel can't be followed across years (#193).
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step.
