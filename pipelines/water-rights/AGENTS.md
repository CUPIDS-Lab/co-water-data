# AGENTS.md — water-rights pipeline

The architecture brief. Read this before touching the pipeline. Repo rules (worktrees, explicit staging, one concern per PR) are in the repo-root `AGENTS.md`.

## What this project is

A data-liberation pipeline for the **Colorado DWR water-rights tabulation**: the net amounts (`waterrights/netamount`) and decree transactions (`waterrights/transaction`) endpoints of the CDSS REST API, published as three tidy tables. Issue [#95](https://github.com/CUPIDS-Lab/co-water-data/issues/95), epic #104. Stamped from `climate-stations` (the DWR/CDSS sibling) with `snowpack`'s layout, as a thin domain package over `co_pipeline_core`.

**How it differs from the siblings:**
1. **Not a time series.** Rights are a relational table, so the schema is three tables (net amounts keyed by `right_id`, transactions keyed by `transaction_id`, structures keyed by `wdid`), not the long `(source, site_id, datetime, variable)` shape. `co_pipeline_core.clean.run`, `schema.normalize_long` and `audit.audit_processed` assume that shape, so this pipeline keeps its own `clean`, `schema` and processed audit. It uses the core for config, the CDSS key loader, provenance records, retries (`get_with_retry`), the progress emitter, `profile_raw` and the disclaimer. `_core` was not changed.
2. **Statewide, paged.** No station seed: a live run pulls every right, partitioned by water division (1–7) and paged with `pageIndex` up to `PageCount`. `--water-districts` partitions by district instead for a sample.
3. **Personal information is removed at collection** (GOVERNANCE.md, #93): see below.
4. **Dated snapshots.** `vintage` is the retrieval date (UTC), not `"current"`.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                 # 38 tests, offline
uv run python -m water_rights.pipeline --mode demo --fresh                       # offline smoke test
uv run python -m water_rights.pipeline --mode live --fresh --water-districts 6   # 2 calls, ~7,700 rows
uv run python -m water_rights.pipeline --mode live --fresh                       # statewide, ~20 calls, ~485,000 rows
```

## Layout

| Path | Responsibility |
|---|---|
| `src/water_rights/config.py` | Paths, generic User-Agent, rate/retry settings, optional CDSS key, `get_sources()`. |
| `src/water_rights/sources.py` | `Artifact` (one endpoint × partition; pages on disk as `<partition>_pNNN.json`), `partitions()`, the two `Source` classes, URL builder (`fields=`, never a key). |
| `src/water_rights/fetch.py` | Plain `requests` session (no disk cache) with the `Token` header for `dwr.state.co.us` only; page walk; 404 = zero records; 403 = daily limit, stop; minimize each page before writing; manifest `{path: {sha256, url}}`. |
| `src/water_rights/privacy.py` | The personal-information rule over `co_pipeline_core.personal_info` (#115): `check_fields` (mixed dataset), `well_mask`, and `minimize_records` / `minimize_payload` for raw JSON pages. |
| `src/water_rights/parsers/` | `dwr_netamount`, `dwr_transaction` → fact frame + per-row structure attributes. Dates kept as `YYYY-MM-DD` strings (`0001-01-01` → null). |
| `src/water_rights/schema.py` | Column contracts, pandera schemas, `UNITS` (C → cfs, A → af), `DECREED_USES`; `validate_structures` also rejects a named or full-precision well. |
| `src/water_rights/codes.py` | DWR's adjudication-type legend (parse, load, `decode_adjudication_type`, `unknown_codes`) and the plan-type legend from HydroBase's `aug_role` tooltip (`hydrobase_aug_role_legend`, `decode_plan_type`; #143). |
| `src/water_rights/priority.py` | Admin-number arithmetic and `check()` against DWR's value. |
| `src/water_rights/clean.py` | Latest snapshot on disk → dedupe on primary keys → validate → build `structures` → write CSVs + provenance (one row per page). |
| `src/water_rights/audit.py` | `profile_raw` (core) and `audit_processed`: rows, units, admin-number match rate, net ↔ transaction join, privacy checks, single-well cells, structure types. |
| `src/water_rights/pipeline.py` | CLI: retrieve → audit-raw → clean → audit → publish. Exit codes 0 / 1 (zero rows) / 3 (no raw) / 4 (some partitions failed). |
| `data/lookups/sources.yaml` | Endpoints, page size and the `fields=` lists. The division list and the division / district names come from the shared DWR reference lookups (`co_pipeline_core.reference`, #122), not a local copy. |
| `data/lookups/adjudication-types.csv`, `plan-types.csv` | Code-legend seeds with source URL and retrieval date; regenerate only with `scripts/build_code_lookups.py` (one page from DWR's website and one pinned file of the CDSS HydroBase Java library on GitHub; no key). |
| `docs/` | Data dictionary (with the admin-number worked example), survey notes (the live contract), recipes. |
| `dataverse/` | Deposit kit (`DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`). |

## Design decisions

- **Primary keys are DWR's record ids** (`waterRightNetAmtNum`, `WaterRightNum`), unique on every row checked. The natural priority key `(wdid, admin_number, order_number)` repeats in net amounts when a right has a cfs row and an AF row; with `unit` it is unique. Transactions join net amounts on the three-column key.
- **Units are explicit.** Net amounts: one `unit` column (`cfs` | `af`) for the four amount columns. Transactions: `rate_cfs` and `volume_af` side by side, because one decree can set both.
- **Personal information (#93).** Only the `fields=` list is requested (no `comments`, PLSS, UTM, section-line footage, `moreInformation`; `permit`, the well permit number, is fetched and published because authoritative ID numbers are kept, #103). The API selects columns, not rows, so well names (`structureType` containing "well", or blank) and well coordinates (rounded to 0.01°) are removed **in `fetch` before the page is written**, and the session keeps no HTTP cache, so an unredacted well name never persists. The parsers re-apply the rule (idempotent) and `schema.validate_structures` refuses a well with a name or a finer coordinate. Definitions come from the shared `co_pipeline_core.personal_info` helper (#115): `check_fields(..., mixed=True)` on each fetch list (also called by `Source.fields()`), `is_well_type`, `generalize_coords` in `clean` (adds `coord_precision_deg`), `over_precise_rows` in the schema check and `single_well_cells` in the audit. `tests/test_personal_info.py` is GOVERNANCE rule 6, stamped from `pipelines/_core/templates/`.
- **A 403 stops the run.** It means the daily allowance is spent and won't clear until reset; retrying burns calls. Fetched pages are kept; `--no-fresh` resumes.
- **Dates as strings.** Decreed dates reach back to the 1850s and DWR uses `0001-01-01` for "none"; keeping `YYYY-MM-DD` text avoids pandas' 1677 bound and silent coercion.
- **Errors durable, not fatal** — except the daily limit. A failed partition goes to `data/audit/fetch_errors.json` and the run exits 4 after writing outputs, so the monthly refresh shows red on an incomplete snapshot.

## Test coverage

38 offline tests: parsers on trimmed real responses (`tests/fixtures/`, retrieved 2026-12-09: Anderson Ditch WDID 0600501 and the Research Park well WDID 0603342, Boulder Creek); admin-number worked examples; the personal-information rule (fetch lists, processed schemas, published well coordinates, minimization at collection, idempotence); paging, 404, 403 and the `Token` header with a fake session; URL contract; an end-to-end demo run in a temp tree; the State disclaimer (#92); the adjudication-type legend parsed from a trimmed copy of DWR's data-dictionary page, and the plan-type legend from a trimmed copy of the HydroBase library's tooltips, both checked against the committed seeds (#143).

## Known limitations

- **Anonymous limits.** One statewide pull uses most of a day's anonymous rows; set `CDSS_API_KEY` (repo secret for the monthly refresh).
- **`plan_type` partly decoded.** DWR's data dictionary defines it only as "Type of association plan". `A` (augmenting) and `R` (replacing) come from the State's CDSS HydroBase library, which labels HydroBase's `transact.aug_role` column; reading `planType` as that column is a field match DWR has not stated. `E`, `P` and `0` have no published meaning and stay undecoded (#143). `adjudication_type` is decoded from DWR's own legend.
- **CWCB instream-flow rights** (Socrata `kzsx-aqy6`) are not pulled; DWR's `Minimum Flow` structures cover the decreed instream-flow rights.
- **Residual location risk.** Some 0.01° cells hold a single well; the audit reports the count (521 in districts 2 + 6).

## Out-of-scope uses

This dataset exists for public-interest water reporting, teaching and research. Do not use it to rebuild per-household records (joining well rights back to owners or parcels); look a single right up on DWR's own site instead.

## References

- DWR REST help: https://dwr.state.co.us/rest/get/help
- `docs/reference/colorado-water/01-foundations.md` §8 (dates and the admin number), `03-administration.md` (the tabulation)
- `docs/governance/GOVERNANCE.md` → Personal information in public agency records
