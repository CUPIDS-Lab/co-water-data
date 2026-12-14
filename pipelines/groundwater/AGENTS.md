# AGENTS.md — groundwater pipeline

Read this before touching the pipeline. It implements issue [#98](https://github.com/CUPIDS-Lab/co-water-data/issues/98): Colorado DWR water-level wells, their measurements, and the geophysical-log wells and aquifer picks, person-free. A thin domain package over `co_pipeline_core` (`../_core/`), stamped from `pipelines/well-permits/`.

## Personal information

`docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93) and `co_pipeline_core.personal_info` (#115):

1. **Never fetch personal columns.** Each table's `fields=` list (`sources.WELL_FIELDS`, `LEVEL_FIELDS`, `LOG_WELL_FIELDS`, `PICK_FIELDS`) is wrapped in `personal_info.check_fields`. Left out: `wellName` (often the owner's surname), `contact`, `section`, quarters, footage (`coordinatesNs`… / `coordsns`…), `locationNumber` / `locnum`, and the picks' free-text `comment`. Never request a page without `fields=`.
2. **Coordinates.** A water-level well with `publicationName` set is on a DWR published monitoring network: identified by its data source, it keeps full precision (`monitoring_network = True`, blank `coord_precision_deg`). Every other water-level well and every geophysical-log well is rounded to 0.01°. Never grant the exception from a name or an inferred owner.
3. **Residual risk.** The audit reports, for each well table, rows over 0.01° outside the exception (must be 0) and the cells holding exactly one rounded well. The lone-well count is informational: the maintainer accepted 0.01° rounding as-is for those wells on 2026-12-09 (9,530 water-level wells and 3,944 log wells then; decision log), so it does not need sign-off before a deposit.

`tests/test_personal_info.py` enforces 1 and 2 offline.

## Modes

| Mode | Fetches | Calls | Key |
|---|---|---|---|
| `demo` | nothing (fixtures) | 0 | no |
| `live` (monthly CI) | wells and log wells per division; levels and picks modified in the last `recent_days` (720), one 30-day `min-modified`/`max-modified` window at a time; the USGS cross-walk | about 65 DWR + 210 USGS | no |
| `history` | `live` + every well's full level history and every picked log well's picks (one request each) | about 29,000 | yes |

`wellmeasurements` and `geoplogpicks` accept only `wellId` or a `modified` window within two years, which is why the monthly run can't hold the full record. `history` is resumable (`--no-fresh --vintage <date>`) because pages already on disk are skipped; `--network-only` limits it to the ~1,800 monitoring-network wells, `--wells 1,2,3` to a sample. `--levels-base <water-levels.csv>` merges the run's measurements onto a previous history vintage (latest `modified` wins; base rows keep their own `snapshot_date` and `run_id`), so a monthly run can publish the full record once CI can read the last history deposit.

## Layout

| Path | Responsibility |
|---|---|
| `src/groundwater/sources.py` | Person-free column lists; URL builder; `discover` (monthly) and `discover_history` (per well) |
| `src/groundwater/fetch.py` | The only writer to `data/original/<source>/<vintage>/`; page walking; 404 = no records; 403 retried, and three throttles in a row stop the run's requests; URLs recorded in `_urls.json`; errors to `data/audit/fetch_errors.json` |
| `src/groundwater/parsers/dwr_rest.py` | Page → typed frame with exactly the fetch columns; local measurement dates |
| `src/groundwater/clean.py` | Latest row per key, DWR division / district names on the two well tables (`with_reference_names`, from `co_pipeline_core.reference`, #122), coordinate rounding with the network exception, stamps, validation, CSVs + `provenance.csv` |
| `src/groundwater/schema.py` | Published column lists and pandera contracts |
| `src/groundwater/audit.py` | Summary with the personal-information checks, coverage, sources, networks, join-key counts |
| `src/groundwater/usgs.py` | The USGS cross-walk (#155): request URLs (no geometry, a `properties=` list), parsers, `build_crosswalk`, span comparison |
| `src/groundwater/pipeline.py` | CLI |
| `docs/survey-notes.md` | What the endpoints allow (checked 2026-12-09) |

## Design decisions

- **Keys:** `wellId` for wells and log wells; `wellId` + `measurementDate` for levels; `wellId` + `aquifer` for picks. When the monthly window and a history pull both hold a row, the most recently `modified` wins.
- **Harmonization:** `receipt` / `permit` join to `pipelines/well-permits/`, `wdid` to structures and `pipelines/water-rights/`, `usgsSiteId` to USGS groundwater sites through `usgs-crosswalk.csv`. The audit counts how many wells carry each.
- **USGS cross-walk (#155):** rebuilt on every live run (about 210 USGS calls, under 3 minutes) into `data/processed/`, not committed as a seed: USGS end dates move monthly, so a committed copy would be stale by the next refresh. It describes USGS's record and does not copy USGS values: DWR's `water-levels.csv` is the one copy of USGS-measured levels (a 200-well sample matched USGS's measurement days at 184 wells). Requests set `skipGeometry=true` and name their columns; the USGS station name (a local well number encoding township, range, section and quarters) is never requested. DWR's 15 `RGDSSP..` values are not USGS ids and are left out.
- **`measurementBy` and `dataSource` are kept**: they hold agencies and report citations, not private people (all 23,000 wells checked 2026-12-09).
- **`snapshot_date` is the UTC date of the run.** Raw pages for each run sit under their own date folder.

## Limits

- The anonymous limit (1,000 calls a day per IP, shared) rules out `history` without a key.
- **The key has a daily call limit too, and the per-well history is call-bound.** On 2026-12-10 the first `--mode history --network-only` pull stopped after 1,166 of the 1,813 network wells' level histories: DWR answered `403 "Error: Exceeded Call Limit"`. That was after about 2,020 keyed calls that day by this pull and others (a 786-call streamflow window among them); other sessions may share the key. At about 2,000 calls a day, the remaining network wells and picks (about 6,100 calls) take about three more keyed days, and the full `history` (about 29,000 calls) about 15. Resume each day with `--no-fresh --vintage 2026-12-10` on the machine that holds `data/original/`. The monthly `modified` windows are anchored to `--vintage`, so a resume finds the windows the first day saved instead of asking for a new set (before 2026-12-14 each resume re-requested about 24 windows).
- **Circuit breaker.** After `GROUNDWATER_MAX_THROTTLED` (3) requests in a row fail on a throttle, `fetch_all` stops asking: the rest go to one `skipped_after_throttle` entry in `fetch_errors.json` (with their keys) and the run exits 2. Before this, a spent limit meant retrying each remaining well (five tries each) for hours.
- Division 1's wells page is about 12 MB of JSON. DWR answers a modified-date query in time that grows with the window, not the page: on 2026-12-09 a 30-day window returned in seconds while the two-year window did not return within 25 minutes, even 10 rows at a time. Hence `window_days: 30` in `sources.yaml`, and 10,000-row measurement pages (`page_sizes`).
- A failed request is recorded in `data/audit/fetch_errors.json` and the run still publishes what it got, but exits **2** (partial), so the monthly CI fails rather than shipping an empty table silently.
- USGS's own level values are not pulled (see the cross-walk decision above); the 526 wells whose USGS record runs past DWR's are listed by comparing `usgs_levels_end` with `porEnd`.
- `usgsSiteId` locates a rounded well to about 50 m. It is published as-is on every well under GOVERNANCE.md's authoritative-ID rule (maintainer decision, #186), so for those wells the 0.01° rounding does not hide the location; the audit still counts them, for the record.

## References

- DWR REST help: https://dwr.state.co.us/Rest/GET/Help (groundwater section)
- `docs/governance/GOVERNANCE.md` §Personal information in public agency records; `pipelines/_core/README.md`
