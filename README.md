# Colorado Environmental Data Hub

A documented, reproducible catalog of Colorado environmental data sources — and the foundation for a research corpus linking Colorado environmental journalists to the public data they cite.

**What we found:** 54 of the 56 Colorado environmental data sources we cataloged are at some risk of disappearing, 3 are already gone or slated to go (EPA's EJScreen, EPA greenhouse-gas reporting, USGS's old water-data service), and 21 sit partly or fully behind logins, paywalls or records requests.

New to the acronyms? Every one used here (DWR, CDSS, SWE, …) is spelled out in the [glossary](docs/reference/GLOSSARY.md).

A CUPIDS Lab (CU Public Interest Data Science Lab) data project. Maturity level: **L4** (collaborative, responsible & accessible). Toolchain: **Python (Datasette · Cloudflare R2 object storage · Quarto · Prefect)**. Sensitivity: **Public today (open government/agency metadata); conditionally sensitive-human once the news corpus ingests article text + journalist records**. Openness: **Open (MIT-licensed; open data)**.

## What & why

Colorado's environmental data lives in dozens of federal, state, and local systems — and in 2025–2026 a meaningful slice of it is **eroding** (datasets removed or decommissioned) or **enclosing** (paywalled, login-gated, vendor-mediated). This project does two things:

