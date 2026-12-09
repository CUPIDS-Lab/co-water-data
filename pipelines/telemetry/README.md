# Colorado DWR telemetry: every station parameter

Gage height, precipitation, air and water temperature, groundwater level, water quality, wind, humidity, the secondary discharge channels, and discharge at diversion structures: every parameter the Colorado Division of Water Resources (DWR) telemeters at its roughly 1,440 real-time stations that the Hub does not already publish elsewhere. The sibling pipelines carry discharge at stream gages (streamflow) and reservoir storage and elevation (reservoir-storage); this one carries the rest, as daily values, each with its unit. Part of the [Colorado Environmental Data Hub](../../README.md); implements issue [#100](https://github.com/CUPIDS-Lab/co-water-data/issues/100) of the DWR data-liberation epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104).

## What's in it

All from the DWR REST API v2 (`https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/`), verified live on 2026-12-09. Columns keep DWR's field names.

| table | key | what it is |
|---|---|---|
| `stations` | `abbrev` | Every active telemetry station: type, data source, WDID, USGS ID, location, with division and district names joined from [`dwr-reference`](../dwr-reference/) |
| `series` | `abbrev, parameter` | Every station x parameter DWR lists (3,363 on 2026-12-09): unit, period of record, and `scope` (below) |
| `parameters` | `parameter` | Each parameter code: its units as DWR reports them, how many series and stations carry it, and `in_reference` (whether DWR's own `telemetryparams` list defines it) |
| `telemetry_daily` | `abbrev, parameter, measDate` | Daily values of every in-scope series, with unit, DWR's flags and the number of readings in the day |
| `discharge_measurements` | | Field discharge measurements (`--archive` only): how DWR checks its gages |
| `rating_tables` | | Stage-discharge rating tables (`--archive` only; X = gage height, Y = discharge) |
| `shift_curves` | | Rating shift curves (`--archive` only) |
| `provenance.csv` | | One row per saved page: request URL, retrieval time, sha256, parse quality |

Field-by-field definitions: [`docs/data-dictionary.md`](docs/data-dictionary.md).

### Scope: one copy of each series

`data/lookups/series.csv` is the committed seed: one row per station x parameter, each with a `scope` decided by rule so that no series is published by two Hub pipelines (#100).

| scope | series (2026-12-09) | why |
|---|--:|---|
| `in` | 2,555 at 1,294 stations | not published by another pipeline |
| `out:streamflow` | 486 | `DISCHRG` at a DWR gage streamflow has in scope (it publishes DWR's `surfacewatertsday` record of the same gage) |
| `out:reservoir-storage` | 189 | `STORAGE` / `ELEV` at a reservoir in reservoir-storage's seed |
| `out:rise` | 132 | a USBR station (`BOR`, `NWBOR`): Reclamation RISE is the source of record |
| `out:blank-parameter` | 1 | DWR lists the series with no parameter code |

Regenerate it with `scripts/build_series_seed.py` (one call); `tests/test_seed.py` fails if a sibling starts publishing a series this seed has in scope.

### Caveats to read first

- **Units belong to the series, not the code.** DWR's `telemetryparams` list names 51 codes and carries no units; the inventory reports 106 codes, and 19 of them come with more than one unit or with a blank unit (`DISCHRG` is cfs at 1,184 series and ft at one; `PRECIP_T` is ft, in or deg; `AIRTEMP` is degF or blank). Read `measUnit` (daily) or `parameterUnit` (series), and never assume one unit per code. `parameters.in_reference` marks the 55 codes DWR's list does not define: water quality (`DO`, `TURBID`, `TDS`), extra channels (`STORAGE1`, `Q_LRN`, `VEL_ADVM`), and apparent typos (`DISHCRG`, `GAG_HT`), which are kept as published.
- **Numbered channels are separate instruments.** `DISCHRG1`–`DISCHRG4` at a multi-gage station, or `GAGE_HT2`, are distinct series, not revisions.
- **Values are provisional.** Telemetry is DWR's real-time record; `flagA` / `flagB` (defined in `dwr-reference`'s `stationflags`) mark estimates and edits, and DWR revises values after review.
- **`measCount`** is the number of readings behind a daily value (96 for a full day of 15-minute data); a low count is a partial day.
- **Wells are in, without their names** (below).

### Personal information (issue #93)

Telemetry is a mixed dataset. Following [GOVERNANCE.md §Personal information in public agency records](../../docs/governance/GOVERNANCE.md): every request names its columns with `fields=`; field discharge measurements never request `measMadeBy` (staff initials) or `measRemarks` (free text). On **well-type stations** (`structureType` a well, or blank) `stationName` is blanked and latitude/longitude rounded to 0.01° (`coord_precision_deg` = 0.01) **before the raw page is written**, and no HTTP cache is kept on disk. Gages, ditches and reservoirs keep their names and full coordinates. The audit (gating, exit 2) re-checks it and reports how many 0.01° cells hold exactly one well station.

## How to run

```bash
cd pipelines/telemetry
uv sync --extra dev
uv run pytest -q                                              # 29 tests, offline
uv run python -m dwr_telemetry.pipeline --mode demo --fresh   # offline smoke run on the fixtures
uv run python -m dwr_telemetry.pipeline --mode live --fresh   # inventory + daily values of every in-scope series
uv run python -m dwr_telemetry.pipeline --mode live --start 2026-11-01 --end 2026-11-30
uv run python -m dwr_telemetry.pipeline --mode live --archive # also the field-measurement / rating archive
uv run python -m dwr_telemetry.pipeline --mode live --backfill   # full period of record (needs CDSS_API_KEY; about 480 calls)
uv run python scripts/build_series_seed.py                    # regenerate data/lookups/series.csv
```

**API key.** `CDSS_API_KEY` is optional and travels in the `Token` header, never in a URL. Anonymous use is limited to 1,000 calls and 600,000 rows a day, so an anonymous run pulls the last 30 days (about 77,000 rows in 27 calls); with a key the default window runs from the start of the previous water year to today (about 1.1 million rows). `--start` / `--end` override both. `--backfill` asks for each in-scope series from its earliest `parameterPorStart` instead. It sends one request per batch of 50 stations per five water years, 202 requests in all, and about 480 calls once paged. It returns at most 13.7 million rows, so it needs a key and possibly more than one day: resume with `--no-fresh`. `--start` floors the backfill. `--archive` adds about 575,000 rows (rating tables are 470,000 of them) and should be run with a key.

Exit codes: 0 ok · 1 a required table is missing or failed to validate · 2 a personal-information check failed · 3 nothing retrieved · 5 the CDSS daily limit was hit (HTTP 403; outputs incomplete).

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
