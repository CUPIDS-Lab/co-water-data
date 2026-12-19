# Data dictionary: irrigated-lands

Every table is in `data/processed/`. Column names are snake_case renamings of the CDSS geodatabase fields. Blank means the source left the field empty. Every row carries `run_id` (the UTC start of the run, plus the GitHub Actions run id in CI).

The source is the set of CDSS irrigated-lands geodatabases on the DNR file server (`https://dnrftp.state.co.us/CDSS/GIS/`), one zip per decision support system: South Platte (SPDSS, Division 1), Arkansas (ArkDSS, Division 2), Rio Grande (RGDSS, Division 3), Gunnison (GRDSS, Division 4), Colorado (CRDSS, Division 5), Yampa/White (YRDSS, Division 6), San Juan/Dolores (SJDSS, Division 7), the Republican River basin (RRDSS, part of Division 1) and the North Platte (District 47, part of Division 6). Each holds one polygon layer per mapped year, `<prefix>_Irrig_<year>`, with the same fields. The State describes these layers as informational, not a primary source for Water Court.

`parcel_uses.csv` and `parcel_use_acres.csv` hold Divisions 4–7 (District 47 included) a second way, from DWR's REST endpoint `structures/parcelusets` (`https://dwr.state.co.us/Rest/GET/api/v2/structures/parcelusets/`): the same parcels from the same database, one row per parcel per ditch, one call per water district (#161). The audit matches them parcel by parcel with the geodatabases.

## `irrigated_parcels.csv` (no key: `parcel_id` is 0 or repeated on 10 rows)

One row per irrigated parcel per mapped year. Attributes and DWR's parcel ID numbers; no geometry.

| Column | Type | Meaning |
| --- | --- | --- |
| `region` | text | The archive the row came from: `div1`…`div7`, `dist47` (North Platte, Division 6), `republican` (Division 1). `div6` and `dist47` don't overlap |
| `layer` | text | The geodatabase layer, e.g. `Div1_Irrig_2020` |
| `cal_year` | integer | The mapped year, from the layer name |
| `source_cal_year` | integer | The layer's own `CAL_YEAR` attribute; disagrees with `cal_year` on 241 rows (2026-12-16): 227 parcels of `Div5_Irrig_2023` say 0, 9 Republican rows say 0 or the next year, 5 Division 7 rows say 2020 or 2003. REST `calYear` 0 matches the Division 5 ones (see `parcel_uses.cal_year`) |
| `division` | integer | DWR water division (`DIV`) |
| `water_district` | integer | DWR water district (`DISTRICT`) |
| `parcel_id` | integer | DWR's parcel ID number for that year's layer (`PARCEL_ID`), e.g. `10800001`: division, district, then a sequence within the layer. A GIS sequence number, not a county assessor parcel number. Unique within a layer except 6 rows with `0` and two numbers that each appear twice (`Repub_Irrig_2017`, `Repub_Irrig_2020`), all Republican (checked against the live zips on 2026-12-16). In the Divisions 4–7 files the same number can recur in other years' layers |
| `master_id` | integer | DWR's `MASTER_ID`: the same field across mapped years, and the key of the geodatabases' ditch-to-parcel and well-to-parcel tables. Use it to follow one field from year to year. Repeats within a year when DWR maps one field as several parcels (21,929 rows); `0` on 1,636 rows (1,403 Arkansas, mostly before 2000; 225 Division 7) and blank on 418 (409 in Divisions 4–7), 2026-12-16. Stored as a float in some Arkansas layers; written as a whole number |
| `crop_type` | text | Crop (`CROP_TYPE`), e.g. `ALFALFA`, `GRASS_PASTURE`, `CORN`, `NO_CROP` (mapped as irrigated land with no crop that year). The Divisions 4–7 files also use `CORN_GRAIN`, `ORCHARD_WITH_COVER`, `ORCHARD_WO_COVER`, `BLUEGRASS`, `GRAPES`, `SOD_FARM` and others; District 47 is all `GRASS_PASTURE` |
| `crop_source` | text | How the crop was identified (`CROP_SRC`), e.g. `NASS`, `SAT` (satellite), `INTERP` (interpolated between mapped years), `FIELD` |
| `irrig_type` | text | Irrigation method (`IRRIG_TYPE`): `FLOOD`, `SPRINKLER`, `FURROW`, `DRIP`, `GATED_PIPE`, `DRY`, `NON_IRRIGATED`, `UNKNOWN` (62 Division 7 rows) |
| `acres` | number | Parcel area in acres (`ACRES`), four decimals |
| `sw_wdids` | text | The surface-water structures (ditches) serving the parcel, `SW_WDID1`…`SW_WDID9`, joined with `;`. Joins to `pipelines/structures/` |
| `gw_ids` | text | The wells serving the parcel, `GW_ID1`…`GW_ID20` (well WDIDs or permit receipts), joined with `;` |