1. **Now (this repo):** maintains a curated **catalog of ~56 authoritative Colorado environmental data sources** across six themes (water, fire, wind, minerals, pollution, land use) and three provenance tiers (federal, state, local/regional), each flagged for *enclosure* and *erosion* risk. The catalog is the real, documented dataset this repository ships today.
2. **Next (tracked in [issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and on the [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1)):** uses that catalog as the backbone of a **journalist → article → data-citation corpus** — measuring which Colorado environmental journalists cite which public datasets, 2014–present. The full methodology and technical architecture for that build are in `context/`.

- **Design partners (who builds it):** the CUPIDS Lab undergraduate research team and Center for Environmental Journalism (CEJ) collaborators.
- **Beneficiaries (who it serves):** environmental journalists, researchers studying data-driven reporting, and the Colorado public — plus future maintainers who can re-verify every source.
- **Success looks like:** a catalog whose every source is independently verifiable, and a corpus whose every citation is archived and defensible.

## Status and what's next

The Hub has climbed from **L1** to **L4** (collaboration + responsible-data & accessibility). In place: the 56-source catalog; six built data-liberation pipelines (`reservoir-storage`, `streamflow`, `snowpack`, `climate-stations`, `dwr-reference`, `water-rights`), each with a monthly CI refresh and a Harvard Dataverse deposit kit, all on the shared `co_pipeline_core` library; the journalism-corpus scaffold in `corpus/` (stubs, gated); and the collaboration and responsible-data layer under `docs/governance/` and `docs/responsible-data/`.

**Plans and next steps live in [issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and on the [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1), not in Markdown** ([`PROJECT-MANAGEMENT.md`](docs/planning/PROJECT-MANAGEMENT.md)). Issues labeled [`blocking`](https://github.com/CUPIDS-Lab/co-water-data/issues?q=is%3Aissue+is%3Aopen+label%3Ablocking) gate a real action (onboarding into unowned roles, coding citations, promoting LLM labels, ingesting article text, or publishing): resolve them, or accept the risk in writing, before doing the thing they guard. Publishing has the same discipline: a Dataverse deposit stops at a draft until a person reviews and publishes it, because a DOI is permanent. Start with the course-readiness epic [#77](https://github.com/CUPIDS-Lab/co-water-data/issues/77), the publish gates [#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36) and [#79](https://github.com/CUPIDS-Lab/co-water-data/issues/79), and the L5 epic [#89](https://github.com/CUPIDS-Lab/co-water-data/issues/89).

## Repository layout

This repo follows the CUPIDS Lab data-project conventions. **Code & data:** each **`pipelines/<name>/`** is a self-contained data-liberation pipeline (one per liberated dataset) that owns its **own** `data/` tree — `data/original` (immutable raw cache, never edited in place), `data/processed` (derived output, always regenerable from the source APIs), `data/lookups` (committed station seeds), and `data/audit` (profiles); **`pipelines/_core/`** is the shared [`co_pipeline_core`](pipelines/_core/README.md) library they all build on (provenance · fetch · clean · schema · audit, extracted in #54). There is **no top-level `data/` tree** — the repo's other shipped dataset, the curated **source catalog**, lives with the planning docs as dated vintages (current: [`docs/planning/colorado_environmental_data_sources.2026-12-09.json`](docs/planning/colorado_environmental_data_sources.2026-12-09.json)); `context/` holds the project's design memos (methodology, architecture, source-inventory audit, proposals). **Documentation & governance:** the catalog schema is [`docs/reference/DATA-DICTIONARY.md`](docs/reference/DATA-DICTIONARY.md), and the planning, reference, governance, and responsible-data docs are organized under **[`docs/`](docs/)** — indexed in [Documentation](#documentation) below; the nested `.skills/` give downstream agents task-specific guidance (data intake, documentation, release). What is planned but not yet built (the corpus pipeline and the L5 open-knowledge publication layer) is tracked in [issues](https://github.com/CUPIDS-Lab/co-water-data/issues), e.g. [#82](https://github.com/CUPIDS-Lab/co-water-data/issues/82) and [#89](https://github.com/CUPIDS-Lab/co-water-data/issues/89).

## Pipelines

The Hub hosts self-contained **data-liberation pipelines** under `pipelines/<name>/` — each liberates one dataset into a tidy, documented CSV, ships a Harvard **Dataverse deposit kit** (`dataverse/`), and is wired into the repo's **monthly CI refresh** (`.github/workflows/`). Each is tracked by an issue. All seven are thin domain packages over the shared [`co_pipeline_core`](pipelines/_core/README.md) library (`pipelines/_core/`): provenance, the fetch engine, clean orchestration, schema normalization, and audit profiling live there once (#54), so a fix lands for every pipeline at once.

- **`pipelines/reservoir-storage/`** ([#9](https://github.com/CUPIDS-Lab/co-water-data/issues/9)) — **built.** Liberates Colorado **reservoir storage** (volume, elevation, release) from **CO DWR/CDSS** (the Colorado Division of Water Resources and its data platform, Colorado's Decision Support Systems) and **USBR Reclamation RISE** (the U.S. Bureau of Reclamation's Reclamation Information Sharing Environment) into a tidy, day-resolution CSV with full per-site history (118 major reservoirs + 20 RISE), per-extract provenance, a concept catalog (vertical-datum / capacity caveats), and a reconciliation spot-check. Notebook-driven (`reservoir-pipeline.ipynb`) over a tested `reservoir` package. *Northern Water's hub publishes only boundaries, so its C-BT (Colorado–Big Thompson project) reservoirs are sourced from RISE.* See its [README](pipelines/reservoir-storage/README.md) and [AGENTS.md](pipelines/reservoir-storage/AGENTS.md).
- **`pipelines/streamflow/`** ([#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10)) — **built.** Liberates Colorado **stream/river flow** (daily mean discharge, cfs) from **USGS NWIS** (the U.S. Geological Survey's National Water Information System) and **CO DWR/CDSS surface water** into a tidy, day-resolution CSV with full per-gage history (33 curated major-river gages across all 9 basins, each with its DWR mirror), per-extract provenance, a concept catalog, and an automatic **cross-source reconciliation**. Notebook-driven (`streamflow-pipeline.ipynb`) over a tested `streamflow` package. *DWR re-serves many USGS gages (joined via `usgs_site_no`) and often extends them past USGS discontinuation — de-duplicate to one series per gage; the overlap doubles as a built-in accuracy check.* See its [README](pipelines/streamflow/README.md) and [AGENTS.md](pipelines/streamflow/AGENTS.md).
- **`pipelines/snowpack/`** ([#11](https://github.com/CUPIDS-Lab/co-water-data/issues/11)) — **built.** Liberates Colorado **snowpack** (snow water equivalent, snow depth, water-year precip accumulation — inches) from the **NRCS AWDB REST API** (the USDA Natural Resources Conservation Service's Air and Water Database) across two networks — **SNOTEL** (snow telemetry: automated daily, record since ~1980) and **snow courses** (manual semimonthly, many back to the 1930s–40s) — into a tidy, day-resolution CSV with full per-station history (199 stations across every CO basin), per-extract provenance, a concept catalog, the headline **basin percent-of-normal** product, and a SNOTEL↔snow-course **co-location reconciliation**. Notebook-driven (`snowpack-pipeline.ipynb`) over a tested `snowpack` package. *SNOTEL and snow courses are nearby-not-identical sites — complementary (snow courses extend the record before SNOTEL), not duplicate; AWDB needs no API key.* See its [README](pipelines/snowpack/README.md) and [AGENTS.md](pipelines/snowpack/AGENTS.md).
- **`pipelines/climate-stations/`** ([#44](https://github.com/CUPIDS-Lab/co-water-data/issues/44)) — **built.** Liberates Colorado **daily climate-station** observations — temperature (max/mean/min), precipitation, snowfall / snow depth / snow water equivalent (SWE), pan evaporation, solar radiation, vapor pressure, wind run (**twelve** measurement types) — from the **CO DWR/CDSS** Climate Station Time Series API into a tidy, day-resolution CSV with full per-station history, per-extract provenance, and a concept catalog (units harmonized **per measType**). Notebook-driven (`climate-stations-pipeline.ipynb`) over a tested `climate_stations` package. *One API federates five networks (NOAA COOP/GHCN, CoCoRaHS, NRCS/SNOTEL, CoAgMet, NCWCD); the committed 40-station seed is expandable to the full ~4,962-station catalog; an apiKey is effectively required (anonymous pulls hit a daily-data limit).* See its [README](pipelines/climate-stations/README.md) and [AGENTS.md](pipelines/climate-stations/AGENTS.md).
- **`pipelines/dwr-reference/`** ([#94](https://github.com/CUPIDS-Lab/co-water-data/issues/94)) — **built.** Liberates the Colorado **DWR reference tables and boundaries** every other DWR dataset joins through — the 15 DWR REST `referencetables/*` (7 water divisions, 78 water districts, counties, designated basins, groundwater management districts, station flags, telemetry parameters, diversion-record codes …), the statewide **stream network** (6,923 stream-by-district rows: which stream joins which, at what stream mile), and the attribute tables of the four CDSS **boundary shapefiles** — as **committed, versioned lookups** in `data/lookups/` with a sha256 manifest, read by every pipeline through `co_pipeline_core.reference`. *The boundary zips (~4.6 MB) are archived byte-for-byte in the Dataverse deposit, not in git; a live run's **version check** exits non-zero when DWR changes a code list. No API key.* See its [README](pipelines/dwr-reference/README.md) and [AGENTS.md](pipelines/dwr-reference/AGENTS.md).
- **`pipelines/water-rights/`** ([#95](https://github.com/CUPIDS-Lab/co-water-data/issues/95)) — **built.** Liberates the **Colorado DWR water-rights tabulation** — net amounts (~173,000 rights) and decree transactions (~311,000 water-court actions, back to the 1850s) — from the **CO DWR/CDSS** REST API, statewide by water division, into three tidy tables (net amounts, transactions, a structure dimension keyed by WDID) with per-page provenance and a dated snapshot per refresh. Units are explicit (cfs vs. acre-feet), and the admin-number arithmetic is documented and checked against DWR's value. Notebook-driven (`water-rights-pipeline.ipynb`) over a tested `water_rights` package. *Not a time series, so it keeps its own schema and cleanup over `_core`; well names are dropped and well coordinates generalized to 0.01° at collection with `co_pipeline_core.personal_info` (GOVERNANCE.md, #93); the API key is optional.* See its [README](pipelines/water-rights/README.md) and [AGENTS.md](pipelines/water-rights/AGENTS.md).
- **`pipelines/admin-calls/`** ([#96](https://github.com/CUPIDS-Lab/co-water-data/issues/96)) — **built.** Liberates Colorado's **administrative water calls** — when a senior right placed a call and juniors in the reach were curtailed — from the **CO DWR REST API**: the full **call history** (every call since 1950, one row per call, with the calling structure's WDID, the calling right's priority admin number and date, the bounding structure, and set/release times) plus a **daily, append-only archive of the active-calls list**, which DWR overwrites in place. A scheduled workflow ([`daily-active-calls-archive.yml`](.github/workflows/daily-active-calls-archive.yml)) commits one snapshot a day; no API key is needed. Ships call-analysis recipes ("how many days was the call on?"). *The history shows each call's latest edit only, and the table does not model a call's reach; DWR's per-structure call analysis is authoritative for one structure.* See its [README](pipelines/admin-calls/README.md) and [AGENTS.md](pipelines/admin-calls/AGENTS.md).

> **Publication is gated by QA.** Before any pipeline's data is deposited, its output must clear the bulletproofing + responsible-data checklists. The 2026-06-22 audit ([`audits/qa/2026-06-22-qa-audit.md`](audits/qa/2026-06-22-qa-audit.md)) found the reservoir output **not yet publish-ready** — the reconciliation is stubbed and the output carries impossible values — so the first Dataverse deposit (#36) is **blocked** on #38–#40.

## Getting started

```bash
git clone https://github.com/CUPIDS-Lab/co-water-data.git
cd co-water-data
```

Two kinds of deliverable ship today: the **source catalog** and seven **liberated datasets** (the pipelines above). To explore the catalog:

```bash
# 56 sources, 6 themes, 3 provenance tiers — see DATA-DICTIONARY.md for the schema
python3 -m json.tool docs/planning/colorado_environmental_data_sources.2026-12-09.json | less
python3 tools/catalog/validate_catalog.py   # schema check of the newest vintage
```

To run a built pipeline (each is self-contained under `pipelines/<name>/`):

```bash
cd pipelines/snowpack          # or reservoir-storage | streamflow | climate-stations | dwr-reference | water-rights | admin-calls
uv sync && uv run pytest       # pinned env + offline tests
uv run python -m snowpack.pipeline --mode demo --fresh   # offline end-to-end; --mode live for the real pull
```

The journalist→citation **corpus** pipeline (the `cejcorpus` package, notebooks `nb-00`…`nb-09`) is a separate L2 effort specified in `context/architecture.md`. It is **scaffolded as stubs** in [`corpus/`](corpus/README.md) (#5): package, schema, notebooks, config templates, offline tests, and a CI dry-run. It retrieves nothing; ingest stays blocked until the [**blocking** governance issues](https://github.com/CUPIDS-Lab/co-water-data/issues?q=is%3Aissue+is%3Aopen+label%3Ablocking) close; the pilot is [#82](https://github.com/CUPIDS-Lab/co-water-data/issues/82).

## Data access

Processed, non-sensitive data is shared in open formats under the access tiers in [`GOVERNANCE.md`](docs/governance/GOVERNANCE.md). See [`DATA-DICTIONARY.md`](docs/reference/DATA-DICTIONARY.md) for the schema; a published open-knowledge catalog (Datasette + Quarto site, Open Knowledge Format (OKF) bundle) is planned — see the L5 epic [#89](https://github.com/CUPIDS-Lab/co-water-data/issues/89). Note: the planned news corpus will introduce copyright (fair-use text and data mining, TDM) and journalist-privacy considerations; those duties are now encoded in [`GOVERNANCE.md`](docs/governance/GOVERNANCE.md), [`responsible-data-checklist.md`](docs/responsible-data/responsible-data-checklist.md), and [`contributed-data-intake.md`](docs/governance/contributed-data-intake.md), and the [**blocking** issues](https://github.com/CUPIDS-Lab/co-water-data/issues?q=is%3Aissue+is%3Aopen+label%3Ablocking) (#32–#36, #83) must be closed before any article text or journalist records are ingested.

## Documentation

Repository documentation lives in a **[`docs/`](docs/) tree** — the root keeps only `README`, `AGENTS`, `CHANGELOG`, `CONTRIBUTING`, and `CODE_OF_CONDUCT`:

| Folder | What's inside |
| --- | --- |
| **[`docs/planning/`](docs/planning/)** | [PROJECT-MANAGEMENT](docs/planning/PROJECT-MANAGEMENT.md) — how we track work: plans, roadmaps and next steps live in [GitHub issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and on the [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1), not in Markdown · the source catalog JSON |
| **[`docs/reference/`](docs/reference/)** | [DATA-DICTIONARY](docs/reference/DATA-DICTIONARY.md) — catalog schema, grain, provenance, known issues · [GLOSSARY](docs/reference/GLOSSARY.md) — acronyms & terms · [decision-log](docs/reference/decision-log.md) — why key choices were made |
| **[`docs/governance/`](docs/governance/)** — L3 | [GOVERNANCE](docs/governance/GOVERNANCE.md) — access tiers, retention, remedy · [CHARTER](docs/governance/CHARTER.md) — partners, shared definitions, what survives the pilot · [ROLES](docs/governance/ROLES.md) + [`.github/CODEOWNERS`](.github/CODEOWNERS) — who owns what · [collaboration-protocol](docs/governance/collaboration-protocol.md) · [contributed-data-intake](docs/governance/contributed-data-intake.md) — licensed-database manual-export workflow · [disposal-and-breach-response](docs/governance/disposal-and-breach-response.md) — draft, pending PI sign-off |
| **[`docs/responsible-data/`](docs/responsible-data/)** — L4 | [INSTALLED-BASE](docs/responsible-data/INSTALLED-BASE.md) — values spine as repo requirements · [data-management-plan](docs/responsible-data/data-management-plan.md) · [data-card](docs/responsible-data/data-card.md) — dataset transparency summary · checklists: [responsible-data](docs/responsible-data/responsible-data-checklist.md) · [data-bulletproofing](docs/responsible-data/data-bulletproofing-checklist.md) · [data-quality](docs/responsible-data/data-quality-checklist.md) · [accessibility](docs/responsible-data/accessibility-checklist.md) |

Also: `CONTRIBUTING.md` (how to work here) · `CODE_OF_CONDUCT.md` · `CHANGELOG.md` (what changed and when) · [`context/`](context/) (methodology memo, technical architecture, source-inventory audit) · `.skills/` (nested agent guidance) · [`audits/`](audits/) — point-in-time QA audits; see [`audits/qa/2026-06-22-qa-audit.md`](audits/qa/2026-06-22-qa-audit.md) (reservoir — what blocks the first publish) and [`audits/qa/2026-06-23-pipelines-qa.md`](audits/qa/2026-06-23-pipelines-qa.md) (streamflow / snowpack / climate-stations on the shared core).

## Citation

If you use this project, please cite it. Brian Keegan et al., *Colorado Environmental Data Hub*, CUPIDS Lab, 2026.

## License

Released under the MIT License. See `LICENSE`.

## Contact

Brian Keegan · accounts@brianckeegan.com · CUPIDS Lab.

**Tell us what you need.** If anything here is hard for you to use or take part in — a document your screen reader can't parse, a term that isn't explained, a table or file you can't open, a meeting time or format that doesn't work — [open an issue](https://github.com/CUPIDS-Lab/co-water-data/issues/new/choose) or email the address above if you'd rather not raise it publicly. We'll acknowledge it within five business days and follow the remedy path in [`GOVERNANCE.md`](docs/governance/GOVERNANCE.md#remedy-and-escalation).
