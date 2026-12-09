# AGENTS.md — water-supply-indices pipeline

The architecture brief. Read this before changing what is fetched, the output columns, the basin crosswalk or the snapshots.

## What this project is

Issue [#102](https://github.com/CUPIDS-Lab/co-water-data/issues/102) of the DWR data-liberation epic (#104): the Surface Water Supply Index (by basin `gs59-iraj`, by HUC `m9cg-gqek`, by component `xbs6-xrne`) and the active Substitute Water Supply Plans (`izbn-diak`). All four exist **only** on data.colorado.gov; DWR REST has no copy.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                                    # offline
uv run python -m water_supply_indices.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m water_supply_indices.pipeline --mode live --fresh  # four datasets; writes today's plan snapshot
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | Dataset ids and the exact `$select` lists |
| `data/lookups/swsi_basins.csv` | Hand-curated crosswalk: SWSI basin → DWR division → snowpack basins |
| `src/water_supply_indices/sources.py` | `Artifact` + `discover()`; URLs from `co_pipeline_core.socrata.resource_url` (person-checked `$select`) |
| `src/water_supply_indices/fetch.py` | Paged download via `co_pipeline_core.socrata`; manifest with sha256 and `rowsUpdatedAt` |
| `src/water_supply_indices/parsers.py` | Socrata rows → frame (rejects unselected columns) |
| `src/water_supply_indices/schema.py` | Columns, keys, types, the `-99.99` no-index sentinel, `validate()` |
| `src/water_supply_indices/clean.py` | Four CSVs + `provenance.csv`; division from the crosswalk; plan names from `co_pipeline_core.reference` |
| `src/water_supply_indices/snapshots.py` | `swsp_plans_<date>.csv`, exclusive-create, `history()` |
| `src/water_supply_indices/audit.py` | Currency (months behind), missing months, ranges, crosswalk, plan counts; informational |
| `src/water_supply_indices/pipeline.py` | CLI: retrieve → audit-raw → clean (+ snapshot) → audit → publish; exit 0/1/3 |
| `data/processed/snapshots/` | **Committed**, append-only. Never edit or delete one |

## Design decisions

- **Socrata is the only source.** Read through the shared `co_pipeline_core.socrata` (#101): `$select`, `$order=:id`, 50,000-row pages, no app token. From dataset metadata only name, `rowsUpdatedAt` and license are kept, never the attribution link (GOVERNANCE.md rule 5: one State dataset's attribution links a staff member's personal profile).
- **SWSI is history, plans are state.** The SWSI tables carry their own history back to 2010-10 and are rebuilt each month. The plan list holds only active plans, so only it is snapshotted and committed (`.github/scripts/persist-snapshots.sh` picks up any `data/processed/snapshots/*.csv`).
- **Sentinel, not value.** `-99.99` / `-99` in SWSI and NEP columns means "no index this month"; `schema.coerce` blanks them. `component_volume` is not an index and is kept as sent.
- **Keys from the data.** Component key includes `component_name` (one id reused in 2016-07); plan key includes `plan_type` (one plan listed under two statutes).
- **Personal information (#93).** `plan_name` (sometimes a person's name) is never requested; it was added to the GOVERNANCE.md rule-2 table and `personal_info.ALWAYS_DROP`. Plans' `section`, `q160`, `q40` are not requested either.
- **Crosswalk to snowpack is tested.** `tests/test_basins.py` fails if the snowpack seed gains a basin the crosswalk doesn't place.

## Survey notes (2026-12-09)

- Rows: `gs59-iraj` 1,239 (7 basins × 177 months), `m9cg-gqek` 7,257 (41 HUCs), `xbs6-xrne` 22,659, `izbn-diak` 308. All Public Domain; attribution "DNR - Division of Water Resources".
- The three SWSI datasets end at 2025-06 although `rowsUpdatedAt` is 2026-12 (#151).
- Socrata omits null cells; `more_information` is `{"url": ...}`; numbers arrive as strings.

## Test coverage

Offline, from trimmed real responses (2026-12-09): `test_sources` (URL contract, no token), `test_parsers` (select lists, unselected columns, the sentinel), `test_pipeline_integration` (demo end to end, division and HUC harmonization, the reused component id, plan keys and reference names, snapshot kept across `--fresh`), `test_snapshots` (append-only), `test_audit` (currency, gaps, ranges, plan counts), `test_basins` (crosswalk vs DWR divisions and the snowpack seed), `test_personal_info` (GOVERNANCE.md rule 6), `test_disclaimer` (#92).

## Known limitations

- Whether DWR still publishes SWSI is open (#151).
- A plan that is submitted and gone within one month is missed by monthly snapshots.
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step.
