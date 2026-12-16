---
# Versioning
version: "1.0"
status: final
created: 2026-12-16
updated: 2026-12-16
# Provenance
title: "Irrigated lands: the Divisions 4-7, District 47 and new Republican geodatabases, and their cross-check against DWR REST"
doc_type: audit
project: "Colorado Water Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "origin/main @ e956fa0 + the claude/irrigated-lands-fgb-161 branch (live DNR file-server downloads of 2026-12-16; no DWR REST calls)"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "Issue #161: Divisions 4-7 and District 47 for the irrigated-lands pipeline. Follow-up: #247 (the live REST cross-check)."
related:
  - pipelines/irrigated-lands/data/lookups/sources.yaml
  - pipelines/irrigated-lands/src/irrigated_lands/parcel_uses.py
  - pipelines/irrigated-lands/AGENTS.md
  - pipelines/irrigated-lands/docs/data-dictionary.md
  - docs/audits/qa/2026-12-09-irrigated-lands-rest-crosscheck.md
tags: [audit, quality, irrigated-lands, geodatabase, dwr-rest, cross-check]
---

# Irrigated lands: Divisions 4-7, District 47 and the new Republican file (2026-12-16)

## How the files were found

The DNR file server's public folder page, `https://dnrftp.state.co.us/CDSS/GIS/`, is CrushFTP and builds its file list with JavaScript, so a plain GET of the folder shows no file names. The page makes two anonymous requests:

1. `GET https://dnrftp.state.co.us/CDSS/GIS/`, which sets a `currentAuth` cookie;
2. `GET https://dnrftp.state.co.us/WebInterface/function/?command=getXMLListing&path=/CDSS/GIS/&format=JSONOBJ&c2f=<last 4 characters of currentAuth>`, which returns the listing (71 files).

The irrigated-lands files for Divisions 4-7 and District 47 are named `<area>_Irrigated_Lands_FGB.zip`, not `<area>_Irrigated_Lands_gdb.zip` as for Divisions 1-3, so the guessed names returned 404 on 2026-12-09. "FGB" is an ESRI file geodatabase, the same format as the Division 1-3 zips. The pipeline does not list the folder: `sources.yaml` holds fixed URLs, as for Divisions 1-3.

Each area also has a shapefile zip of the same layers (`Div4_Irrig_Shapefiles.zip` through `Div7_Irrig_Shapefiles.zip`, `Dist47_Irrigated_Lands_Shapefiles.zip`). They are not archived; the geodatabases were readable, so no shapefile reader was added.

The Republican file changed too. The CDSS Division 1 page now links `Republican_Irrigated_FGB.zip` (server date 2026-04-08; "includes all years 2010, 2015-2025") and no longer links `Republican_Irrigated_Lands_gdb.zip` (2025-06-10), which the pipeline read until now. `republican` now points at the new file.

## The files

Each zip was downloaded once, with the pipeline's User-Agent, and read by the pipeline's own `fetch.archive_zip` (the same path as Divisions 1-3).

| Archive | File | Bytes | Last-Modified | `.gdb` | sha256 (first 12) |
| --- | --- | --: | --- | --- | --- |
| `div4` | `Div4_Irrigated_Lands_FGB.zip` | 14,345,938 | 2026-04-24 | `GRDSS.gdb` | `98b5b0d7554e` |
| `div5` | `Div5_Irrigated_Lands_FGB.zip` | 14,024,575 | 2026-06-05 | `CRDSS.gdb` | `a466f5e340ea` |
| `div6` | `Div6_Irrigated_Lands_FGB.zip` | 4,562,909 | 2026-04-24 | `YRDSS.gdb` | `0e39e0e9ef66` |
| `div7` | `Div7_Irrigated_Lands_FGB.zip` | 19,392,850 | 2026-04-24 | `SJDSS.gdb` | `65ba4c15f765` |
| `dist47` | `Dist47_Irrigated_Lands_FGB.zip` | 16,781,130 | 2026-04-24 | `Dist47_Irrigated_Lands.gdb` | `6dee1a6a5bf5` |
| `republican` | `Republican_Irrigated_FGB.zip` | 66,763,092 | 2026-04-08 | `Republican_Irrigated_FGB.gdb` | `6262e885ab4f` |

Every `.gdb` sits at the zip root.

## Layers, years and rows

