# Colorado irrigated lands (issues #103, #161)

Where Colorado irrigates, what it grows and how it waters it, year by year back to 1936, and a checksummed record of the State's source files so a later reader can tell which version an analysis used. The source is the Colorado Decision Support Systems (CDSS) irrigated-lands geodatabases, one zip per basin on the DNR file server, for all seven water divisions: South Platte (SPDSS, Division 1), Arkansas (ArkDSS, Division 2), Rio Grande (RGDSS, Division 3), Gunnison (GRDSS, Division 4), Colorado (CRDSS, Division 5), Yampa/White (YRDSS, Division 6), San Juan/Dolores (SJDSS, Division 7), and two sub-basins with their own files: the Republican River basin (RRDSS, in Division 1) and the North Platte (District 47, in Division 6). DWR replaces these zips in place and keeps no public history (Division 1's was replaced on 2026-01-22), so the archive record is the point. DWR's REST endpoint `structures/parcelusets` serves the same parcels for Divisions 4–7 per ditch; it is published as `parcel_uses` and used to cross-check the geodatabases (#161). For buy-and-dry and crop-shift questions: in the South Platte, mapped irrigated land fell from 1,012,000 acres in 1976 to 687,000 in 2020, and sprinklers overtook flood irrigation in 2015.

Part of the DWR data-liberation epic (#104). A thin domain package (`src/irrigated_lands/`) on the shared `co_pipeline_core` (`pipelines/_core/`). It reads the geodatabases with `pyogrio`, whose wheel bundles GDAL, so no system GIS stack is needed. The geodatabases need **no API key**; the REST pull (about 42 calls, 244,000 rows) works without one, and `CDSS_API_KEY` raises the daily limits it shares with the other DWR pipelines.

## What's in it

| File (`data/processed/`) | Rows (2026-12-16; `parcel_uses` 2026-12-09) | One row per | Source |
| --- | --: | --- | --- |
| `irrigated_parcels.csv` | 1,018,972 | irrigated parcel × mapped year: crop, irrigation method, acres, water district, the ditches and wells that serve it, DWR's `parcel_id` and `master_id` (no geometry) | the `<prefix>_Irrig_<year>` layers |
| `irrigated_acres.csv` | 6,674 | basin × year × water district × crop × irrigation method: parcels and acres, with DWR division and district names | the parcels, summed |
| `gis_archive.csv` | 10 | upstream zip: URL, bytes, SHA-256, `Last-Modified`, retrieval time, layers read | the DNR file server |
| `snapshots/gis_archive_<date>.csv`, `snapshots/irrigated_acres_<date>.csv` | 10 and 6,674 on 2026-12-16 (5 and 4,908 on 2026-12-09) | as above, as of that date | **committed and append-only**, written when a zip's bytes change |
| `parcel_uses.csv` | 244,241 | Divisions 4–7: irrigated parcel × ditch (surface-water WDID) × mapped year: crop, irrigation method, the parcel's acres, the acres prorated over its ditches, and DWR's `parcel_id` (#193; no geometry) | DWR REST `structures/parcelusets`, one call per water district |
| `parcel_use_acres.csv` | 2,055 | division × water district × year × crop × irrigation method: rows and prorated acres, with DWR names | `parcel_uses`, summed |
| `provenance.csv` | 51 | zip, or REST page per water district | URL, retrieval time, sha256, license, size, `Last-Modified` |

Every row carries `run_id`. See [`docs/data-dictionary.md`](docs/data-dictionary.md).

| Basin (archive) | Zip | Mapped years | Parcel rows |
| --- | --: | --- | --: |
| South Platte (`div1`) | 62 MB | 1956, 1976, 1987, 1997, 2001, 2005, 2010, 2015, 2020 | 248,649 |
| Arkansas (`div2`) | 64 MB | 1954, 1975, 1988, 1998, 2003, 2010, 2013–2024 | 342,653 |
| Rio Grande (`div3`) | 851 MB | 1936, 1998, 2002, 2005, 2009–2021 | 162,629 |
| Gunnison (`div4`) | 14 MB | 2000, 2005, 2010, 2015, 2020, 2023 | 58,731 |
| Colorado (`div5`) | 14 MB | 2000, 2005, 2010, 2015, 2020, 2023 | 57,872 |
| Yampa/White (`div6`) | 5 MB | 2000, 2005, 2010, 2015, 2020, 2023 | 13,121 |
| San Juan/Dolores (`div7`) | 19 MB | 2000, 2005, 2010, 2015, 2020, 2023 | 35,590 |
| North Platte (`dist47`, Division 6) | 17 MB | 1952, 1956, 1976, 1987, 2001, 2005, 2010–2025 | 26,951 |
| Republican (`republican`) | 67 MB | 2010, 2015–2025 | 72,776 |
| Republican, shapefiles (`republican_shapefiles`) | 127 MB | the same layers; archived, not re-read | |

Division 6's file holds Districts 43, 44 and 54–58; District 47 is only in its own file, so the two don't overlap. The Divisions 4–7 and District 47 files are named `<area>_Irrigated_Lands_FGB.zip` ("FGB" for ESRI file geodatabase), unlike Divisions 1–3, and hold the same layers and fields, read the same way. The Republican file is `Republican_Irrigated_FGB.zip`, which the CDSS Division 1 page links since 2026: it replaced `Republican_Irrigated_Lands_gdb.zip` on 2026-12-16, adds 2025 and revises a few 2015–2017 parcels (2015: 6,420 parcels and 559,952 acres, was 6,486 and 562,400).

**Not every year is a basin total.** Division 2 maps all 13 of its water districts only in 1954, 1975, 1988, 1998, 2010, 2015 and 2020; its other years cover about five districts (about 345,000 of 750,000 acres). The audit flags those years. **`NO_CROP`** is land mapped as irrigated that grew no crop that year; it is kept in the totals.

**Divisions 4–7 and District 47 also come from DWR REST, per ditch.** DWR's REST endpoint `structures/parcelusets` serves the same parcels from the same database, one row per parcel per ditch. It was the only source for these divisions until their files were found on 2026-12-16 (#161), and it is kept: it maps 2025, which the files don't yet, and it gives each parcel's ditches as rows. It requires a `wdid`, but `wdid=47*` returns a whole water district, so the pipeline makes one call per district (41 districts; 244,241 rows on 2026-12-09):
| Division | Districts | Rows | Mapped years | Acres prorated, 2020 |
| --: | --: | --: | --- | --: |
| 4 Gunnison | 11 | 78,915 | 2000, 2005, 2010, 2015, 2020, 2023, 2025 | 275,246 |
| 5 Colorado | 11 | 72,617 | 2000, 2005, 2010, 2015, 2020, 2023, 2025 | 216,801 |
| 6 Yampa/White (incl. District 47, North Platte) | 8 | 49,583 | 2000, 2005, 2010, 2015, 2020, 2023, 2025; District 47 also 1952, 1956, 1976, 1987, 2001 and every year 2010–2025 | 185,986 |
| 7 San Juan/Dolores | 11 | 43,126 | 2000, 2003, 2005, 2010, 2015, 2020, 2023, 2025 | 167,104 |

Read these rows differently from the geodatabase parcels:

- **One row per parcel per ditch.** A parcel served by two ditches appears twice, each row with half its acres in `acres_prorated` and all of them in `acres_total`. Sum `acres_prorated`, never `acres_total`.
- **Ditch-served land only.** A parcel served only by wells has no surface-water WDID and is not in the endpoint, so these totals are surface-water irrigated acres, not all irrigated acres.
- **`cal_year` 0** is not a year (2,915 rows, about 115,000 prorated acres, mostly Districts 43, 44 and 58). It is kept as published. In Division 5 these rows are the 2023 layer's parcels whose own `CAL_YEAR` attribute is 0 (227 parcels in the geodatabase): the two District 72 rows in the test pages match them parcel for parcel.
- **Not every Division 6 year is a division total.** Only District 47 is mapped in 1952–2001 and in the years between the five-year maps (2011, 2012, …), so those years are District 47 alone (about 85,000–120,000 acres).
- **2023 and 2025** sum lower than 2020 in every division. We have not checked whether that is land leaving irrigation or incomplete mapping.

We checked the endpoint against the geodatabase on District 3 (Division 1): for all 501 ditch-years, the summed `acresProrated` matched the geodatabase parcels' acres split evenly over their ditches within 0.1%, with the same parcel count. For Divisions 4–7, the 2020 acres of ditch-served parcels in the new files match the REST 2020 totals above (Division 4: 275,247 against 275,246; Division 5: 216,802 against 216,801; Division 6 with District 47: 186,002 against 185,986; Division 7: 167,104 against 167,104), and all ten committed test rows from Districts 47 and 72 match a geodatabase parcel with equal acres, crop and method. Each live run repeats the parcel-by-parcel check for District 3 and for every division, in the years both sides map, and reports it in the audit. The full Divisions 4–7 run waits on the DWR daily limit ([#247](https://github.com/CUPIDS-Lab/co-water-data/issues/247); see `docs/audits/qa/2026-12-16-irrigated-lands-divisions-4-7-files.md`).

## Archive, not redistribution

A live run streams each zip to a temporary directory outside the repository, records its size, SHA-256 and `Last-Modified`, reads the irrigated-lands layers for a fixed list of person-free columns, writes that extract to `data/original/parcels/`, and deletes the zip. When any zip's SHA-256 differs from the latest committed snapshot, the run writes a dated `gis_archive_<date>.csv` and `irrigated_acres_<date>.csv` pair; the monthly refresh's `persist-snapshots` job commits them. An unchanged month adds nothing. The zips themselves are not committed, uploaded as CI artifacts or deposited, because several also hold well layers that name well owners. Anyone can fetch the same bytes from the URL while DWR keeps them up, and check them against the recorded SHA-256.

## Personal information

Following `docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93): a geodatabase cannot select columns before download, so the zip is read outside the repository and only the configured columns are read, from the irrigated-lands layers only (rule 1). The well layers in the same zips (`WELL_NAME`, which is often the owner's surname, and UTM coordinates) are never opened. `PARCEL_ID` and `MASTER_ID` are DWR's own parcel ID numbers (GIS sequence numbers, not county assessor numbers) and are published as `parcel_id` and `master_id`: public data with no names attached, and `master_id` follows one field from year to year (GOVERNANCE.md "Authoritative ID numbers are published"; maintainer decision 2026-12-09, #103). The REST pull for Divisions 4–7 requests a fixed column list without `structureName` (a structure's name can be a person's) and drops any other column the response carries before it is written. It requests `parcelId`, the same number as the geodatabase `PARCEL_ID`, published as `parcel_id` (#193). No published table carries geometry or coordinates, and the zips are still never stored. The audit lists every personal field the zips hold, with the number of layers carrying it.

## How to run

```bash
uv sync --extra dev
uv run pytest -q                                               # offline (35 tests)
uv run python -m irrigated_lands.pipeline --mode demo --fresh  # offline smoke run (trimmed real geodatabases and REST pages)
uv run python -m irrigated_lands.pipeline --mode live --fresh  # ten zips, about 1.25 GB downloaded and discarded, plus ~42 REST calls; a few minutes
```

Exit codes: 0 ok · 1 a table is missing or failed to build (including a REST district that failed or hit the daily limit) · 3 retrieval produced no raw files. `--no-snapshot` skips the snapshot; `--snapshot` writes one in demo mode.

## License

Code: MIT. Data: published by the Colorado Division of Water Resources and the Colorado Water Conservation Board through CDSS under the State of Colorado's Terms of Service, with no use restrictions stated in the layer metadata. The State describes the layers as informational and not a primary source for Water Court. Attribute them to CDSS and the file URL in `gis_archive.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