## `irrigated_acres.csv` (key: `region`, `cal_year`, `division`, `water_district`, `crop_type`, `irrig_type`)

The parcels summed. A blank key value is its own group.

| Column | Type | Meaning |
| --- | --- | --- |
| `region`, `cal_year`, `division`, `water_district`, `crop_type`, `irrig_type` | | As above |
| `division_name`, `water_district_name` | text | From the shared DWR reference lookups (`co_pipeline_core.reference`, #94) |
| `parcels` | integer | Parcel rows in the group |
| `acres` | number | Their total acres, two decimals |

**Not every year is a basin total.** Some years map only part of a division (in Division 2, 2003 and 2013–2024 outside 2015 and 2020 cover fewer districts). The audit's coverage table lists them. Compare a district with itself across years, or use the years the audit marks as full coverage.

## `parcel_uses.csv` (no declared key)

Divisions 4–7 only. One row per irrigated parcel per surface-water structure (ditch) that serves it, per mapped year. A parcel served by two ditches is two rows. No geometry and no structure name. `(wdid, cal_year, parcel_id)` was unique on every row checked (District 3, 2026-12-09) and on all 244,106 rows of Divisions 4–7 on 2026-12-19 (#247). It is not yet declared as a key, so the build does not enforce it.

| Column | Type | Meaning |
| --- | --- | --- |
| `division`, `water_district` | integer | DWR water division and district of the ditch (the district is the one queried, `wdid=<district>*`) |
| `wdid` | text | The ditch's seven-digit WDID (`wdid`). Joins to `pipelines/structures/` and to `sw_wdids` in `irrigated_parcels` |
| `cal_year` | integer | The mapped year (`calYear`). **0** is not a year (2,915 rows on 2026-12-09). In Division 5 it is the 2023 layer's parcels whose own `CAL_YEAR` is 0; the Division 6 ones (Districts 43, 44, 54–58; 2,685 rows, all modified January 2025) have no such parcel in the Division 6 file, but 1,953 of them match a 2023-layer parcel on ditch, parcel ID and acres, and 2,352 of their parcel IDs are also in REST's own 2023 rows. **Never add `cal_year` 0 acres to a year's acres**: in Divisions 5 and 6 they largely repeat 2023 (#247) |
| `parcel_id` | integer | DWR's parcel ID number for that year's parcel set (`parcelId`, #193): the same number as the geodatabase `PARCEL_ID` (see `irrigated_parcels.parcel_id`). A parcel served by two ditches carries the same `parcel_id` on both rows. A GIS sequence number, not a county assessor parcel number. REST has no `MASTER_ID`, so a parcel can't be followed across years here |
| `crop_type` | text | Crop (`landUse`), the same vocabulary as `irrigated_parcels`, plus REST-only values such as `CORN_GRAIN`, `ORCHARD_WO_COVER`, `BLUEGRASS` |
| `irrig_type` | text | Irrigation method (`irrigType`): `FLOOD`, `SPRINKLER`, `FURROW`, `GATED_PIPE`, `DRIP`, `UNKNOWN` |
| `acres_prorated` | number | The parcel's acres divided by `sw_wdid_count` (`acresProrated`), four decimals. **Sum this column**: each parcel's acres then count once. Never null: a row DWR serves with no acres is left out and named in the audit (`rest_rows_without_acres`; one on 2026-12-19, #247) |
| `acres_total` | number | The whole parcel's acres (`acresTotal`), four decimals. Repeated on each of the parcel's rows; do not sum |
| `sw_wdid_count` | integer | How many ditches serve the parcel (`assocSwWdid`, a count, not a list) |
| `gw_wdid_count` | integer | How many wells also serve it (`assocGwWdid`, a count). Parcels served only by wells are not in this table |
| `modified` | text | When DWR last changed the row (`modified`), local time as published |

Checked against the geodatabase on District 3, parcel by parcel (2026-12-09, #193): on the first REST page (15,309 rows, 7 ditches, all nine mapped years), every row matched a Division 1 geodatabase parcel on (ditch WDID, year, `parcelId` = `PARCEL_ID`). `acresTotal` equaled the parcel's `ACRES`, `acresProrated` its acres split over its `sw_wdids`, and crop and irrigation method were the same. For the six ditches complete on that page, the 9,418 geodatabase parcel-ditch rows matched 9,418 REST rows. 1,615 of the parcels lie in District 1 but are served by a District 3 ditch. (An earlier ditch-year check on the full district, before `parcelId` was requested: 501 of 501 ditch-years agreed within 0.1%.) The audit repeats the parcel-by-parcel match each run (`rest_crosscheck` in `audit.json`), and since 2026-12-16 also matches each of Divisions 4–7 against its own geodatabase in the years both map (`rest_crosscheck_divisions`). Offline on 2026-12-16, the ten committed test rows (Districts 47 and 72) all matched the live files with equal acres, crop and method; the full run waits on the DWR daily limit (#247).

## `parcel_use_acres.csv` (key: `division`, `water_district`, `cal_year`, `crop_type`, `irrig_type`)

`parcel_uses` summed: surface-water irrigated acres by division, district, year, crop and method.

| Column | Type | Meaning |
| --- | --- | --- |
| `division`, `water_district`, `cal_year`, `crop_type`, `irrig_type` | | As above |
| `division_name`, `water_district_name` | text | From the shared DWR reference lookups (`co_pipeline_core.reference`) |
| `rows` | integer | `parcel_uses` rows in the group (parcel × ditch, not parcels) |
| `acres_prorated` | number | Their summed prorated acres, two decimals |

**Not every year is a division total.** In Division 6, only District 47 is mapped in 1952–2001 and in the years between the five-year maps. 2023 and 2025 sum lower than 2020 in every division, and we have not checked why.

## `gis_archive.csv` (key: `archive`)

One row per upstream zip: the record of exactly which bytes this run read.

| Column | Type | Meaning |
| --- | --- | --- |
| `archive` | text | `div1`…`div7`, `dist47`, `republican`, `republican_shapefiles`. `republican` is `Republican_Irrigated_FGB.zip` from 2026-12-16 (before: `Republican_Irrigated_Lands_gdb.zip`) |
| `file`, `url` | text | The zip's name and download URL |
| `description` | text | What the zip holds |
| `bytes` | integer | Size downloaded |
| `sha256` | text | SHA-256 of the zip |
| `last_modified` | text | The server's `Last-Modified`, ISO-8601 UTC |
| `retrieved_at` | text | When this run downloaded it, ISO-8601 UTC |
| `layers` | text | The irrigated-lands layers read, joined with `;` (blank for `republican_shapefiles`, which holds the same layers as the Republican geodatabase and is archived, not re-read) |
| `first_year`, `last_year` | integer | The span of those layers |
| `parcel_rows` | integer | Rows read from them |

## Snapshots (`data/processed/snapshots/`, committed, append-only)

`gis_archive_<YYYY-MM-DD>.csv` and `irrigated_acres_<YYYY-MM-DD>.csv`, with the columns above, written together by a live run when some zip's sha256 differs from the latest committed `gis_archive` snapshot. DWR replaces a geodatabase in place and keeps no public history, so these are the record of what each version said.

## `provenance.csv`

One row per zip: source URL, retrieval time, the zip's sha256, extraction quality, and notes with its size, `Last-Modified` and layer count. One row per REST page (`rest_wd<NN>`): the request URL, retrieval time, the saved page's sha256 and its row count; a district with zero records (HTTP 404) has a row with a blank sha256.

## Not published

- **Geometry.** Parcel polygons are not read. The zips themselves are not kept or redistributed: some also hold well layers with `WELL_NAME` (see the README).
- **`structureName` (REST).** Not requested; a structure's name can be a person's name.
- **`PERENNIAL`, `IRR`, `GWZONE`, `FARM_UNIT`, `GW_TYPE*`, `GW_CLASS*`, `ORIG_FID`.** Sparse or undocumented codes, not read.
- **`COMMENTS`.** Free text, which GOVERNANCE.md rule 2 drops (#142). Not read; the audit lists the layers that carry it.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
