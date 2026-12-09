# co-pipeline-core

Shared, domain-agnostic core for the Colorado Environmental Data Hub liberation
pipelines. The per-pipeline packages (`reservoir`, `streamflow`, `snowpack`,
`climate_stations`) were stamped from each other and had ~49% copy-paste
duplication (see `audits/after-action/2026-06-23-pipeline-deployments-aar.md` §4.1); this package
holds the plumbing once.

Each pipeline depends on it via a uv path dependency:

```toml
[project]
dependencies = ["co-pipeline-core", ...]

[tool.uv.sources]
co-pipeline-core = { path = "../_core", editable = true }
```

and re-exports / subclasses the shared modules, keeping only its domain logic
(`sources`, `parsers/`, `stations`, the `schema` vocabulary, `audit` extensions).

## Status

Extracted incrementally (issue [#54](https://github.com/CUPIDS-Lab/co-water-data/issues/54), **landed**), one
module per PR, proving each on one pipeline before rolling it to the rest:

- [x] `provenance` — per-extract sidecar dataclass + `sha256_file` + `write` (config-free)
- [x] `config` — shared config helpers: the User-Agent (`co-water-data/<pipeline> (CUPIDS Lab; <repo URL>)`, plus a contact only if `CO_WATER_CONTACT` is set), the `sources.yaml` reader, and the CDSS API-key loader
- [x] `schema` — `normalize_long` (day-floor timestamps, collapse duplicate keys to latest, long-form contract)
- [x] `fetch` — session + retry/backoff + throttled progress + per-artifact manifest; `make_session(..., cdss_api_key=)` sends the CDSS key in the `Token` header (CDSS host only) and keeps credentials out of the request cache
- [x] `clean` — cleanup orchestration
- [x] `audit` — shared profiling (base + per-pipeline hooks)
- [x] `reference` — the one shared copy of the DWR reference lookups (water divisions and districts, counties, basins, flags, the stream network …) that `pipelines/dwr-reference/` commits; `reference.load(name)` reads them with stable types for any pipeline's joins, and `water_district_of_wdid` maps a WDID to its district (#94)
- [x] `disclaimer` — the State of Colorado's verbatim redistribution disclaimer + a checker each DWR pipeline's tests call on its README, data dictionary and Dataverse `dataset.json` (#92)
- [x] `personal_info` — the DWR personal-information rule (#93, helper #115): `check_fields` (raises if a `fields=` / `$select=` list or a processed schema names a column `GOVERNANCE.md` §Personal information in public agency records drops, in any spelling; `socrata=True` adds the `SOCRATA_ALIASES` of data.colorado.gov mirrors), `drop_personal` / `blank_well_rows` (sources that can't select columns; mixed structure datasets), `generalize_coords` (0.01° + `coord_precision_deg`, with an `exempt=` mask for public monitoring-network wells), `over_precise_rows` and `single_well_cells` (the audit count). `AUTHORITATIVE_IDS` lists example agency ID numbers (WDID, permit, receipt, `wellId`, `parcelId`, `PARCEL_ID`, `MASTER_ID` ...) that the rule never drops (maintainer decision 2026-12-09, #103). Its test parses the GOVERNANCE.md table, so the code and the policy can't drift; [`templates/test_personal_info.py`](templates/test_personal_info.py) is the rule-6 test each DWR pipeline copies
- [x] `socrata` — data.colorado.gov SODA reads (#101): `resource_url` (explicit `$select` checked by `personal_info.check_fields(socrata=True)`, stable `$order`, `$limit`/`$offset`), `fetch_rows` (pages to a short page; rejects unselected columns), `dataset_metadata` (name, `rowsUpdatedAt`, license only, never the attribution link: GOVERNANCE.md rule 5). No app token
- [ ] `pipeline` CLI skeleton — **intentionally kept per-pipeline** (retrieve→publish orchestration is domain-specific)

All fourteen pipelines (`reservoir`, `streamflow`, `snowpack`, `climate_stations`, `dwr_reference`,
`water_rights`, `well_permits`, `dwr_structures`, `dam_safety`, `dwr_telemetry`, `admin_calls`,
`water_supply_indices`, `irrigated_lands`, `groundwater`) depend on it via the uv path dependency above and run green against it; a
change here is exercised against every pipeline by the CI matrix. (`water_rights` is not a
time series, so it uses config, provenance, retries, progress, `profile_raw`,
`personal_info` and `disclaimer` but keeps its own schema, clean and processed audit.)

It is **not** in the pipeline CI matrix (it is a library, excluded by
`.github/scripts/discover-pipelines.sh`); it has its own test job.

```bash
cd pipelines/_core && uv sync --extra dev && uv run pytest
```
