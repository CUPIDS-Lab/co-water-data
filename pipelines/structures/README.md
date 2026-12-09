# Colorado DWR structures and diversion records

Who diverted how much, through which ditch, canal, pipeline or tunnel. This pipeline liberates the Colorado Division of Water Resources (DWR) **structures master list**, the **water classes** that say where diverted water came from and what it was used for, and the **diversion records** themselves (annual, monthly and, with a key, daily), harmonized on `wdid` + `waterClassNum`. It is where the conveyance structures that streamflow defers (#76: transmountain tunnels, canals, feeders) belong. Part of the [Colorado Environmental Data Hub](../../README.md); implements issue [#97](https://github.com/CUPIDS-Lab/co-water-data/issues/97) of the DWR data-liberation epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104).

## What's in it

All from the DWR REST API v2 (`https://dwr.state.co.us/Rest/GET/api/v2/`), verified live on 2026-12-09. Columns keep DWR's field names, so every table joins to a DWR REST response on the same name.

| table | key | what it is |
|---|---|---|
| `structures` | `wdid` | Every structure DWR administers (about 211,000 statewide: ditches, reservoirs, wells, pipelines, springs, augmentation plans …), with type, in-use status, water source, location and division/district names joined from [`dwr-reference`](../dwr-reference/) |
| `water_classes` | `wdid, waterClassNum` | The water classes of the structures in scope: the SOURCE / FROM / USE / TYPE / GROUP / TO codes of each class, its record types and period of record |
| `water_class_codes` | `part, code` | The source, use and type codes those classes use, with DWR's descriptions |
| `diversions_annual` | `wdid, waterClassNum, dataMeasDate, measInterval` | Annual diversion volumes (acre-feet) |
| `diversions_monthly` | same | Monthly diversion volumes (acre-feet) |
| `diversions_daily` | `wdid, waterClassNum, dataMeasDate` | Daily diversion rates (cfs); only with `--daily` and a CDSS key |
| `telemetry_discharge_daily` | `abbrev, measDate` | Daily mean telemetry discharge at the conveyance stations (cross-check input) |
| `conveyance_crosscheck` | `wdid, abbrev, month` | Monthly total diversion record vs summed telemetry discharge, per conveyance |
| `provenance.csv` | | One row per saved page: request URL, retrieval time, sha256, parse quality |

Field-by-field definitions and the water-class primer: [`docs/data-dictionary.md`](docs/data-dictionary.md).

### Scope: the conveyance seed

The structures list is pulled statewide (by division; about 211,000 rows). Diversion records are pulled for the WDIDs in **`data/lookups/conveyances.csv`**, the committed seed: every telemetry station DWR itself types `Diversion Structure` (674 station-WDID rows, 645 WDIDs on 2026-12-09), so the newsworthy conveyances (Adams, Moffat, Roberts, Homestake, Boustead and Twin Lakes tunnels; the big South Platte and Arkansas canals) are identified by DWR's classification, not by a name test (#76). `--scope active` pulls records for every active (`ciuCode` A) structure in the structures pulled instead; use it with `--water-districts` and a key.

### Caveats to read first

- **A period's total can be two rows.** The annual and monthly records split a class's value by how it was recorded: one row summed from daily records (`measInterval` Daily) and one from monthly records (Monthly). The period's total is their sum.
- **Join water classes to records on `waterClassNum`, not the identifier text.** `waterclasses` writes a total class as `0604655 Total (Diversions)`, the record endpoints as `0604655 Total (Diversion)`. The total-diversion class number is `1` followed by the WDID (`10604655`); total releases `2…`, comments `3…`.
- **Diversion records lag.** Water commissioners finalize a year's records after the irrigation season; the newest complete year is usually the one before last.
- **Observation codes change meaning over time** (`U` before and after 2011); `obsCodeLong` is joined by code and year. A lower-case `k` / `c` appears in old records and is not in DWR's code table.
- **Wells are in the structures list, without their names** (below).

### Personal information (issue #93)

Structures are a mixed dataset. Following [GOVERNANCE.md §Personal information in public agency records](../../docs/governance/GOVERNANCE.md): every request names its columns with `fields=` (no `associatedContacts`, no PLSS legal location, no from/to/group structure names); on **well rows** (`structureType` a well, or blank) `structureName`, `associatedAkas` and `utmX`/`utmY` are blanked and latitude/longitude rounded to 0.01° (`coord_precision_deg` = 0.01) **before the raw page is written**, and no HTTP cache is kept on disk. Ditches, canals, tunnels, reservoirs and other structures keep their names and full coordinates. The audit (gating, exit 2) re-checks all of it and reports how many 0.01° cells hold exactly one well. Tests: `tests/test_personal_info.py`, `tests/test_fetch.py`.

## How to run

```bash
cd pipelines/structures
uv sync --extra dev
uv run pytest -q                                              # 34 tests, offline
uv run python -m dwr_structures.pipeline --mode demo --fresh  # offline smoke run on the fixtures
uv run python -m dwr_structures.pipeline --mode live --fresh  # statewide structures + the conveyance seed's records
uv run python -m dwr_structures.pipeline --mode live --water-districts 6   # one district (a light test)
uv run python scripts/build_conveyance_seed.py                # regenerate data/lookups/conveyances.csv
```

**API key.** `CDSS_API_KEY` is optional and travels in the `Token` header, never in a URL. Anonymous use is limited to 1,000 calls and 600,000 rows a day, so an anonymous run keeps the monthly records to the last 10 water years and skips the telemetry cross-check; with a key it pulls the full monthly history and cross-checks the year before last (`--crosscheck-wy` to choose). `--daily` requires a key (a large ditch has about 42,000 daily rows). A full keyed run is about 70 calls (13 batches of 50 WDIDs per endpoint, plus pages).

Exit codes: 0 ok · 1 a required table is missing or failed to validate · 2 a personal-information check failed · 3 nothing retrieved · 5 the CDSS daily limit was hit (HTTP 403; outputs incomplete).

## Cross-check: telemetry vs diversion records

For each conveyance, the monthly total-diversion record is compared with the station's daily telemetry discharge summed over the month (1 cfs-day = 1.9835 acre-feet). Where the record was computed from that gage they agree closely: Moffat Tunnel, water year 2024, within 0.3% every month (the demo fixture). Large differences point at a gage that measures only part of a structure, a record built from another source, or telemetry gaps (`complete_month`). Informational, never gating.

## License

- **Code:** MIT.
- **Data:** published by the State of Colorado "as-is" under its Terms of Service, which name no open license and require the disclaimer below; as with the sibling pipelines, this compilation is released CC-BY-4.0 on top of those terms.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
