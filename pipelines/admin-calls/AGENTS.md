# AGENTS.md — admin-calls pipeline

The architecture brief. A returning maintainer or AI agent should be able to read this and change the pipeline, or fix the daily archive, without re-reading every Python file.

## What this project is

A data-liberation pipeline for **Colorado's administrative water calls** from the **DWR REST API** (issue [#96](https://github.com/CUPIDS-Lab/co-water-data/issues/96), epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104)). It is a thin domain package over `co_pipeline_core` (`pipelines/_core/`), stamped from `climate-stations` (the closest DWR sibling) with `snowpack`'s layout.

**Two structural differences from the time-series siblings:**
1. **A call is an event, not a measurement.** One row per call, keyed on `call_number`, with set/release times — not `(site, datetime, variable, value)`. So the shared `co_pipeline_core.clean.run` (which de-duplicates on a time-series key) is not used; `clean.py` has its own small merge. Provenance, the session/retry/progress plumbing, raw profiling and the disclaimer still come from the core.
2. **Part of the dataset is not regenerable.** DWR overwrites `administrativecalls/active` in place. `archive.py` writes one dated snapshot per day to `data/processed/snapshots/active_calls_<date>.csv`, committed to git by `.github/workflows/daily-active-calls-archive.yml`. **Never edit, rename, or delete a file there.** Like snowpack's snapshots (#78), it is a source of truth, not a regenerable output; `data/processed/snapshots/` is the one committed path under `data/processed/`.

## Quickstart

```bash
uv sync
uv run pytest                                              # offline
uv run python -m admin_calls.pipeline --mode demo --fresh  # offline smoke test
uv run python -m admin_calls.pipeline --mode live --fresh  # two requests, no key needed
uv run python -m admin_calls.archive                       # today's snapshot (append-only)
uv run python scripts/build_structure_type_seed.py         # regenerate the well-type seed (~56 requests)
```

## Layout

