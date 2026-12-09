# AGENTS.md — irrigated-lands pipeline

The architecture brief. Read this before changing what is downloaded, the columns read, the output columns or the snapshots.

## What this project is

Issue [#103](https://github.com/CUPIDS-Lab/co-water-data/issues/103) of the DWR data-liberation epic (#104): the CDSS irrigated-lands geodatabases for Divisions 1–3 and the Republican River basin, archived as checksums and dated snapshots, with person-free parcel attributes and acreage summaries.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                               # offline
uv run python -m irrigated_lands.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m irrigated_lands.pipeline --mode live --fresh  # five zips, ~1.2 GB, discarded after reading
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | The five zips, the layer-name pattern, the attribute columns read |
| `src/irrigated_lands/sources.py` | `Artifact` + `discover()`; the column list goes through `personal_info.check_fields` |
| `src/irrigated_lands/fetch.py` | Stream each zip to a temp dir outside the repo, sha256 it, extract, delete; `manifest.json` |
| `src/irrigated_lands/parsers.py` | `pyogrio` over `/vsizip/`: find the `.gdb`, list `*_Irrig_<year>` layers, read selected attributes; report personal fields not read |
| `src/irrigated_lands/schema.py` | Columns, keys, required fields, types, `validate()` |
| `src/irrigated_lands/clean.py` | Three CSVs + `provenance.csv`; division and district names from `co_pipeline_core.reference` |
| `src/irrigated_lands/snapshots.py` | `gis_archive_<date>.csv` + `irrigated_acres_<date>.csv`, exclusive-create, only when a sha256 changed |
| `src/irrigated_lands/audit.py` | Archive table, coverage (partial years), consistency, personal fields not read; informational |
| `src/irrigated_lands/pipeline.py` | CLI: retrieve → audit-raw → clean (+ snapshot) → audit → publish; exit 0/1/3 |
| `data/processed/snapshots/` | **Committed**, append-only. Never edit or delete one |

## Design decisions

- **The zip never lands under `data/`.** Several zips hold well layers with `WELL_NAME` and UTM coordinates, and a geodatabase can't select columns before download. So the zip goes to `tempfile.TemporaryDirectory()` (outside the repository), and only the person-free extract is written to `data/original/parcels/` (GOVERNANCE.md rule 1). Don't change this to cache zips in `data/original/`, and don't upload them as CI artifacts.
- **The archive is a record, not a copy.** `gis_archive.csv` (URL, bytes, sha256, `Last-Modified`, retrieval time) is what is kept and committed. The State's file stays the copy of record.
- **Snapshots only on change.** A pair is written when some zip's sha256 differs from the latest committed `gis_archive_*.csv`. The monthly refresh re-downloads everything (~2 minutes) but commits nothing in an unchanged month.
- **Attributes only.** No geometry is read; no published table has coordinates. Reading the layers' shapes would need a decision on rule 3 first.
- **`cal_year` from the layer name.** Eight rows' `CAL_YEAR` attribute disagrees (two Republican rows say 0); `source_cal_year` keeps the attribute.
- **Partial years are flagged, not dropped.** A district counts as mapped at 1,000 acres or more; a year with fewer mapped districts than the basin's fullest year and under 60% of its largest acreage is partial. Division 2's 2003 and 2013–2024 (except 2015, 2020) cover about five of 13 districts.
- **`republican_shapefiles` is hashed, not read.** It holds the same `Repub_Irrig_<year>` layers as the Republican geodatabase.

## Survey notes (2026-12-09)

- Working URLs: `https://dnrftp.state.co.us/CDSS/GIS/{Div1,Div2,Div3,Republican}_Irrigated_Lands_gdb.zip` and `Republican_Shapefiles.zip` (found through the OpenWaterFoundation repositories). `Div4`–`Div7` and `Dist47` under the same pattern return 404. `cdss.colorado.gov`, which links per-year shapefiles for every division, answers 403 to scripts. The 2015 data.colorado.gov entries in #103 point at retired hosts.
- Division 2's geodatabase is nested (`Div2_Irrigated_Lands_FGB/ARKDSS.gdb`); the others sit at the zip root. Division 3's 851 MB is mostly RGDSS model layers (native vegetation, soils, model grid); its 17 irrigated-lands layers are a small part.
- Layer metadata (`maps.dnrgis.state.co.us/metadata/Div3_Irrig_2020.html`): NAD83 UTM zone 13N; no access or use limitations; no warranty; informational, not a Water Court source.
- The REST endpoint `structures/parcelusets` returns the same parcels per WDID (crop, irrigation method, prorated acres, 1956 on) but requires `wdid`, so a statewide pull is one call per structure; it is not used here.

## Test coverage

Offline, from trimmed real geodatabases (attributes only; parcel ids zeroed, free text blanked; written with GDAL's OpenFileGDB driver): `test_parsers` (root and nested `.gdb`, only `*_Irrig_*` layers, parcel ids never read), `test_sources` (five zips, a name or parcel column can't be configured), `test_pipeline_integration` (demo end to end, layer year, id lists, summary sums, archive record vs manifest, snapshot only on change), `test_snapshots` (append-only, change detection), `test_audit` (partial years, unread personal fields), `test_personal_info` (GOVERNANCE.md rule 6; no zip under `data/`), `test_disclaimer` (#92).

## Known limitations

- Divisions 4–7 and District 47 are missing (no working direct URL found); see the follow-up issue.
- `PARCEL_ID` / `MASTER_ID` are dropped pending a decision under #93, so a field can't be followed across years.
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step.
