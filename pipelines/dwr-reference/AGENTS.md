# AGENTS.md — dwr-reference pipeline

The architecture brief. Read this before adding a reference table, regenerating the lookups, or making another pipeline join to them.

## What this project is

The foundation of the DWR data-liberation epic (#104), issue [#94](https://github.com/CUPIDS-Lab/co-water-data/issues/94): the DWR code lists every other DWR dataset joins through — the 15 REST `referencetables/*`, the stream network (`analysisservices/watersourcerouteframework`), and the attribute tables of the four CDSS boundary shapefiles — as **committed, versioned lookups** in `data/lookups/`, with a version check that flags when DWR changes one.

**How it differs from the time-series pipelines:**
1. **The deliverable is committed.** `data/lookups/*.csv` + `manifest.csv` are tracked in git and read by every pipeline through `co_pipeline_core.reference.load()` (one copy, issue #94). `data/processed/` is each run's regenerable output, as elsewhere.
2. **Not long-format.** Each table keeps its own columns (DWR's field names verbatim) and a declared key (`schema.REST_KEYS`, `schema.BOUNDARY_TABLES`). `co_pipeline_core.clean` (which assumes `datetime`/`variable`) is not used; provenance, the fetch session and the raw profiler are.
3. **An empty answer is an error.** A reference table always has rows, so HTTP 404 or a non-zip download is logged as a failure, not skipped.
4. **No API key.** 16 anonymous REST calls + 4 file downloads per run. The pipeline never sends `CDSS_API_KEY`.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                              # offline
uv run python -m dwr_reference.pipeline --mode demo --fresh   # offline smoke run (fixtures)
uv run python -m dwr_reference.pipeline --mode live --fresh   # live pull + version check
uv run python scripts/build_reference_seed.py                 # regenerate data/lookups/
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | Endpoints, the `fields=` list per table, GIS file names and CDSS "last updated" dates |
| `src/dwr_reference/config.py` | Paths, generic User-Agent, rate limit |
| `src/dwr_reference/sources.py` | `Artifact` + `discover()` (URLs from `sources.yaml`, no I/O) |
| `src/dwr_reference/fetch.py` | Download, payload check (JSON `ResultList` / zip magic), sha256 manifest, `fetch_errors.json` |
| `src/dwr_reference/parsers.py` | REST JSON → frame (rejects partial pages and unrequested fields); stdlib DBF reader for the shapefile attributes; `.prj` reader |
| `src/dwr_reference/schema.py` | Keys per table, boundary column renames, `validate()` |
| `src/dwr_reference/clean.py` | One CSV per table + `provenance.csv` + `manifest.csv` |
| `src/dwr_reference/audit.py` | `integrity` (gating FKs), `reconcile_boundaries` (informational), `version_check` (vs `data/lookups/`), `summary` |
| `src/dwr_reference/seed.py` | Copy a good run into `data/lookups/` (refuses partial runs and integrity failures) |
| `src/dwr_reference/lookups.py` | Re-exports `co_pipeline_core.reference` |
| `src/dwr_reference/pipeline.py` | CLI: retrieve → audit-raw → clean → audit → publish; exit codes 0–4 |
| `scripts/build_reference_seed.py` | The seed builder: live run + `--update-lookups` |
| `../_core/src/co_pipeline_core/reference.py` | The shared loader every pipeline imports |

## Design decisions

- **Verbatim DWR column names** (`waterDistrict`, `gnisId`, `TributaryToGnisId`), not snake_case: a lookup must join to raw DWR responses on the same name. Boundary DBF fields are renamed *into* that vocabulary (`DISTRICT` → `waterDistrict`).
- **Lookups change only through the seed builder.** `scripts/build_reference_seed.py` rewrites `data/lookups/` from a fresh live run after every table parsed and the integrity checks passed; `manifest.csv` records each CSV's sha256 and a test fails on a hand edit. Log each regeneration in `docs/reference/decision-log.md`.
- **Version check = exit 4 in live mode.** The monthly CI refresh turns red when DWR changes a code list; the diff is in `data/audit/reference_changes.json`. Demo mode reports but does not gate (its stream-network fixture is trimmed).
- **Boundary zips are archived, not committed** (repo binary policy). Their URL, size, sha256 and CRS are committed in `manifest.csv`; the bytes go to `data/original/dwr_gis/` and into the Dataverse deposit. A changed zip with unchanged attributes still shows as `changed (zip bytes changed)`.
- **The direct file-server path** (`https://dnrftp.state.co.us/CDSS/GIS/<file>.zip`) answers anonymously; the CDSS page's `?u=anonymous&p=anonymous&path=` links go through a CrushFTP web login, and the CDSS page itself refused a scripted client (403) during the 2026-12-09 survey. The 2015 Socrata GIS entries are dead.
- **`fields=` on every request** (issue #93) even though no reference table names a person: only named columns are ever cached, `sources.discover` passes each list through `co_pipeline_core.personal_info.check_fields`, and a response carrying an unrequested column fails to parse.
- **Join integrity is gating, boundary reconciliation is not.** A district without a division, or a stream whose parent is missing, breaks downstream joins (exit 2). The 1996–2016 shapefiles disagreeing with today's REST names is a fact to document, not a pipeline failure.

## Test coverage

Offline, from trimmed real responses (`tests/fixtures/rest/*.json` as returned on 2026-12-09, the stream network cut to four closed tributary chains; `tests/fixtures/gis/*.zip` holding only the real `.dbf` and `.prj`). `test_parsers` (types, leading zeros, partial pages, unrequested fields, DBF, CRS), `test_sources` (URL contract, no key), `test_fetch` (payload checks), `test_schema` (keys), `test_audit` (integrity, reconciliation, version diff), `test_pipeline_integration` (demo end to end in a temp tree), `test_lookups` (committed tables: checksums, counts, joins), `test_sibling_joins` (the other pipelines' seeds resolve counties, divisions and districts), `test_personal_info` (GOVERNANCE.md rule 6 via `co_pipeline_core.personal_info`, #93), `test_disclaimer` (#92).

## Known limitations

- Groundwater management districts do not reconcile between the shapefile (13) and REST (14 + `UNKNOWN`); see the README caveats.
- The other pipelines do not yet enrich their outputs from these lookups; `tests/test_sibling_joins.py` proves their seeds join. Wiring a pipeline to `co_pipeline_core.reference` is a per-pipeline change.
- The Dataverse deposit (the archived copy of the zips) is draft-only in CI; publishing a DOI is a human step.

## How to add a reference table

1. Add it to `data/lookups/sources.yaml` (path + `fields`), and its key to `schema.REST_KEYS`.
2. Save a real response as `tests/fixtures/rest/<name>.json`.
3. Run `scripts/build_reference_seed.py`, review `git diff data/lookups/`, update the README table, the data dictionary and the decision log.

## Out-of-scope uses

These are administrative code lists, not legal descriptions: a district boundary polygon does not settle a water-rights question, and the shapefiles are old (1996–2016). Use the State's current maps and decrees for anything with legal weight.
