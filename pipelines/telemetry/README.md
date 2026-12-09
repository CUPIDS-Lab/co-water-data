# Colorado DWR telemetry: every station parameter

Gage height, precipitation, air and water temperature, groundwater level, water quality, wind, humidity, the secondary discharge channels, and discharge at diversion structures: every parameter the Colorado Division of Water Resources (DWR) telemeters at its roughly 1,440 real-time stations that the Hub does not already publish elsewhere. The sibling pipelines carry discharge at stream gages (streamflow) and reservoir storage and elevation (reservoir-storage); this one carries the rest, as daily values, each with its unit. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#100](https://github.com/CUPIDS-Lab/co-water-data/issues/100) of the DWR data-liberation epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104).

## What's in it

All from the DWR REST API v2 (`https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/`), verified live on 2026-12-09. Columns keep DWR's field names.

| table | key | what it is |
|---|---|---|
| `stations` | `abbrev` | Every active telemetry station: type, data source, WDID, USGS ID, location, with division and district names joined from [`dwr-reference`](../dwr-reference/) |
| `series` | `abbrev, parameter` | Every station x parameter DWR lists (3,363 on 2026-12-09): unit, period of record, and `scope` (below) |
| `parameters` | `parameter` | Each parameter code: its units as DWR reports them, how many series and stations carry it, and `in_reference` (whether DWR's own `telemetryparams` list defines it) |
| `telemetry_daily` | `abbrev, parameter, measDate` | Daily values of every in-scope series, with unit, DWR's flags and the number of readings in the day |
| `telemetry_hourly/wy<YYYY>.csv` | `abbrev, parameter, measDate` | Hourly values of every in-scope series (`--hourly`, #153), one file per complete water year; the same columns as `telemetry_daily`, with `measDate` to the hour |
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
uv run pytest -q                                              # 40 tests, offline
uv run python -m dwr_telemetry.pipeline --mode demo --fresh   # offline smoke run on the fixtures
uv run python -m dwr_telemetry.pipeline --mode live --fresh   # inventory + daily values of every in-scope series
uv run python -m dwr_telemetry.pipeline --mode live --start 2026-11-01 --end 2026-11-30
uv run python -m dwr_telemetry.pipeline --mode live --archive # also the field-measurement / rating archive
uv run python -m dwr_telemetry.pipeline --mode live --backfill   # full period of record (needs CDSS_API_KEY; about 480 calls)
uv run python -m dwr_telemetry.pipeline --mode live --hourly --plan   # hourly batch table only (offline)
uv run python -m dwr_telemetry.pipeline --mode live --hourly --no-fresh   # hourly values, resumable (see below)
uv run python scripts/build_series_seed.py                    # regenerate data/lookups/series.csv
```

**API key.** `CDSS_API_KEY` is optional and travels in the `Token` header, never in a URL. Anonymous use is limited to 1,000 calls and 600,000 rows a day, so an anonymous run pulls the last 30 days (about 77,000 rows in 27 calls); with a key the default window runs from the start of the previous water year to today (about 1.1 million rows). `--start` / `--end` override both. `--backfill` asks for each in-scope series from its earliest `parameterPorStart` instead. It sends one request per batch of 50 stations per five water years, 202 requests in all, and about 480 calls once paged. It returns at most 13.7 million rows, so it needs a key and possibly more than one day: resume with `--no-fresh`. `--start` floors the backfill. `--archive` adds about 575,000 rows (rating tables are 470,000 of them) and should be run with a key.

Exit codes: 0 ok · 1 a required table is missing or failed to validate (hourly: a request or water year is unfinished for another reason) · 2 a personal-information check failed · 3 nothing retrieved · 5 the CDSS daily limit was hit (HTTP 403; outputs incomplete).

### Hourly values: a long, resumable retrieval (#153)

The maintainer chose hourly values for every in-scope series, and no 15-minute raw values. The full record is about **326 million rows** (water years 1985 to 2026), far beyond one day's limit, so `--hourly` runs as a sequence of batches, day after day, on one machine that keeps `data/original/`.

**Batches and order.** One batch is one water year x one DWR division: newest water year first, divisions 1 to 7 within a year, 292 batches in all.
- Inside a batch there is one request per parameter, for at most 50 stations: the stations where that parameter is in scope and has started.
- One parameter a request means DWR returns only rows we keep. Asking for the union of a batch's parameters would cost 25% more rows.
- A request runs from October 1 to the next October 1; the hourly endpoint includes that midnight, and `clean` drops it.
- `--hourly --plan` writes the full table to `data/audit/hourly-plan.csv`, offline: requests, stations, series, estimated rows and calls, and cumulative keyed days, one row per batch.
- Summary by decade, from the 2026-12-09 seed:

| water years | requests | calls (50,000-row pages) | rows | keyed days | CSV |
|---|--:|--:|--:|--:|--:|
| WY2017-WY2026 | 1,860 | 4,468 | 162.7 M | 68 | 11.6 GB |
| WY2007-WY2016 | 1,365 | 2,694 | 88.6 M | 37 | 6.3 GB |
| WY1997-WY2006 | 1,006 | 1,715 | 52.5 M | 22 | 3.7 GB |
| WY1985-WY1996 | 529 | 800 | 21.9 M | 9 | 1.6 GB |
| **all** | **4,760** | **9,677** | **325.6 M** | **136** | **23 GB** |

One water year's batches, WY2026, the first to run:

| order | batch | requests | stations | rows | calls | keyed days, cumulative |
|--:|---|--:|--:|--:|--:|--:|
| 1 | `wy2026-div1` | 64 | 657 | 10.06 M | 240 | 4.2 |
| 2 | `wy2026-div2` | 40 | 227 | 4.07 M | 107 | 5.9 |
| 3 | `wy2026-div3` | 38 | 150 | 2.90 M | 83 | 7.1 |
| 4 | `wy2026-div4` | 19 | 101 | 1.52 M | 44 | 7.7 |
| 5 | `wy2026-div5` | 25 | 46 | 0.89 M | 35 | 8.1 |
| 6 | `wy2026-div6` | 10 | 36 | 0.60 M | 18 | 8.3 |
| 7 | `wy2026-div7` | 26 | 66 | 1.16 M | 40 | 8.8 |

**How long it takes.**
- Rows, not calls, are what the daily limit binds: a keyed day of about 2.4 million rows (`hourly_rows_per_keyed_day` in `sources.yaml`) is only about 70 calls.
- DWR does not publish the keyed limit. On 2026-12-09 the shared key passed about 2.45 million rows before a 403 (#128).
- At that rate the full record takes **about 136 keyed days**: WY2026 alone about 9, the last ten water years about 68. A higher keyed limit shortens it in proportion.
- The estimates assume every series reports every hour since its `parameterPorStart`, so they are an upper bound.
- Disk: about 63 GB of raw pages and 23 GB of CSV.

**Run and resume.**
- Run `uv run python -m dwr_telemetry.pipeline --mode live --hourly --no-fresh` once a day, with the key, on a day when no other DWR pipeline is pulling with it.
- When the limit is hit, the run stops, writes what it has, and **exits 5**. `data/audit/summary-latest-hourly.md` gives the resume command and the request it stopped at.
- The next day, the same command skips every saved page (from the manifest, without reading them) and every request DWR answered with zero records, and continues from the first missing page.
- `--water-years 2017-2026` and `--division 1,2` narrow a run.
- Hourly runs never clear anything. A daily `--fresh` run leaves the hourly raw tree (`data/original/dwr_rest/hourly/`, with its own manifest) and `data/processed/telemetry_hourly/` alone.

**How it is published.**
- `data/processed/telemetry_hourly/wy<YYYY>.csv`: one CSV per complete water year, written once all of that year's requests are done.
- The largest year (WY2026, about 1.5 GB) is under Harvard Dataverse's 2.5 GiB per-file limit. A year that would pass the limit is written as one file per division (`wy<YYYY>-div<D>.csv`), automatically.
- The current water year is pulled only when asked (`--water-years 2027`). Its request names carry the end date, so a later run never reuses them.
- At about 23 GB, the hourly files are best deposited as their own Dataverse dataset (`dataverse/DEPOSIT.md`).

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