| Path | Responsibility |
|---|---|
| `src/admin_calls/schema.py` | `RAW_TO_COLUMN` (DWR → snake_case), `CALL_COLUMNS`, `LONG_COLUMNS` (parsed frame), `TABLE_COLUMNS` (call table: `LONG_COLUMNS` + the #122 reference labels from `with_reference_names`), `ARCHIVE_COLUMNS` (no reference labels: snapshot columns never change), `CALL_TYPES`, the #93 rule (`is_well`, `redact_well_names`: a WDID's `structureType` from the seed decides, `WELL_NAME` only as a fallback; blank well names, round a calling well's coordinates via `co_pipeline_core.personal_info`), pandera `CanonicalCalls`, `admin_number_dates`. |
| `src/admin_calls/sources.py` | `Artifact`, `Source`, `DwrCallsHistorical`, `DwrCallsActive`, `build_url` (always `fields=`, never a key). |
| `src/admin_calls/fetch.py` | The core session (Token header to `dwr.state.co.us` only), `live_get` (cache bypassed, for the archive), retry (not on 403), paging via `pageIndex`, manifest. |
| `src/admin_calls/parsers/dwr_calls.py` | Response envelope → call frame (types, local dates, `is_active`, well-name rule). One parser for both endpoints. |
| `src/admin_calls/clean.py` | Ingest both → merge on `call_number` (later `modified` wins; tie → active) → add the DWR reference labels (`schema.with_reference_names`, #122) → validate → CSV + provenance. |
| `src/admin_calls/archive.py` | The daily snapshot: Mountain-time date, exclusive-create write, empty-list snapshot, staging `--out-dir`, `archive_index`, `load_archive`, CLI. |
| `src/admin_calls/audit.py` | `profile_raw` (core), `audit_processed` (incl. call WDIDs missing from the seed), `calls_per_year`, `active_consistency`, `archive_report` (gaps), `variables_report`. |
| `src/admin_calls/structure_types.py` | The WDID → `structureType` seed (#157): build from `structures` records, `batch_urls`, `write_seed`, `load`, `unseeded_wdids`. |
| `src/admin_calls/analysis.py` | Call-day recipes: `call_days_per_year`, `days_out_of_priority`. |
| `src/admin_calls/pipeline.py` | Headless CLI (retrieve → audit → clean → audit → publish); `--archive` adds a snapshot after a live run. |
| `data/lookups/sources.yaml` | Base URL, endpoints, page size, the 25 requested `fields`. |
| `data/lookups/structure_types.csv` + `manifest.csv` | The committed WDID → `structureType` seed and its provenance (checksummed). Regenerate only with `scripts/build_structure_type_seed.py` (about 56 requests) and log it in the decision log. |
| `data/processed/snapshots/` | **Committed, append-only** daily snapshots (`active_calls_<date>.csv`). |
| `docs/` | Data dictionary, call-analysis recipes, survey notes. |

## Design decisions

- **History is the source of record; the active list refreshes it.** The history already includes every call in effect (`dateTimeReleased` null). Both are pulled; `audit.active_consistency` checks they name the same open calls.
- **Snapshots are dated by Mountain time** (DWR administers on local days) and carry DWR's `ResultDateTime`, a `run_id`, and the SHA-256 of the raw response. The job runs at 18:37 UTC (11:37 MST / 12:37 MDT), after DWR's usual 08:00 call changes.
- **Snapshots are person-free CSVs, not raw JSON**, in the repo's snapshot location (`data/processed/snapshots/`, #78), so the #93 rule applies before anything is committed. The raw response's hash is kept so the snapshot can be tied to it.
- **The key goes in the `Token` header**, through the shared core's `make_session(cdss_api_key=…)` (#105/#108); URLs never carry it.
- **A fixed, generic User-Agent** (`config.USER_AGENT`): the repository URL, never a person's name or email.
- **403 is not retried**: on DWR REST it means the anonymous daily limit is spent.
- **Local-date day grain** for `set_date` / `released_date` (first ten characters of DWR's offset timestamp), as in climate-stations.

## The daily archive job

`.github/workflows/daily-active-calls-archive.yml` checks out `main`, runs `python -m admin_calls.archive --out-dir <staging>/snapshots-admin-calls` (which skips the day if `data/processed/snapshots/` already has it), and hands the staged file to the shared `.github/scripts/persist-snapshots.sh` — the same append-only committer the monthly refresh uses for snowpack (#78). That script adds only files new to the repo, refuses to overwrite a committed snapshot, and pushes to `main` as `github-actions[bot]` with a rebase-and-retry. It needs no secrets; `CDSS_API_KEY` is passed if the repo has it. If a day is missed (DWR outage, Actions outage), there is no way to recover that day's list — `audit.archive_report` lists the gaps, and the call history still has the calls themselves. GitHub disables scheduled workflows after 60 days without repository activity; the job's own commits count as activity.

## Test coverage

Parser against trimmed real responses (types, local dates, open calls, missing values, paging, bad envelopes); schema contract (every requested field mapped, unknown type and duplicate key rejected, admin-number decoding); privacy rule (well by type, non-well named WELL, name fallback, blank type); structure-type seed (checksum, coverage of the fixtures, batching, 404 batch); URL contract (fields, no key); fetch (Token header only to DWR, paging, 404); archive (columns + hash, Mountain-time date, never overwrite, one file per day, empty snapshot, failed request writes nothing, gap report, committed snapshots follow the contract); analysis (year split, overlap merge, open calls, seniority); demo end to end into a temporary tree; the State disclaimer. Offline; counted in the README.

## Known limitations

- Reach is not modeled (see `docs/call-analysis-recipes.md`); `analysisservices/callanalysisbywdid` is the per-structure answer and is not pulled here.
- The history shows each call's latest edit only; the as-published record begins with the first snapshot (2026-12-08).
- `AUTHORIZED DIVERSION` and `NONCONSUMPTIVE CALL` are named but not defined in DWR's documentation.

## Personal information (#93)

GOVERNANCE.md rules 1–3 and 6 apply: `fields=` names 23 of the 25 columns (none personal; the free-text `setComments` / `releaseComment` are dropped under rule 2, #142, and pre-#142 snapshots keep them); the call record has no `structureType`, so each location / priority / bounding WDID is looked up in `data/lookups/structure_types.csv` (#157; DWR's type, the field the structures pipeline #97 publishes, read from a committed seed rather than from that pipeline's output, so the two stay decoupled). A WELL or blank type is a well; a WDID not in the seed falls back to the name test (contains the word WELL). A well's name is blanked and, as the calling structure, its coordinates are rounded to 0.01° (`coord_precision_deg`); `tests/test_personal_info.py` is the rule-6 test. Committed snapshots are never rewritten under a newer rule.

## Out-of-scope uses

This dataset exists for public-interest water reporting, teaching and research. Do not present a stream-level "days out of priority" count as a specific water user's curtailment without checking DWR's per-structure call analysis. Structure names are kept for ditches, canals and reservoirs only (#93).

## References

- DWR REST help: https://dwr.state.co.us/rest/get/help (administrativecalls/active, administrativecalls/historical)
- Water-law background: `docs/reference/colorado-water/03-administration.md`
- Sibling: `../climate-stations/AGENTS.md`; shared core: `../_core/README.md`