| Archive | Irrigated-lands layers | Years | Rows | Other layers | Water districts |
| --- | --: | --- | --: | --- | --- |
| `div4` | 6 | 2000, 2005, 2010, 2015, 2020, 2023 | 58,731 | none | 28, 40, 41, 42, 59, 60, 61, 62, 63, 68, 73 |
| `div5` | 6 | 2000, 2005, 2010, 2015, 2020, 2023 | 57,872 | none | 36, 37, 38, 39, 45, 50, 51, 52, 53, 70, 72 |
| `div6` | 6 | 2000, 2005, 2010, 2015, 2020, 2023 | 13,121 | none | 43, 44, 54, 55, 56, 57, 58 |
| `div7` | 6 | 2000, 2005, 2010, 2015, 2020, 2023 | 35,590 | none | 29, 30, 31, 32, 33, 34, 46, 69, 71, 77, 78 |
| `dist47` | 22 | 1952, 1956, 1976, 1987, 2001, 2005, 2010-2025 | 26,951 | none | 47 |
| `republican` | 12 | 2010, 2015-2025 | 72,776 | `Repub_Wells_<year>` (12), `Repub_Ditches_<year>` (12) | 49, 64, 65 |

Rows per year:

- `div4`: 9,669 / 10,084 / 9,489 / 10,568 / 10,217 / 8,704 (2000 … 2023)
- `div5`: 9,387 / 10,989 / 9,186 / 10,053 / 9,822 / 8,435
- `div6`: 2,348 / 2,155 / 2,227 / 2,305 / 1,968 / 2,118
- `div7`: 6,280 / 5,896 / 6,207 / 6,399 / 5,700 / 5,108
- `dist47`: 932 (1952) to 1,688 (2016); 811 in 2025
- `republican`: 7,489 (2010) to 4,470 (2025)

Division 6's file holds no District 47 parcels, so `div6` and `dist47` don't overlap and `irrigated_acres` can add them.

## Fields and the mapping

Every irrigated-lands layer in the six files carries all 38 configured columns (`CAL_YEAR`, `DIV`, `DISTRICT`, `PARCEL_ID`, `MASTER_ID`, `CROP_TYPE`, `CROP_SRC`, `IRRIG_TYPE`, `ACRES`, `SW_WDID1`-`9`, `GW_ID1`-`20`), with the same names and meanings as Divisions 1-3, so the existing mapping (`schema.PARCEL_RENAME`) applies unchanged. No field was renamed or added to the output.

Differences, none of which reaches the output:

- Extra fields, not read: `PERENNIAL`, `GW_TYPE1`-`20`, `GW_CLASS1`-`20`, `IRR`, `GWZONE`, `FARM_UNIT`, `COMMENTS`, `Shape_Length`/`Shape_Area` (spelled `SHAPE_*` in older layers).
- `ORIG_FID` on `Div6_Irrig_2020` and `Div7_Irrig_2023` only.
- `Repub_Irrig_2023` has 3D polygons (`MultiPolygon Z`). Geometry is not read.

## Personal information (GOVERNANCE.md, #93)

