# Data dictionary: irrigated-lands

Every table is in `data/processed/`. Column names are snake_case renamings of the CDSS geodatabase fields. Blank means the source left the field empty. Every row carries `run_id` (the UTC start of the run, plus the GitHub Actions run id in CI).

The source is the set of CDSS irrigated-lands geodatabases on the DNR file server (`https://dnrftp.state.co.us/CDSS/GIS/`), one zip per decision support system: South Platte (SPDSS, Division 1), Arkansas (ArkDSS, Division 2), Rio Grande (RGDSS, Division 3) and the Republican River basin (RRDSS, part of Division 1). Each holds one polygon layer per mapped year, `<prefix>_Irrig_<year>`. The State describes these layers as informational, not a primary source for Water Court.

## `irrigated_parcels.csv` (no key: `parcel_id` is 0 or repeated on 8 rows)

One row per irrigated parcel per mapped year. Attributes and DWR's parcel ID numbers; no geometry.

| Column | Type | Meaning |
| --- | --- | --- |
| `region` | text | The archive the row came from: `div1`, `div2`, `div3`, `republican` |
| `layer` | text | The geodatabase layer, e.g. `Div1_Irrig_2020` |
| `cal_year` | integer | The mapped year, from the layer name |
| `source_cal_year` | integer | The layer's own `CAL_YEAR` attribute; disagrees with `cal_year` on a handful of rows (two Republican rows say 0) |
| `division` | integer | DWR water division (`DIV`) |
| `water_district` | integer | DWR water district (`DISTRICT`) |
| `parcel_id` | integer | DWR's parcel ID number for that year's layer (`PARCEL_ID`), e.g. `10800001`: division, district, then a sequence within the layer. A GIS sequence number, not a county assessor parcel number. Unique within a layer except 6 rows with `0` and 2 repeats, all in the Republican layers (checked against the live zips on 2026-12-09) |
| `master_id` | integer | DWR's `MASTER_ID`: the same field across mapped years, and the key of the geodatabases' ditch-to-parcel and well-to-parcel tables. Use it to follow one field from year to year. Repeats within a year when DWR maps one field as several parcels (21,929 rows); `0` on 1,413 rows and blank on 9, mostly in the Arkansas layers before 2000. Stored as a float in some Arkansas layers; written as a whole number |
| `crop_type` | text | Crop (`CROP_TYPE`), e.g. `ALFALFA`, `GRASS_PASTURE`, `CORN`, `NO_CROP` (mapped as irrigated land with no crop that year) |
| `crop_source` | text | How the crop was identified (`CROP_SRC`), e.g. `NASS`, `SAT` (satellite), `INTERP` (interpolated between mapped years), `FIELD` |
| `irrig_type` | text | Irrigation method (`IRRIG_TYPE`): `FLOOD`, `SPRINKLER`, `FURROW`, `DRIP`, `GATED_PIPE`, `DRY`, `NON_IRRIGATED` |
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

## `gis_archive.csv` (key: `archive`)

One row per upstream zip: the record of exactly which bytes this run read.

| Column | Type | Meaning |
| --- | --- | --- |
| `archive` | text | `div1`, `div2`, `div3`, `republican`, `republican_shapefiles` |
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

One row per zip: source URL, retrieval time, the zip's sha256, extraction quality, and notes with its size, `Last-Modified` and layer count.

## Not published

- **Geometry.** Parcel polygons are not read. The zips themselves are not kept or redistributed: some also hold well layers with `WELL_NAME` (see the README).
- **`PERENNIAL`, `IRR`, `GWZONE`, `FARM_UNIT`, `GW_TYPE*`, `GW_CLASS*`.** Sparse or undocumented codes, not read.
- **`COMMENTS`.** Free text, which GOVERNANCE.md rule 2 drops (#142). Not read; the audit lists the layers that carry it.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
