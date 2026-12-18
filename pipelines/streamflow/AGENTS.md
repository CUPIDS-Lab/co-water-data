# AGENTS.md — streamflow pipeline

The architecture brief. A returning maintainer or AI agent should be able to read this and add a source without re-reading every Python file.

## What this project is

A data-liberation pipeline that pulls **Colorado stream/river flow** (daily mean discharge, cfs) at every Colorado river gage (the #76 scope rule) from two public APIs — **USGS NWIS** (federal; the national record) and **CO DWR/CDSS surface water** (state) — into one tidy long-format CSV. It implements issue [#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10) of the Colorado Water Data Hub and is **stamped out from the sibling `reservoir-storage` pipeline** (#9): same PUDL/BoulderPublicData convention (immutable originals, per-source parsers, a harmonized canonical schema, reconciliation against truth), with the domain swapped (`site_*` not `reservoir_*`; `discharge_cfs` not `storage_af`).

## Quickstart

```bash
uv sync
uv run pytest                 # 61 tests, offline
# then run notebooks/streamflow-pipeline.ipynb top to bottom, OR the headless twin:
uv run python -m streamflow.pipeline --mode demo --fresh    # offline smoke test
uv run python -m streamflow.pipeline --mode live --fresh \
    --sites 09095500,09106150,06714000                      # live sample
uv run python -m streamflow.pipeline --mode live --fresh --recent \
    --base history/streamflow.csv                            # monthly: window onto history
uv run python -m streamflow.pipeline --mode live --no-fresh \
    --sources dwr_cdss --division 1                          # one DWR backfill batch (README)
uv run python scripts/build_sites_seed.py                    # regenerate the seed
```

**Notebooks are committed output-free** via the repo-root `nbstripout` filter (`uv run nbstripout --install` once per clone; clones without it just skip it).

## Layout

| Path | Responsibility |
|---|---|
| `notebooks/streamflow-pipeline.ipynb` | Thin orchestration — all four stages (retrieve/audit/cleanup/publish) in one notebook. |
| `src/streamflow/schema.py` | `LONG_COLUMNS`, pandera `CanonicalLong`, `normalize_long` (day-floor + dedupe). |
| `src/streamflow/sources.py` | `Source` ABC + `Artifact` + the 2 source clients (discover/ingest). |
| `src/streamflow/config.py` | Paths, HTTP defaults, `get_sources()`, reads `lookups/sources.yaml`; env-tunable rate/retries. |
| `src/streamflow/fetch.py` | Idempotent downloader (requests-cache + tenacity); throttle-retry; writes `data/original/`. |
| `src/streamflow/parsers/*.py` | Per-source response → tidy long: `usgs_waterdata` (USGS OGC API, vintage `ogcapi`), `usgs_nwis` (legacy WaterServices raw files, vintage `current`), `dwr_cdss`. |
| `src/streamflow/clean.py` | Orchestrator: ingest all → concat → validate → write CSV + provenance. |
| `src/streamflow/audit.py` | `profile_raw`, `audit_processed`, `coverage_report`, `variables_report`, `reconcile`, **`reconcile_cross_source`**. |
| `src/streamflow/scope.py` | **The scope rule (#76):** `build_seed` classifies every enumerated station (structured fields, never names) and assigns `scope` + `status`. Pure; fixture-tested. |
| `src/streamflow/stations.py` | Per-gage catalog URLs + parsers and the USGS↔DWR cross-link resolver. |
| `scripts/build_sites_seed.py` | Fetches the four station catalogs (USGS series + locations, CDSS surface-water + telemetry stations; the CDSS calls name their columns with `fields=`) and writes `sites.csv` via `scope.build_seed`. Every run (`clean.run`) also writes the published `data/processed/sites.csv`: the seed + DWR division / district names from `co_pipeline_core.reference` (#122). |
| `src/streamflow/provenance.py` | Per-extract `provenance.csv` writer + sha256. |
| `data/{original,processed,audit,lookups}/` | Immutable raw · deliverable CSV · reports · crosswalks/config. `lookups/station_class_review.csv` is the one hand-edited seed input: reviewed station classes the builder applies. |
| `docs/` | Survey notes, data dictionary, filter-pivot recipes. |

## Design decisions

- **Two sources that OVERLAP (the central fact).** Unlike reservoir's disjoint DWR/RISE, DWR surface water **re-serves** many USGS gages (`dataSource=USGS`). The same gage appears under both slugs, joined by `usgs_site_no` in `sites.csv`. `source` is in the composite key so they coexist as distinct rows; **never treat them as independent** — de-dup to one source for analysis: **USGS where it is active, DWR after USGS discontinuation.** USGS is not always current: its daily values end in 2007 for 06714000, 06738000, 06752000 and 06754000 and at the end of 2024 for every Colorado Rio Grande-basin gage, and the DWR copy carries most of them forward (not 06738000, whose DWR copy ended in the 2013 flood). The overlap doubles as a free accuracy check: `audit.reconcile_cross_source` (on the 33 pairs of the 2026-06 seed: 97.6–100 %, median 100 %).
- **Scope by rule, not by hand (#76).** The seed is enumerated, not curated: every Colorado station with a daily-discharge record from both sources, each row carrying `scope` (`in` / `deferred:conveyance` / `deferred:storage` / `out:non-stream` / `out:outside-colorado`) and `status` (`active` / `discontinued`). Classes come from structured fields (USGS site type, DWR telemetry `stationType`, the cross-linked USGS gage, or a reviewed override), **never from names** (a name test misfiles Palisade's "GRAND VALLEY DIV"). Stations nothing classifies stay `in` as `unclassified`. Ditches, canals and tunnels are deferred to #97, not dropped. Read `src/streamflow/scope.py` before changing the rule; record any change in the decision log and regenerate the seed with the builder.
- **Two refresh tiers.** `--tier active` (default; the monthly CI refresh → `streamflow.csv`) and `--tier discontinued` (a one-off frozen extract → `streamflow-discontinued.csv`); `--tier all` → `streamflow-all.csv`. `--sites` overrides the tier and the scope. `config.outputs_for(tier)` names the files.
- **`--sites` matches `site_id` OR `usgs_site_no`.** Because the two sources use different id namespaces (USGS number vs DWR abbrev), the sampling key is the USGS number — passing `--sites 09095500` selects both that USGS gage and its DWR mirror.
- **Monthly = recent window merged onto the history (#128).** `--recent` asks both sources from October 1 of the previous water year (`time=` for USGS, `min-measDate` for DWR); windowed raw files are saved as `…_since<YYYYMMDD>.json`, so they never stand in for a full-history file. `history.merge_onto_base` streams the base and keeps the run's row on the composite key; base rows outside the window are kept. A base ending before the window exits 5; a missing `--base` publishes the window alone and the summary says so. The workflow downloads the base from `STREAMFLOW_BASE_URL`.
- **Full history per gage, different coverage per gage.** Each gage is pulled for its entire record (USGS clamps to POR; CDSS clamps to its station POR). Retrieval gotchas: **USGS** (OGC API) pages at ≤ 50,000 rows via a `next` cursor, which `fetch.collect_ogc_pages` follows; **DWR** needs `min-measDate`/`max-measDate` (not `startDate`), `measType=Streamflow` (not `DISCHRG`), and the value field is `value` (not `measValue`). See `coverage_report`.
- **Day resolution is the grain.** `normalize_long` floors timestamps to the date and keeps the latest reading per `(source, site, day, variable)` before validating.
- **Tidy long, not wide.** One row per `(source, site_id, datetime, variable)`. Wide views are recipes (`docs/filter-pivot-recipes.md`).
- **Ice/missing harmonized to NA.** CDSS encodes ice-affected days as the impossible discharge `-999` (`U`/`Ice` flag); the DWR parser maps negative discharge → NA, matching USGS's NA. The flag is preserved so the *reason* stays in `qa_flag`.
- **`vintage` selects the parser:** `ogcapi` for USGS since #74 (`current` for legacy USGS raw files and for DWR); the snapshot time is in `provenance.csv:retrieved_at`, the parser in `provenance.csv:parser_module`. Composite key enforced unique in pandera.
- **`src/streamflow/` not `scripts/`.** Deliberate deviation from the data-liberation template's `scripts/` convention, for consistency with the parent repo's `src/<pkg>/` + thin-notebooks architecture (see the root `AGENTS.md`, "How we work").
- **No network on import.** Only `fetch.py` touches the network, and only when a notebook/CLI calls it.
- **Errors durable, not fatal.** A failed fetch → `data/audit/fetch_errors.json`; a failed parse → `data/audit/extraction_errors.json`; the run continues. `clean.run(fail_on_empty=True)` turns a zero-row result into a hard error.

## Test coverage

All three parsers are fixture-tested against **real** (trimmed) API responses (`tests/test_{usgs_waterdata,usgs_nwis,dwr_cdss}.py`; the two USGS fixtures are the same gage and days through each API, and a test asserts they parse identically), including the ice-sentinel→NA regression and the DWR `value`-not-`measValue` guard; a **multi-source integration test** asserts the combined frame satisfies the schema + composite-key uniqueness and that the overlap values agree; `test_sources.py` pins the URL contract + sites filter; `test_audit_cross_source.py` checks the cross-source reconciliation math; `test_schema.py` guards the contract; `test_fetch.py` covers progress rendering and the OGC cursor walk (merge, no truncation on a failed page, never leaving the host, 404 = no data); `test_stations.py` asserts the committed seed carries station coordinates (lat/long within Colorado), that the enumeration helpers (OGC and legacy RDB) parse coordinates/county/POR, and that the published `data/processed/sites.csv` names every coded Colorado DWR station from `co_pipeline_core.reference` (#122); `test_scope.py` runs the #76 rule on trimmed real catalog records (`fixtures/seed_catalogs_sample.json`: Palisade stays a river gage despite "DIV" in its name; canals deferred; springs and out-of-state stations out; review overrides; HUC basins; DWR well structures out with names withheld; DWR division / district codes; DWR's numeric `stationNum`; tiers) and checks the committed seed and the fetch circuit breaker; `test_sources.py` also checks that the CDSS key never lands in a URL (#108); `test_pipeline_exit.py` checks that a partial retrieval exits 4 and is reported in the summary (#128); `test_history.py` covers the monthly window and its merge onto the history (the run's row wins on the key, base rows kept, date order, a base ending before the window exits 5, the window's URLs and file names, the division batches covering the active DWR tier, the CLI). 61 tests; the suite runs offline with no network.

## Known limitations

- **⚠️ CDSS daily limits (HTTP 403), keyed too.** CDSS caps calls and rows per day (anonymous: 1,000 calls and 600,000 rows; the body reads "Exceeded Daily Data Limit"). A **CDSS API key** (`$CDSS_API_KEY`, the CI secret of the same name, or the git-ignored `dwr_api.json`; sent in the `Token` header since #108) raises the limit but **does not lift it**: on 2026-12-09 the keyed active-tier pull stopped after 207 of 786 DWR series (2.45 million rows) with a 403 (#128, `docs/audits/qa/2026-12-09-streamflow-keyed-refresh.md`). The full DWR half is about 10.7 million rows, so (maintainer decision, 2026-12-09, #128) the full history is a one-off backfill in five division batches over about five keyed days (README, "One-time DWR history backfill"), and the monthly run pulls only `--recent` and merges it onto the deposited history with `--base` (`streamflow.history`). DWR's copies of USGS gages stay in. When a throttle outlasts the retries, `fetch_all`'s circuit breaker stops asking that source after `STREAMFLOW_MAX_THROTTLED` (3) throttled requests in a row and lists the skipped gages in `fetch_errors.json`; the run then **exits 4** and `summary-latest.md` reports the missing series. `--no-fresh` resumes on the same machine; CI keeps nothing between runs, so it cannot. USGS has no daily cap; `USGS_API_KEY` raises its rate limit.
- **Size and time (measured 2026-12-09, #128).** USGS 336 series: 18 minutes, 2.1 GB of raw JSON, 5.2 million rows. DWR: about 2.5 s a series at `STREAMFLOW_RATE_LIMIT=2`. The full active tier projects to about an hour, about 15.9 million rows, a ~2.0 GB CSV (126 bytes a row; Parquet is 31 times smaller) and about 5 GB of raw JSON. Peak memory was 6.5 GB for 7.6 million rows, 5.2 GB once `pipeline.run` releases the cleaned frame before the audits (about 11 GB projected for the full tier; GitHub's public-repo runners have 16 GB). The monthly workflow frees runner disk for this pipeline and allows 300 minutes.
- **The history backfill is done (2026-12-16 to 2026-12-18, #128).** The keyed daily limit is about 5.0 million rows: the earlier 2.45 million was a shared key's remainder. The full active tier from saved files: 15,405,829 rows, a 1.95 GB CSV, 14 minutes, a 10.1 GB peak (inside a 16 GB runner, with little headroom for a much larger tier). Cross-source: 272 pairs, median 99.4% agreement. The vintage still has to be deposited and `STREAMFLOW_BASE_URL` set before the monthly run merges onto it.
- **The monthly window is verified with the key (measured 2026-12-10, #128).** `--recent` from 2025-10-01: 1,122 of 1,122 series in 16.5 minutes, 0 errors, no throttling, exit 0; 435,786 rows (DWR 308,766 in 786 calls, under even the anonymous daily limit), a 55 MB CSV (`docs/audits/qa/2026-12-10-streamflow-keyed-window.md`). Not yet verified: the history backfill and a window merged onto it with `--base`. On a window the cross-source check reads low (median pair 83% against 99.3% on the full record, worst 06720990 at 6%). That is expected: DWR's values flagged `A` agree with USGS 100%, and the disagreement sits in DWR's unapproved values (mostly flag `U`) for the current water year. Don't read a low window agreement as a mapping error.
- **Seed is a dated snapshot.** `status` is measured from the build date (active = record ends within 365 days), so re-run `scripts/build_sites_seed.py` before a refresh season; it also picks up new gages. 209 in-scope CDSS stations are `unclassified` (15 active), and a few CDSS records with no coordinates and a `state` of CO may lie outside Colorado; reviewing them is a student-sized task (add rows to `station_class_review.csv`). CDSS lists 325 stations without an `abbrev` (323 are USGS gages); the daily endpoint needs an abbrev, so they are not listed, and their USGS rows cover them.
- **Discharge only.** `gage_height_ft` is declared in the schema but not pulled; add a parameter to `sources.yaml` + map the code in the parsers (no contract change).
- **Single response shape per source** (no vintage bands yet); add `parsers/<source>_<vintage>.py` if a source's API response shape changes.
- **USGS retrieval moved to the OGC API (#74).** WaterServices (`waterservices.usgs.gov`) is decommissioned on **2027-02-22**, so `usgs_nwis` now pulls from `api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items` (vintage `ogcapi`, parser `usgs_waterdata`). The slug is unchanged because the record is the same: on 2026-12-09 the two APIs agreed on 1,152,093 of 1,152,133 shared days across all 33 seed gages (the 40 differences are recent provisional values USGS has since withheld; see `docs/survey-notes.md`). Pages cap at 50,000 rows; `fetch.collect_ogc_pages` follows the `next` cursor and never saves a truncated series. An optional `USGS_API_KEY` (sent as the `X-Api-Key` header, only to USGS) raises the rate limit. Raw files saved under the legacy vintage still parse with `parsers/usgs_nwis.py`. Station metadata moved too: `scripts/build_sites_seed.py` and `stations.usgs_locations_url` / `usgs_daily_series_url` use the OGC `monitoring-locations` and `time-series-metadata` collections, and the rebuilt seed matched the committed one row for row (only end dates moved). No live code path calls WaterServices; `parsers/usgs_nwis.py` and `stations.parse_usgs_sites` remain only to read files saved before the shutdown.

## How to add a new source / vintage

1. Add a `Source` subclass in `src/streamflow/sources.py` and register it in `SOURCES`.
2. Add its config block to `data/lookups/sources.yaml`.
3. Add a parser `src/streamflow/parsers/<source>.py` exposing `parse(path, artifact) -> DataFrame`.
4. Add a fixture in `tests/fixtures/` + a `tests/test_<source>.py` with a known-value assertion.
5. Add the source's variable codes to `data/lookups/concepts.yaml` with caveats.
6. Run `audit.audit_processed()`, `audit.reconcile_cross_source()`; investigate any mismatch.

## Out-of-scope uses

This dataset exists for public-interest water reporting and research. Repackaging it to enrich water-rights speculation, or to obscure rather than inform public drought and flood response, is out of scope; the maintainers ask downstream users to honor that. Gaged discharge is **regulated, not naturalized** flow — do not present it as undepleted hydrology. (Open data ≠ information justice.)

## References

- `docs/context/source-inventory.md` (Hub) — Theme 1 Water source catalogue.
- USGS Water Data OGC API (used since #74): https://api.waterdata.usgs.gov/ogcapi/v1
- USGS WaterServices decommission notice: https://waterdata.usgs.gov/blog/api-waterservices-decom
- Legacy USGS NWIS daily values (offline after 2027-02-22): https://waterservices.usgs.gov/docs/dv-service/
- CO DWR/CDSS REST API: https://dwr.state.co.us/rest/get/help
- Sibling pipeline (shared architecture): `../reservoir-storage/AGENTS.md`