- No owner, parcel-name or address field in any irrigated-lands layer. `PARCEL_ID` and `MASTER_ID` are DWR's ID numbers and are published, as for Divisions 1-3.
- The only rule-2 field in the Divisions 4-7 and District 47 files is the free-text `COMMENTS` (one per layer), which is not read (#142). These files have no well or ditch layers.
- The Republican file holds `Repub_Wells_<year>` layers with `WELL_NAME` and `UTM_X`/`UTM_Y`, and `Repub_Ditches_<year>` layers with `str_name` and `utm_x`/`utm_y`. They don't match the layer pattern and are never opened. The audit lists them under "fields not read".
- As before, the zips are streamed to a temporary directory outside the repository and deleted after reading.

## Data-quality findings

- **`CAL_YEAR` disagrees with the layer year on 241 rows**: 227 parcels of `Div5_Irrig_2023` say 0 (Districts 36, 37, 39, 45, 51, 72); 4 parcels of `Div7_Irrig_2000` say 2020 and 1 of `Div7_Irrig_2023` says 2003; 9 Republican rows say 0 or the following year. `cal_year` comes from the layer name; `source_cal_year` keeps the attribute.
- **`PARCEL_ID`** is never 0 and never repeated within a layer in the Divisions 4-7 and District 47 files. In Division 5 the same number recurs in other years' layers. The Republican file has 6 rows with `PARCEL_ID` 0 and two numbers that each appear twice (2017, 2020).
- **`MASTER_ID`** is blank on 409 Divisions 4-7 rows and 0 on 232.
- **`IRRIG_TYPE` `UNKNOWN`** on 62 Division 7 rows (new to the table).
- **Coverage.** Every Divisions 4-7 and District 47 year maps all of its districts (the audit flags none as partial).
- **The Republican swap.** 2010 and 2018-2024 are identical to the old file. 2015 changed (6,420 parcels and 559,952 acres; was 6,486 and 562,400), 2016 and 2017 changed by a few parcels (+143 and +21 acres), and 2025 is new (4,470 parcels, 517,848 acres). Same layer names and fields, so it was a drop-in.
- Divisions 1-3 and `republican_shapefiles` were downloaded again for the snapshot: same sha256 as 2026-12-09, and the same acreage rows.

## The snapshot

The tables were built with `clean.run` from the ten zips (the full live GIS side, without the REST pull) and the pair `gis_archive_2026-12-16.csv` (10 rows) and `irrigated_acres_2026-12-16.csv` (6,674 rows) was written with `snapshots.write_pair`. Changed since the 2026-12-09 snapshot: `div4`, `div5`, `div6`, `div7`, `dist47` (new) and `republican` (new file). `irrigated_parcels` has 1,018,972 rows (822,295 on 2026-12-09).

## Cross-check against DWR REST `structures/parcelusets`

The REST tables need DWR REST calls, and the shared DWR key's daily limit was in use by another pull on 2026-12-16 and 2026-12-17, so **no DWR REST call was made**. Two offline checks instead:

**Parcel by parcel, on the committed REST rows.** The ten trimmed real REST rows in `tests/fixtures/rest/publish/` (pulled 2026-12-09/10) were matched against the full live geodatabases on (ditch WDID, year, parcel ID), in the years both map, with `parcel_uses.crosscheck_divisions`:

| Division | District | Years compared | REST rows compared | Agree (total and prorated acres within 0.1%) | REST `calYear` 0 rows matched |
| --: | --: | --- | --: | --: | --: |
| 5 | 72 | 2020 | 3 | 3 | 2 of 2, to `Div5_Irrig_2023` parcels with `CAL_YEAR` 0 |
| 6 | 47 | 1952, 2020 | 5 | 5 | none in the sample |

Crop and irrigation method matched on all ten. So the REST `parcelId` is the geodatabase `PARCEL_ID` in Divisions 4-7 too, and REST `calYear` 0 is the geodatabase's `CAL_YEAR` attribute, not a separate undated set (in Division 5 the REST year-0 districts are exactly the six districts with `CAL_YEAR` 0 parcels). Division 6's REST year-0 rows (Districts 43, 44, 54-58) have no `CAL_YEAR` 0 parcel in the Division 6 file, which DWR last changed on 2026-04-24, while those REST rows were modified 2026-06-30; DWR's database may hold a newer Division 6 parcel set than the file.

**Totals, against the 2026-12-09 REST pull.** The geodatabases' 2020 acres of ditch-served parcels (any `SW_WDID`) against the REST 2020 prorated acres recorded in `2026-12-09-irrigated-lands-rest-crosscheck.md`:

| Division | Geodatabase, 2020 | REST, 2020 | Difference |
| --: | --: | --: | --: |
| 4 | 275,247 | 275,246 | 0.0% |
| 5 | 216,802 | 216,801 | 0.0% |
| 6 (with District 47) | 186,002 | 185,986 | 0.01% |
| 7 | 167,104 | 167,104 | 0.0% |

Years only one side maps: REST has 2025 in Divisions 4-7 and 2003 in Division 7 (probably the one `Div7_Irrig_2023` parcel whose `CAL_YEAR` is 2003); the files stop at 2023.

**The full check** runs in the audit of every live run that pulls REST (`rest_crosscheck_divisions` in `data/audit/audit.json`, table "REST against the Divisions 4-7 geodatabases" in the summary). Run it, and record the results, in #247:

```bash
cd pipelines/irrigated-lands
CDSS_API_KEY=<key> uv run python -m irrigated_lands.pipeline --mode live --fresh --no-snapshot
```

## What remains

- The live parcel-by-parcel cross-check of all of Divisions 4-7 (#247).
- Why 2023 (files and REST) and 2025 (REST) sum lower than 2020 in every division; carried over from 2026-12-09.
