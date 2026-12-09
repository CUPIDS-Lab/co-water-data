# Colorado irrigated lands (issue #103)

Where Colorado irrigates, what it grows and how it waters it, year by year back to 1936, and a checksummed record of the State's source files so a later reader can tell which version an analysis used. The source is the Colorado Decision Support Systems (CDSS) irrigated-lands geodatabases, one zip per basin on the DNR file server: South Platte (SPDSS, Division 1), Arkansas (ArkDSS, Division 2), Rio Grande (RGDSS, Division 3) and the Republican River basin (RRDSS, in Division 1). DWR replaces these zips in place and keeps no public history (Division 1's was replaced on 2026-01-22), so the archive record is the point. For buy-and-dry and crop-shift questions: in the South Platte, mapped irrigated land fell from 1,012,000 acres in 1976 to 687,000 in 2020, and sprinklers overtook flood irrigation in 2015.

Part of the DWR data-liberation epic (#104). A thin domain package (`src/irrigated_lands/`) on the shared `co_pipeline_core` (`pipelines/_core/`). It reads the geodatabases with `pyogrio`, whose wheel bundles GDAL, so no system GIS stack is needed. **No API key.**

## What's in it

| File (`data/processed/`) | Rows (2026-12-09) | One row per | Source |
| --- | --: | --- | --- |
| `irrigated_parcels.csv` | 822,295 | irrigated parcel × mapped year: crop, irrigation method, acres, water district, the ditches and wells that serve it, DWR's `parcel_id` and `master_id` (no geometry) | the `<prefix>_Irrig_<year>` layers |
| `irrigated_acres.csv` | 4,908 | basin × year × water district × crop × irrigation method: parcels and acres, with DWR division and district names | the parcels, summed |
| `gis_archive.csv` | 5 | upstream zip: URL, bytes, SHA-256, `Last-Modified`, retrieval time, layers read | the DNR file server |
| `snapshots/gis_archive_<date>.csv`, `snapshots/irrigated_acres_<date>.csv` | 5 and 4,908 on 2026-12-09 | as above, as of that date | **committed and append-only**, written when a zip's bytes change |
| `provenance.csv` | 5 | zip | URL, retrieval time, sha256, license, size, `Last-Modified` |

Every row carries `run_id`. See [`docs/data-dictionary.md`](docs/data-dictionary.md).

| Basin (archive) | Zip | Mapped years | Parcel rows |
| --- | --: | --- | --: |
| South Platte (`div1`) | 62 MB | 1956, 1976, 1987, 1997, 2001, 2005, 2010, 2015, 2020 | 248,649 |
| Arkansas (`div2`) | 64 MB | 1954, 1975, 1988, 1998, 2003, 2010, 2013–2024 | 342,653 |
| Rio Grande (`div3`) | 851 MB | 1936, 1998, 2002, 2005, 2009–2021 | 162,629 |
| Republican (`republican`) | 64 MB | 2010, 2015–2024 | 68,364 |
| Republican, shapefiles (`republican_shapefiles`) | 127 MB | the same layers; archived, not re-read | |

**Not every year is a basin total.** Division 2 maps all 13 of its water districts only in 1954, 1975, 1988, 1998, 2010, 2015 and 2020; its other years cover about five districts (about 345,000 of 750,000 acres). The audit flags those years. **`NO_CROP`** is land mapped as irrigated that grew no crop that year; it is kept in the totals.

**Divisions 4–7 and District 47 are not here yet.** Their irrigated-lands layers are published as per-year shapefile zips linked from `cdss.colorado.gov`, which refuses scripted requests (HTTP 403), and the file-server naming that works for Divisions 1–3 returns 404 for them. Finding their direct URLs, and the per-WDID REST endpoint `structures/parcelusets`, are follow-up work (see AGENTS.md).

## Archive, not redistribution

A live run streams each zip to a temporary directory outside the repository, records its size, SHA-256 and `Last-Modified`, reads the irrigated-lands layers for a fixed list of person-free columns, writes that extract to `data/original/parcels/`, and deletes the zip. When any zip's SHA-256 differs from the latest committed snapshot, the run writes a dated `gis_archive_<date>.csv` and `irrigated_acres_<date>.csv` pair; the monthly refresh's `persist-snapshots` job commits them. An unchanged month adds nothing. The zips themselves are not committed, uploaded as CI artifacts or deposited, because several also hold well layers that name well owners. Anyone can fetch the same bytes from the URL while DWR keeps them up, and check them against the recorded SHA-256.

## Personal information

Following `docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93): a geodatabase cannot select columns before download, so the zip is read outside the repository and only the configured columns are read, from the irrigated-lands layers only (rule 1). The well layers in the same zips (`WELL_NAME`, which is often the owner's surname, and UTM coordinates) are never opened. `PARCEL_ID` and `MASTER_ID` are DWR's own parcel ID numbers (GIS sequence numbers, not county assessor numbers) and are published as `parcel_id` and `master_id`: public data with no names attached, and `master_id` follows one field from year to year (GOVERNANCE.md "Authoritative ID numbers are published"; maintainer decision 2026-12-09, #103). No published table carries geometry or coordinates, and the zips are still never stored. The audit lists every personal field the zips hold, with the number of layers carrying it.

## How to run

```bash
uv sync --extra dev
uv run pytest -q                                               # offline (20 tests)
uv run python -m irrigated_lands.pipeline --mode demo --fresh  # offline smoke run (trimmed real geodatabases)
uv run python -m irrigated_lands.pipeline --mode live --fresh  # about 1.2 GB downloaded and discarded; ~2 minutes
```

Exit codes: 0 ok · 1 a table is missing or failed to build · 3 retrieval produced no raw files. `--no-snapshot` skips the snapshot; `--snapshot` writes one in demo mode.

## License

Code: MIT. Data: published by the Colorado Division of Water Resources and the Colorado Water Conservation Board through CDSS under the State of Colorado's Terms of Service, with no use restrictions stated in the layer metadata. The State describes the layers as informational and not a primary source for Water Court. Attribute them to CDSS and the file URL in `gis_archive.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
