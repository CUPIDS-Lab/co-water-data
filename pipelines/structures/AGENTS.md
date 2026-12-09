# AGENTS.md — structures pipeline

The architecture brief. Read this before changing the scope, adding an endpoint, or regenerating the conveyance seed.

## What this project is

Issue [#97](https://github.com/CUPIDS-Lab/co-water-data/issues/97) of the DWR epic (#104): the DWR structures master list, water classes, and annual / monthly / daily diversion records, harmonized on `wdid` + `waterClassNum`, plus a cross-check of the conveyances' diversion records against their telemetry discharge. The conveyance structures #76 defers out of streamflow live here.

**How it differs from the time-series pipelines:**
1. **Relational, not long-format.** Each table keeps DWR's columns and a declared key (`schema.TABLES`). `co_pipeline_core.clean` (which assumes `datetime`/`variable`) is not used; provenance, the retry helper, `personal_info`, `reference` and the raw profiler are.
2. **Mixed personal-information rule.** Well rows lose name, alias and UTM and get 0.01° coordinates **in the fetch step, before the page is written** (`privacy.minimize_payload`); the session keeps no disk cache (`fetch.session`; `co_pipeline_core.fetch.make_session` always caches). `clean` re-applies the rule; the audit gates on it (exit 2).
3. **Scope is a seed, not a hand list.** `data/lookups/conveyances.csv` = every telemetry station DWR types `Diversion Structure`. Regenerate it only with `scripts/build_conveyance_seed.py` and log it in `docs/reference/decision-log.md`.
4. **Key-dependent depth.** Without `CDSS_API_KEY`: monthly records for the last 10 water years, no cross-check, no `--daily`. With it: full history + cross-check. A 403 stops the fetch and the run exits 5.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                              # offline
uv run python -m dwr_structures.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m dwr_structures.pipeline --mode live --water-districts 6   # light live test
uv run python scripts/build_conveyance_seed.py                # regenerate the seed (1 call)
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | Endpoints, `fields=` lists, batch sizes, date formats, the anonymous window |
| `data/lookups/conveyances.csv` + `manifest.csv` | The committed seed and its provenance (checksummed) |
| `src/dwr_structures/config.py` | Paths, generic User-Agent, rate limit, key loader, cfs-day constant |
| `src/dwr_structures/sources.py` | `Request` + planners (by division/district, WDID batches, telemetry batches), water years; every field list passes `personal_info.check_fields(mixed=True)` |
| `src/dwr_structures/fetch.py` | Plain session (Token header, no cache), paging, 404 = zero records, 403 = stop, minimize-then-save, `manifest.json`, `fetch_log.json` |
| `src/dwr_structures/privacy.py` | The #93 rule on raw JSON records |
| `src/dwr_structures/parsers.py` | Page → frame; rejects truncated pages and unrequested fields |
| `src/dwr_structures/schema.py` | Columns, types, keys, `validate()` |
| `src/dwr_structures/clean.py` | Per-table transforms (reference joins, class folding, obs-code eras) → CSVs + provenance |
| `src/dwr_structures/crosscheck.py` | Monthly total-diversion record vs summed telemetry |
| `src/dwr_structures/audit.py` | Privacy (gating), coverage, provisional share, summary |
| `src/dwr_structures/seed.py` | Build / load / write the conveyance seed |
| `src/dwr_structures/pipeline.py` | CLI: retrieve → audit-raw → clean → audit → publish; exit codes 0, 1, 2, 3, 5 |

## Design decisions

- **Verbatim DWR names**, renamed only where endpoints disagree (`waterclassNum` → `waterClassNum`) or a shared helper needs it (`latdecdeg` → `latitude`).
- **Join through `co_pipeline_core.reference`** (#122): `divisionName`, `waterDistrictName`, `ciuCodeLong`, `obsCodeLong` (by code and year). No vendored code lists.
- **From / to / group structure names are never requested**: they can be wells named for their owner; join their WDIDs to `structures`.
- **`measInterval` is part of the annual and monthly key** (DWR splits a period's value by recording interval).
- **The cross-check is informational**: a gage can measure part of a structure.
- **Fixtures are minimized** like live pages (no well names in git).

## Test coverage

Offline, from trimmed real responses (2026-12-09: Adams, Moffat and Roberts tunnels and a slice of district 4 with three wells, minimized). `test_sources` (URL contract, batching, dates, paging, no key), `test_fetch` (paging, 404/403, minimize before write, no cache, Token header), `test_clean` (joins, class folding, obs-code eras, `measInterval`), `test_seed` (rule, multi-WDID split, checksum, reference joins), `test_crosscheck` (Moffat), `test_pipeline_integration` (demo end to end, harmonized join, `--daily` needs a key), `test_personal_info` (GOVERNANCE.md rule 6), `test_disclaimer` (#92).

## Known limitations

- The full statewide `--scope active` pull (tens of thousands of WDIDs) needs a key and likely a raised limit from DWR; it is not in the monthly refresh.
- `stagevolume` and `comments` are not pulled (`comments` is free text that can name people).
- The seed's `waterDistrict` is the station's, which differs from the WDID's district for 24 rows.
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step (#36).
