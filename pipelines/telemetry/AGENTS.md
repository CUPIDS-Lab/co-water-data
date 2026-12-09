# AGENTS.md — telemetry pipeline

The architecture brief. Read this before changing the scope, adding a parameter or endpoint, or regenerating the series seed.

## What this project is

Issue [#100](https://github.com/CUPIDS-Lab/co-water-data/issues/100) of the DWR epic (#104): daily values of every parameter DWR telemeters (gage height, precipitation, temperature, groundwater level, water quality, weather, secondary discharge channels, discharge at diversions) that no other Hub pipeline publishes, with units from the series and code definitions checked against `dwr-reference`'s `telemetryparams`. Optional archive snapshots: field discharge measurements, rating tables, shift curves.

**Why a new pipeline and not an extension of streamflow:** streamflow is a long-format discharge dataset with a USGS/DWR overlap model and a published schema; adding a hundred parameter codes with their own units would change its contract and its CI. This pipeline reads streamflow's and reservoir-storage's committed seeds instead and leaves their series out (`scope`), so each series has one home.

**How it differs from the time-series pipelines:**
1. **Relational, with a units column.** Each table keeps DWR's columns and a declared key (`schema.TABLES`); `co_pipeline_core.clean` (one `variable` per unit) is not used. Provenance, `personal_info`, `reference` and the raw profiler are.
2. **Scope is a seed, not a hand list.** `data/lookups/series.csv` = every station x parameter in `telemetrystationdatatypes`, with a `scope` set by rule (`seed.assign_scope`). Regenerate it only with `scripts/build_series_seed.py` and log it in `docs/reference/decision-log.md`. `tests/test_seed.py` fails if a sibling starts publishing an in-scope series.
3. **Mixed personal-information rule.** Well-type stations lose `stationName` and get 0.01° coordinates **in the fetch step, before the page is written** (`privacy.minimize_payload`); the session keeps no disk cache. `measMadeBy` / `measRemarks` are never requested. `clean` re-applies the rule; the audit gates on it (exit 2).
4. **Key-dependent window.** Without `CDSS_API_KEY`: the last 30 days. With it: from the start of the previous water year. A 403 stops the fetch and the run exits 5. `--backfill` replaces the window with each station batch's full period of record, in windows of `backfill_years` (five) water years per request (`sources.plan_backfill`). It is a one-off keyed pull, not part of the monthly refresh.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                              # offline
uv run python -m dwr_telemetry.pipeline --mode demo --fresh   # offline smoke run (fixtures)
uv run python -m dwr_telemetry.pipeline --mode live --start 2026-12-01 --end 2026-12-03   # light live test (27 calls)
uv run python -m dwr_telemetry.pipeline --mode demo --hourly  # offline hourly smoke run
uv run python -m dwr_telemetry.pipeline --hourly --plan       # hourly batch table (offline)
uv run python scripts/build_series_seed.py                    # regenerate the seed (1 call)
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | Endpoints, `fields=` lists, batch size, the anonymous window, sibling seed paths, RISE sources |
| `data/lookups/series.csv` + `manifest.csv` | The committed seed and its provenance (checksummed, with the sibling seeds' checksums) |
| `src/dwr_telemetry/config.py` | Paths, generic User-Agent, rate limit, key loader |
| `src/dwr_telemetry/sources.py` | `Request` + planners (inventory, daily batches of 50 stations, full-history backfill, archive), water years, default windows |
| `src/dwr_telemetry/fetch.py` | Plain session (Token header, no cache), paging, 404 = zero records, 403 = stop, minimize-then-save, `manifest.json`, `fetch_log.json` |
| `src/dwr_telemetry/privacy.py` | The #93 rule on raw JSON records |
| `src/dwr_telemetry/parsers.py` | Page → frame; rejects truncated pages and unrequested fields |
| `src/dwr_telemetry/schema.py` | Columns, types, keys, `validate()` |
| `src/dwr_telemetry/seed.py` | Scope rules, sibling series, build / load / write the seed |
| `src/dwr_telemetry/hourly.py` | Hourly values (#153): plan (water year x division batches, one parameter a request), batch table, request status from the hourly manifest, publication one CSV per complete water year |
| `src/dwr_telemetry/clean.py` | Inventory → stations / series / parameters; daily filtered to in-scope pairs; X/Y tables |
| `src/dwr_telemetry/audit.py` | Privacy (gating), seed drift, empty series, flags vs `stationflags`, codes vs `telemetryparams`, summary |
| `src/dwr_telemetry/pipeline.py` | CLI: retrieve → audit-raw → clean → audit → publish; exit codes 0, 1, 2, 3, 5 |

## Design decisions

- **Verbatim DWR names**, renamed only where a shared helper needs it (`latdecdeg` → `latitude`).
- **Units travel with values** (`measUnit`, `parameterUnit`): DWR's `telemetryparams` has no units, and 19 codes come in more than one.
- **Join through `co_pipeline_core.reference`** (#122): `divisionName`, `waterDistrictName`, `telemetryparams`, `stationflags`. No vendored code lists.
- **Daily requests ask for the union of a batch's parameters** (the API takes comma-separated `abbrev` and `parameter`); `clean` keeps only in-scope pairs, so out-of-scope values (streamflow's `DISCHRG`) are fetched but never published.
- **Hourly is its own long-running mode (#153, maintainer decision: hourly for every series, no 15-minute raw).** `--hourly` plans water year x division batches, newest first, one parameter a request, so DWR returns only rows we keep (the daily union would cost 25% more rows). The pages go under `data/original/dwr_rest/hourly/` with their own manifest, which records each request's page count and the zero-record answers. A resumed run therefore skips saved pages without reading them, and a daily `--fresh` run never clears the tree (`pipeline._keep`). The hourly endpoint includes `endDate`'s midnight, so a request ends at the next October 1 and `hourly.request_frame` drops that hour. A water year is published (`telemetry_hourly/wy<YYYY>.csv`) once all its requests are complete; it is split by division if it would pass the 2.5 GiB Dataverse limit. A 403 exits 5 and the hourly summary names the resume command. The full record is about 326 million rows, 9,677 calls and about 136 keyed days (README).
- **USBR stations are left to RISE** (`out:rise`), as reservoir-storage does.
- **Archive tables are opt-in** (`--archive`): 470,000 rating-table rows are not a monthly refresh.
- **Fixtures are minimized** like live pages (no well names in git).

## Test coverage

Offline, from trimmed real responses (2026-12-09: seven stations covering every scope, one well; three days of daily values; six field measurements; slices of the rating and shift tables; one real hourly response across the WY2026/WY2027 boundary). `test_sources` (URL contract, batching, windows, backfill plan), `test_fetch` (paging, 404/403, minimize before write, no cache, Token header), `test_clean` (in-scope filter, X/Y order, new series, reference codes), `test_seed` (scope rules, checksum, no sibling overlap), `test_pipeline_integration` (demo end to end, units, reference joins, exit 5), `test_personal_info` (GOVERNANCE.md rule 6), `test_disclaimer` (#92), `test_hourly` (#153: batch order, one parameter a request, the window and its closing midnight, the seed plan covers every in-scope series, batch sizes and keyed days, resume without re-reading pages, exit 5 with the resume point, the daily `--fresh` keeps the hourly tree, the split by division over the Dataverse limit, the CLI). 40 tests.

## Known limitations

- No 15-minute raw values (`telemetrytimeseriesraw`): the maintainer chose hourly only (#153). The hourly retrieval is built but had not run as of 2026-12-09; it takes about 136 keyed days at the observed limit.
- The monthly refresh without a key covers 30 days. `--backfill` pulls the full keyed history (202 requests, about 480 calls, at most 13.7 million rows). It was not run on 2026-12-09 because the shared key's daily limit was spent (#153).
- Rating-table rows with a blank `ratingTableName` cannot be tied to a station.
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step (#36).
