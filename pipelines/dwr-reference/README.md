# Colorado DWR reference tables and boundaries

The code lists every other Colorado Division of Water Resources (DWR) dataset joins through, liberated into versioned, committed lookups: water divisions and districts, counties, designated basins, groundwater management districts, station flags, telemetry parameters, diversion-record codes, the stream network, and the attribute tables of the four CDSS boundary shapefiles. Part of the [Colorado Environmental Data Hub](../../README.md); implements issue [#94](https://github.com/CUPIDS-Lab/co-water-data/issues/94), the foundation of the DWR data-liberation epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104).

Acronyms and specialist terms (DWR, CDSS, WDID, GNIS, …) are spelled out in the repo [glossary](../../docs/reference/GLOSSARY.md).

Unlike the time-series pipelines, the deliverable is **committed**: `data/lookups/` holds one CSV per table plus `manifest.csv` (source URL, retrieval time, row count and sha256 for each). Every pipeline reads that one copy through `co_pipeline_core.reference`.

```python
from co_pipeline_core import reference          # available in every pipeline's environment
districts = reference.load("waterdistrict")      # division, waterDistrict, waterDistrictName
stations.merge(districts, left_on=["division", "water_district"],
               right_on=["division", "waterDistrict"], how="left")
```

## What's in it

Verified live on 2026-12-09. Column names are DWR's own, so a lookup joins to any DWR REST response on the same name.

| table | rows | source | key | what it is |
|---|--:|---|---|---|
| `waterdivision` | 7 | `referencetables/waterdivision` | `division` | The seven water divisions (South Platte … San Juan/Dolores) |
| `waterdistrict` | 78 | `referencetables/waterdistrict` | `waterDistrict` | Water districts and the division each belongs to |
| `county` | 65 | `referencetables/county` | `county` | County names as DWR spells them (64 counties + `UNKNOWN`); DWR publishes names, not FIPS codes |
| `designatedbasin` | 8 | `referencetables/designatedbasin` | `designatedBasinName` | Designated groundwater basins |
| `managementdistrict` | 15 | `referencetables/managementdistrict` | `managementDistrictName` | Groundwater management districts (14 + `UNKNOWN`) |
| `stationflags` | 148 | `referencetables/stationflags` | `dataSource, flagColumn, flag` | What each time-series flag means, per data source and flag column |
| `telemetryparams` | 51 | `referencetables/telemetryparams` | `parameter` | Telemetry parameters (`DISCHRG`, `STORAGE`, `AIRTEMP` …) |
| `climatestationmeastype` | 12 | `referencetables/climatestationmeastype` | `measType` | Climate measurement types |
| `divrectypes` | 6 | `referencetables/divrectypes` | `divRecType` | Diversion-record types |
| `divrecobservationcodes` | 10 | `referencetables/divrecobservationcodes` | `obsCode, startIyr` | Diversion-record observation codes (a code can change meaning between eras) |
| `diversionnotusedcodes` | 10 | `referencetables/diversionnotusedcodes` | `notUsedCode` | Why a structure did not divert |
| `currentinusecodes` | 9 | `referencetables/currentinusecodes` | `ciuCode` | Structure "currently in use" status codes |
| `permitactionname` | 11 | `referencetables/permitactionname` | `actionName` | Well-permit action names |
| `meterreadingsubmissiontypes` | 9 | `referencetables/meterreadingsubmissiontypes` | `submissionType` | Meter-reading submission types |
| `groundwaterpublication` | 19 | `referencetables/groundwaterpublication` | `publicationName` | Groundwater publication series |
| `stream_network` | 6,923 | `analysisservices/watersourcerouteframework` | `gnisId, waterDistrict` | The stream network: each stream (GNIS id) per district, the stream it joins and the stream mile of that confluence |
| `boundary_water_divisions` | 7 | CDSS `DIV3CO.zip` | `division` | Division boundary attributes |
| `boundary_water_districts` | 78 | CDSS `Water_Districts.zip` | `waterDistrict` | District boundary attributes |
| `boundary_designated_basins` | 8 | CDSS `Designated_Basins.zip` | `designatedBasinId` | Designated basin attributes, formation and amendment dates |
| `boundary_management_districts` | 13 | CDSS `Groundwater_Management_Districts.zip` | `managementDistrictId` | Management district attributes, formation and amendment dates |

Field-by-field definitions: [`docs/data-dictionary.md`](docs/data-dictionary.md).

### Boundary shapefiles: archived, not committed

The four boundary layers are zipped shapefiles on the DNR file server (`https://dnrftp.state.co.us/CDSS/GIS/`, linked from the CDSS [GIS Data by Category](https://cdss.colorado.gov/gis-data/gis-data-by-category) page; the 2015 Socrata entries `82ke-q8t2`, `dhve-zz27`, `s3nm-59qf` and `3c65-28aq` point at the retired `cdss.state.co.us` host and no longer resolve). Together they are about 4.6 MB of binary geometry, and the repository keeps binaries out of git (`docs/responsible-data/data-management-plan.md`; root `.gitignore`). So:

- each run downloads the zips byte-for-byte to `data/original/dwr_gis/` (git-ignored);
- `data/lookups/manifest.csv` commits each zip's URL, retrieval time, size, sha256 and coordinate reference system (all four are NAD 1983 UTM Zone 13N), so anyone can re-download and verify the same bytes;
- the attribute tables (no geometry) are committed as the `boundary_*` CSVs;
- the dated copy of the zips themselves is archived in the Dataverse deposit (`dataverse/`), which uploads `data/original/dwr_gis/`.

| layer | file | bytes | sha256 (retrieved 2026-12-09) | CDSS "last updated" |
|---|---|--:|---|---|
| Division boundaries | `DIV3CO.zip` | 1,815,901 | `3f78fd345928a1b987ba223c7f0bcad846feead8ec296f5db5d8aae089d2cb3c` | 2010-02-01 |
| District boundaries | `Water_Districts.zip` | 2,725,232 | `9f83cce33e3fafbb31003832c3d38a83eceea515faf9c914df8d6bfc88193d27` | 2016-03-30 |
| Designated basins | `Designated_Basins.zip` | 28,426 | `14c45390ddde79705d6db85aef6fea12c8cc002f0011f9295ae100a1fdf084ae` | 1996-09-01 |
| Groundwater management districts | `Groundwater_Management_Districts.zip` | 30,028 | `40f6c52bbe2cf4989ebdef0cd09648f5955878efe7b90521b079b36cd3c5aa11` | 1996-09-01 |

To check a copy: `curl -sO https://dnrftp.state.co.us/CDSS/GIS/Water_Districts.zip && sha256sum Water_Districts.zip`.

### Caveats to read first

- **The shapefiles are older than the REST tables.** Divisions and districts agree exactly (7 and 78, same division per district). Designated basins agree once punctuation is ignored (`KIOWA-BIJOU` vs `Kiowa Bijou`). Groundwater management districts do not: the 1996 shapefile has 13 districts, REST lists 14 (plus `UNKNOWN`). `UPPER CROW CREEK` has no polygon, and two names differ (`UPPER BIG SANDY` vs `Big Sandy`, `UPPER BLACK SQUIRREL` vs `Upper Black Squirrel Creek`). Join management districts by name with care.
- **`divrecobservationcodes` reuses a code.** `U` meant "User Supplied" for 1850–2010 and "User Supplied - Unknown Reliability" from 2011; join on the code *and* the record's year.
- **A stream appears once per district it crosses** (`stream_network` keys on `gnisId, waterDistrict`). `tributaryToLevel` 0 marks a mainstem that leaves the state (no parent stream).
- **Identifiers are text.** `gnisId` and `TributaryToGnisId` carry leading zeros (`00010001`); read them as strings.
- **No personal information.** None of these tables names a person (issue [#93](https://github.com/CUPIDS-Lab/co-water-data/issues/93)). Requests still name their columns with `fields=`, the parser rejects any column it did not ask for, and `tests/test_personal_info.py` fails (via `co_pipeline_core.personal_info`) if a requested or published column is on the GOVERNANCE.md drop list.

## Version check

`python -m dwr_reference.pipeline --mode live` compares the fresh pull with the committed lookups and lists every added, removed or changed row (and any boundary zip whose bytes changed) in `data/audit/reference_changes.json` and the run summary. A difference exits **4**, so the monthly CI refresh turns red when DWR changes a code list. To accept a change:

```bash
uv run python scripts/build_reference_seed.py   # live pull; rewrites data/lookups/ only if every table parsed and the joins hold
git diff data/lookups/                          # review, then log it in docs/reference/decision-log.md
```

## How to run

```bash
cd pipelines/dwr-reference
uv sync --extra dev
uv run pytest -q                                          # 34 tests, offline
uv run python -m dwr_reference.pipeline --mode demo --fresh   # offline smoke run on the fixtures
uv run python -m dwr_reference.pipeline --mode live --fresh   # 16 REST calls + 4 zips; no API key
```

No `CDSS_API_KEY` is needed: a full run is 16 anonymous REST calls, far below the anonymous limit of 1,000 calls a day. Exit codes: 0 ok · 1 a table is missing or failed to parse · 2 join-integrity failure (a district's division, a stream's district or a stream's parent stream does not exist) · 3 nothing retrieved · 4 the live tables differ from the committed lookups. `tests/test_sibling_joins.py` also checks that the other pipelines' seeds (climate stations, reservoirs, snowpack, streamflow) resolve their counties, divisions and districts against these lookups.

## License

- **Code:** MIT.
- **Data:** published by the State of Colorado "as-is" under its Terms of Service, which name no open license and require the disclaimer below; as with the sibling pipelines, this compilation is released CC-BY-4.0 on top of those terms. The per-table license note is in `data/processed/provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
