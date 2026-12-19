# AGENTS.md — irrigated-lands pipeline

The architecture brief. Read this before changing what is downloaded, the columns read, the output columns or the snapshots.

## What this project is

Issue [#103](https://github.com/CUPIDS-Lab/co-water-data/issues/103) of the DWR data-liberation epic (#104): the CDSS irrigated-lands geodatabases, archived as checksums and dated snapshots, with person-free parcel attributes and acreage summaries. Issue [#161](https://github.com/CUPIDS-Lab/co-water-data/issues/161) added Divisions 4–7 (District 47 included) first from DWR REST `structures/parcelusets`, then (2026-12-16) from their own geodatabases, so the files now cover Divisions 1–7, District 47 and the Republican River basin. The REST pull is kept as `parcel_uses` and as a parcel-by-parcel cross-check.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                               # offline
uv run python -m irrigated_lands.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m irrigated_lands.pipeline --mode live --fresh  # ten zips, ~1.25 GB, discarded after reading; ~42 REST calls
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | The ten zips, the layer-name pattern, the attribute columns read; the REST endpoint, divisions, cross-check districts and fields (`rest:`) |
| `src/irrigated_lands/sources.py` | `Artifact` + `discover()`; the column list goes through `personal_info.check_fields` |
| `src/irrigated_lands/fetch.py` | Stream each zip to a temp dir outside the repo, sha256 it, extract, delete; `manifest.json` |
| `src/irrigated_lands/parsers.py` | `pyogrio` over `/vsizip/`: find the `.gdb`, list `*_Irrig_<year>` layers, read selected attributes; report personal fields not read |
| `src/irrigated_lands/parcel_uses.py` | Divisions 4–7: one `wdid=<WD>*` call per water district, pages to `data/original/parcel_uses/<purpose>/`, `manifest.json`, 404 = empty, 403 = stop; `parcel_uses` and `parcel_use_acres`; `crosscheck()` against the geodatabase, `crosscheck_divisions()` per division |
| `src/irrigated_lands/schema.py` | Columns, keys, required fields, types, `validate()` |
| `src/irrigated_lands/clean.py` | Five CSVs + `provenance.csv` (one record per zip and per REST page); division and district names from `co_pipeline_core.reference` |
| `src/irrigated_lands/snapshots.py` | `gis_archive_<date>.csv` + `irrigated_acres_<date>.csv`, exclusive-create, only when a sha256 changed |
| `src/irrigated_lands/audit.py` | Archive table, coverage (partial years), consistency, REST pull and cross-checks (District 3; each of Divisions 4–7), personal fields not read; informational |
| `src/irrigated_lands/pipeline.py` | CLI: retrieve → audit-raw → clean (+ snapshot) → audit → publish; exit 0/1/3 |
| `data/processed/snapshots/` | **Committed**, append-only. Never edit or delete one |

## Design decisions

- **The zip never lands under `data/`.** Several zips hold well layers with `WELL_NAME` and UTM coordinates, and a geodatabase can't select columns before download. So the zip goes to `tempfile.TemporaryDirectory()` (outside the repository), and only the person-free extract is written to `data/original/parcels/` (GOVERNANCE.md rule 1). Don't change this to cache zips in `data/original/`, and don't upload them as CI artifacts.
- **The archive is a record, not a copy.** `gis_archive.csv` (URL, bytes, sha256, `Last-Modified`, retrieval time) is what is kept and committed. The State's file stays the copy of record.
- **Snapshots only on change.** A pair is written when some zip's sha256 differs from the latest committed `gis_archive_*.csv`. The monthly refresh re-downloads everything (~2 minutes) but commits nothing in an unchanged month.
- **Attributes only.** No geometry is read; no published table has coordinates. Reading the layers' shapes would need a decision on rule 3 first.
- **`cal_year` from the layer name.** Eight rows' `CAL_YEAR` attribute disagrees (two Republican rows say 0); `source_cal_year` keeps the attribute.
- **Partial years are flagged, not dropped.** A district counts as mapped at 1,000 acres or more; a year with fewer mapped districts than the basin's fullest year and under 60% of its largest acreage is partial. Division 2's 2003 and 2013–2024 (except 2015, 2020) cover about five of 13 districts.
- **Divisions 4–7 from files and from REST (#161).** Their geodatabases (`<area>_Irrigated_Lands_FGB.zip`) go through the same archive, extract and snapshot path as Divisions 1–3; no shapefile reader was needed (the shapefile zips hold the same layers and are not archived). The REST tables stay: REST maps 2025, which the files don't yet, and gives each parcel's ditches as rows. Division 6's file and District 47's file don't overlap (no District 47 parcels in the Division 6 file), so `irrigated_acres` can sum them.
- **Divisions 4–7 by water-district wildcard (#161).** `structures/parcelusets` requires `wdid` but takes `wdid=47*`, so a district is one call (page size 100,000; the largest, District 72, is 37,813 rows). `fields=` leaves out `structureName` (which `parcel_uses.fields()` refuses) and includes `parcelId` (#193); `minimize()` drops any column not requested before a page is written. Districts come from the `waterdistrict` reference table, so a new district is picked up without editing the YAML.
- **REST rows are per parcel per ditch.** `acresProrated` is the parcel's acres split evenly over its surface-water WDIDs (`assocSwWdid` is that count, published as `sw_wdid_count`); `acresTotal` is the whole parcel. Parcels served only by wells are absent. `cal_year` 0 is kept as published.
- **A failed district fails the table.** A 404 is recorded as zero records; a 403 (daily limit) stops the pull and writes `data/audit/fetch_errors_rest.json`, and `parcel_uses.load()` raises `MissingDistricts`, so `parcel_uses` is not built from a partial pull (exit 1). The REST pull shares the daily `CDSS_API_KEY` limits with the other DWR pipelines in the monthly refresh.
- **Cross-check each run.** `crosscheck_districts` (District 3) are pulled to `data/original/parcel_uses/crosscheck/` and matched parcel by parcel with the geodatabase on (ditch WDID, year, parcel ID) in the audit (`rest_crosscheck` in `audit.json`); they are not published. The published Divisions 4–7 pull is matched the same way against their geodatabases, one division at a time (`rest_crosscheck_divisions`). Only years both sides map are compared (REST has 2025; the files stop at 2023). REST `calYear` 0 rows are matched on (ditch WDID, parcel ID) to parcels whose `CAL_YEAR` attribute is 0: in Division 5 these are 2023-layer parcels.
- **`republican_shapefiles` is hashed, not read.** It holds the same `Repub_Irrig_<year>` layers as the Republican geodatabase.
- **`republican` is `Republican_Irrigated_FGB.zip` (2026-12-16).** The CDSS Division 1 page links it instead of `Republican_Irrigated_Lands_gdb.zip` (server date 2025-06-10). Same layer names and fields; it adds 2025 and revises a few 2015–2017 parcels. The archive name stays `republican`, so the snapshot records the change of file as a changed sha256.

## Survey notes (2026-12-09)

- Working URLs: `https://dnrftp.state.co.us/CDSS/GIS/{Div1,Div2,Div3,Republican}_Irrigated_Lands_gdb.zip` and `Republican_Shapefiles.zip` (found through the OpenWaterFoundation repositories). `Div4`–`Div7` and `Dist47` under the same pattern return 404. `cdss.colorado.gov`, which links per-year shapefiles for every division, answers 403 to scripts. The 2015 data.colorado.gov entries in #103 point at retired hosts.
- Division 2's geodatabase is nested (`Div2_Irrigated_Lands_FGB/ARKDSS.gdb`); the others sit at the zip root. Division 3's 851 MB is mostly RGDSS model layers (native vegetation, soils, model grid); its 17 irrigated-lands layers are a small part.
- Layer metadata (`maps.dnrgis.state.co.us/metadata/Div3_Irrig_2020.html`): NAD83 UTM zone 13N; no access or use limitations; no warranty; informational, not a Water Court source.
- The REST endpoint `structures/parcelusets` returns the same parcels per WDID (crop, irrigation method, prorated acres) and requires `wdid`, but a water-district wildcard (`wdid=47*`) works, so Divisions 4–7 are 41 calls. Keyed limits from the response headers: 2,000 requests and 5,000,000 rows a day (`X-Rate-Request-Limit`, `X-Rate-Row-Limit`). On 2026-12-09 the pull hit `Exceeded Daily Data Limit` at the 42nd call (the shared key had been used by other pipelines that day).
- Cross-check, District 3 (#161, 2026-12-09): 69,339 REST rows; 501 of 501 ditch-years agree with the Division 1 geodatabase within 0.1%, with equal parcel counts. Parcel by parcel (#193, evening): all 15,309 rows of the first page match a geodatabase parcel on (ditch WDID, year, `parcelId` = `PARCEL_ID`) with equal acres, crop and method. This time District 3 came back in 5 pages of about 15,300 rows although `pageSize` was 100,000 (the fetch follows `PageCount`, so only the call count changes), and the shared key hit `Exceeded Daily Data Limit` on page 2. `assocGwWdid` was 0 on every District 3 row, and well-only parcels are absent from REST.

## Survey notes (2026-12-16, #161)

- **How the Divisions 4–7 and District 47 URLs were found.** The file server's public folder page, `https://dnrftp.state.co.us/CDSS/GIS/`, is CrushFTP and loads its file list with JavaScript. The page first sets a `currentAuth` cookie (an anonymous GET of `/CDSS/GIS/`), then makes an anonymous GET of `https://dnrftp.state.co.us/WebInterface/function/?command=getXMLListing&path=/CDSS/GIS/&format=JSONOBJ&c2f=<last 4 characters of currentAuth>`, which returned 71 files. The irrigated-lands names for Divisions 4–7 and District 47 end in `_FGB.zip`, so the `_gdb.zip` guesses 404'd. The pipeline does not list the folder; it uses the fixed URLs in `sources.yaml`.
- Files (2026-12-16; bytes, `Last-Modified`): `Div4_Irrigated_Lands_FGB.zip` (14,345,938; 2026-04-24), `Div5_Irrigated_Lands_FGB.zip` (14,024,575; 2026-06-05), `Div6_Irrigated_Lands_FGB.zip` (4,562,909; 2026-04-24), `Div7_Irrigated_Lands_FGB.zip` (19,392,850; 2026-04-24), `Dist47_Irrigated_Lands_FGB.zip` (16,781,130; 2026-04-24), `Republican_Irrigated_FGB.zip` (66,763,092; 2026-04-08). Each `.gdb` sits at the zip root: `GRDSS.gdb`, `CRDSS.gdb`, `YRDSS.gdb`, `SJDSS.gdb`, `Dist47_Irrigated_Lands.gdb`, `Republican_Irrigated_FGB.gdb`. Shapefile zips of the same layers (`Div4_Irrig_Shapefiles.zip` … `Dist47_Irrigated_Lands_Shapefiles.zip`) are not archived.
- Every irrigated-lands layer matches `<prefix>_Irrig_<year>` and carries every configured column. Extra fields, not read: `PERENNIAL`, `GW_TYPE*`, `GW_CLASS*`, `IRR`, `GWZONE`, `FARM_UNIT`, `COMMENTS`, `Shape_*`; `ORIG_FID` on `Div6_Irrig_2020` and `Div7_Irrig_2023`. The only rule-2 field in the Divisions 4–7 and District 47 files is `COMMENTS`; they have no well or ditch layers. The Republican file adds `Repub_Wells_<year>` (`WELL_NAME`, `UTM_X`/`UTM_Y`) and `Repub_Ditches_<year>` (`str_name`, `utm_x`/`utm_y`) layers, which are not opened.
- `CAL_YEAR` 0 on 227 parcels of `Div5_Irrig_2023` (Districts 36, 37, 39, 45, 51, 72); `CAL_YEAR` 2020 on 4 parcels of `Div7_Irrig_2000` and 2003 on 1 of `Div7_Irrig_2023`. `MASTER_ID` blank on 409 Divisions 4–7 rows. `PARCEL_ID` is never 0 or repeated within a layer in these files, and in Division 5 the same `PARCEL_ID` recurs across years.
- Details, counts and the cross-check: `docs/audits/qa/2026-12-16-irrigated-lands-divisions-4-7-files.md`.


## Survey notes (2026-12-19, #247)

- First live run of the Divisions 4–7 cross-check: ten zips, 41 publish districts and District 3, 42 keyed REST calls, no fetch errors.
- One REST row had no acres (District 61, ditch `6100574`, 2025, parcel `46112984`, modified 2026-12-15) and stopped `parcel_uses` from building. `build_parcel_uses` now leaves such rows out and the audit names them (`rest_rows_without_acres`); any other null still fails.
- Per division (rows compared / agree / only in the file / only in REST): 4: 69,632 / 69,632 / 0 / 0; 5: 63,875 / 63,866 / 0 / 0; 6 with District 47: 44,587 / 44,587 / 12 / 2,311 (all 2025 rows of Districts 43, 44, 54–58, which the Division 6 file does not map); 7: 38,489 / 38,483 / 7 / 0. District 3 against Division 1: 69,339 / 69,339.
- `(wdid, cal_year, parcel_id)` is unique on all 244,106 rows.
- Details: `docs/audits/qa/2026-12-19-irrigated-lands-rest-crosscheck-divisions-4-7.md`.
## Test coverage

Offline, from trimmed real geodatabases (attributes only; free text blanked; parcel ids as DWR publishes them, restored from the live zips on 2026-12-09; Division 5, District 47 and the new Republican file trimmed from the live zips of 2026-12-16 to the parcels in the REST test pages; written with GDAL's OpenFileGDB driver): `test_parsers` (root and nested `.gdb`, the Divisions 4–7 FGB zips, `CAL_YEAR` 0 on Division 5's 2023 layer, only `*_Irrig_*` layers, parcel ids read as published), `test_sources` (ten zips, the FGB file names, a name or parcel column can't be configured), `test_pipeline_integration` (demo end to end, layer year, id lists, parcel ids as whole numbers, summary sums, archive record vs manifest, snapshot only on change), `test_snapshots` (append-only, change detection), `test_audit` (partial years, unread personal fields), `test_personal_info` (GOVERNANCE.md rule 6; no zip under `data/`), `test_disclaimer` (#92), `test_parcel_uses` (Divisions 4–7 and District 47 requested, wildcard URL, no `structureName`, `parcelId` requested (#193), 404 recorded as empty, 403 stops and fails the load, tables build and add up, a row with no acres left out and named, `cal_year` 0 kept, parcel-by-parcel cross-check agreement and disagreement, years only one side maps, cross-check page with real parcel ids, audit section, each division against its geodatabase (District 47 and District 72 pages against the trimmed files, `calYear` 0 matched to the 2023 layer); trimmed real pages in `tests/fixtures/rest/`).

## Known limitations

- The Divisions 4–7 files stop at 2023; REST also maps 2025. REST omits well-only parcels; the files include them.
- The live cross-check of Divisions 4–7 (2026-12-19, #247) agrees on 216,568 of 216,583 matched rows; the 15 that differ are DWR's per-ditch share on six- and seven-ditch parcels (0.1–0.3%). DWR's prorating rule is undocumented.
- Division 6 REST rows with `calYear` 0 (Districts 43, 44, 54–58) have no `CAL_YEAR` 0 parcel in the Division 6 file; most match 2023-layer parcels and repeat REST's own 2023 rows, so they must not be added to any year (#247).
- REST serves no rows for District 43 ditches `4302619`, `4302620`, `4302621`, which the Division 6 file has.
- REST carries `parcelId` but no `MASTER_ID`, so a Division 4–7 parcel can't be followed across years (#193).
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step.
