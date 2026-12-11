# Colorado Water Data Hub

Colorado's water data is scattered across state and federal websites, and some of it is disappearing. This project collects it into clean, documented tables and keeps them up to date every month. Every number keeps a record of exactly where it came from, so anyone can check it against the original.

It also keeps a **catalog of 16 Colorado environmental data sources**, each rated for how likely it is to disappear or end up behind a login or paywall. So far, 14 of the 16 are at some risk, 1 is slated to go (USGS's old water-data service), and 6 are partly or fully behind logins, paywalls or records requests.

A CUPIDS Lab (CU Public Interest Data Science Lab) project. New to the acronyms? Every one used here (DWR, CDSS, SWE, …) is spelled out in the [glossary](docs/reference/GLOSSARY.md).

## What's here

- **Fourteen data pipelines** ([`pipelines/`](pipelines/README.md)). Each one downloads one kind of Colorado water data, such as river flow, snowpack, reservoir levels or water rights, and turns it into a tidy table.
- **The source catalog** ([`catalog/`](catalog/README.md)). A hand-checked list of where Colorado's environmental data lives and how at-risk it is. Each dated version is one JSON file in `catalog/vintages/`.
- **The rules we work by** ([`docs/`](docs/)). Who can see what, how personal information in agency records is handled, and how data is checked before it is published.

## How it works

![Diagram: public agencies (Colorado Division of Water Resources, USGS, NRCS, Reclamation, data.colorado.gov) feed three groups of pipelines: water supply (river flow, snowpack, reservoirs, groundwater, gage readings, drought index), weather (temperature, precipitation, snowfall, evaporation, wind) and water governance (rights, calls, diversions, wells, dams, irrigated land). Shared reference tables translate DWR codes for all three. All three produce tidy tables with provenance and quality checks, which go to Harvard Dataverse (planned, with DOIs).](docs/diagrams/overview.svg)

<sub>Diagram source: [`overview.mmd`](docs/diagrams/overview.mmd); see [`docs/diagrams/`](docs/diagrams/README.md) to edit and re-render.</sub>

Each pipeline does the same four things:

1. **Download** the data from the agency's public website or web service, politely and with a cache.
2. **Keep the raw copy** exactly as it arrived (`data/original/`), so nothing is lost or silently changed.
3. **Clean it** into one tidy table: one row per site, date and measurement, with explicit units. Every row is stamped with where it came from and which run made it.
4. **Check it** (`data/audit/`): profiles, impossible-value screens, and cross-checks between agencies that measure the same thing.

A scheduled job reruns the pipelines every month. Code that every pipeline needs lives once in a shared library ([`pipelines/_core/`](pipelines/_core/README.md)). [`pipelines/README.md`](pipelines/README.md) has a full diagram of every pipeline and its sources.

## Pick your path

### I want the data

- **Find a dataset** in the table below, then open its README for what each column means and its caveats.
- **Make the tables yourself** (a few minutes; most pipelines need no account). Install [uv](https://docs.astral.sh/uv/), then:

  ```bash
  git clone https://github.com/CUPIDS-Lab/co-water-data.git
  cd co-water-data/pipelines/snowpack
  uv sync
  uv run python -m snowpack.pipeline --mode live
  ```

  The tables land in `data/processed/`. Some Division of Water Resources pipelines need a free [CDSS API key](https://dwr.state.co.us/Rest/GET/Help) for full history; each pipeline's README says so.
- **Download with a DOI.** Versioned, citable deposits on Harvard Dataverse are being prepared. The first is targeted for January 2027 ([#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36), [#79](https://github.com/CUPIDS-Lab/co-water-data/issues/79)). Each pipeline will have one dataset with one DOI. Each monthly refresh adds a new draft version, and a person reviews it before it is published.
- **The source catalog** is one JSON file: [`catalog/vintages/colorado_environmental_data_sources.2026-12-09.4.json`](catalog/vintages/colorado_environmental_data_sources.2026-12-09.4.json). Its fields are explained in the [data dictionary](docs/reference/DATA-DICTIONARY.md).

Data from the State of Colorado comes with the State's terms of use; each pipeline's README repeats the State's disclaimer.

### I want to contribute

1. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) (setup, branches, reviews) and [`AGENTS.md`](AGENTS.md) (the rules that never bend, such as never editing raw data).
2. Pick a pipeline, then run its tests and an offline demo. Neither needs a network connection. A GitHub Codespace or the repository's Dev Container comes with Python and uv ready ([`CONTRIBUTING.md`](CONTRIBUTING.md#one-command-environment-codespace-or-dev-container)):

   ```bash
   cd pipelines/streamflow
   uv sync && uv run pytest
   uv run python -m streamflow.pipeline --mode demo --fresh
   ```

3. Find work in the [issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and on the [project board](https://github.com/orgs/CUPIDS-Lab/projects/1). Plans live there, not in Markdown files. Issues labeled [`blocking`](https://github.com/CUPIDS-Lab/co-water-data/issues?q=is%3Aissue+is%3Aopen+label%3Ablocking) guard a real action, such as publishing a dataset. Don't do that action until the issue is closed.
4. Before collecting, publishing or sharing data, read the matching checklist in [`docs/responsible-data/`](docs/responsible-data/).

### I want to cite it

Cite the project, and the agency each dataset comes from. Each pipeline's README names its sources, and every row records the exact web address it came from. Once the Dataverse deposits are published, cite each dataset by its DOI. See [Citation](#citation) below.

## The pipelines

| Pipeline | What it measures | Source | Issue |
| --- | --- | --- | --- |
| [streamflow](pipelines/streamflow/README.md) | Daily river flow at about 2,850 gages | USGS, DWR | [#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10) |
| [snowpack](pipelines/snowpack/README.md) | Snow water equivalent and snow depth at 199 SNOTEL and snow-course sites | NRCS | [#11](https://github.com/CUPIDS-Lab/co-water-data/issues/11) |
| [reservoir-storage](pipelines/reservoir-storage/README.md) | Daily storage, elevation and release at 138 reservoirs | DWR, Reclamation | [#9](https://github.com/CUPIDS-Lab/co-water-data/issues/9) |
| [climate-stations](pipelines/climate-stations/README.md) | Daily temperature, precipitation, snow and other weather measures (twelve in all) | DWR | [#44](https://github.com/CUPIDS-Lab/co-water-data/issues/44) |
| [telemetry](pipelines/telemetry/README.md) | Other real-time gage readings: gage height, water temperature, water quality and more. Daily values now; hourly values are a long backfill | DWR | [#100](https://github.com/CUPIDS-Lab/co-water-data/issues/100) |
| [groundwater](pipelines/groundwater/README.md) | Groundwater levels and geophysical well logs | DWR | [#98](https://github.com/CUPIDS-Lab/co-water-data/issues/98) |
| [water-supply-indices](pipelines/water-supply-indices/README.md) | Monthly drought index (SWSI) by basin, and substitute water supply plans | data.colorado.gov | [#102](https://github.com/CUPIDS-Lab/co-water-data/issues/102) |
| [water-rights](pipelines/water-rights/README.md) | Every decreed water right and water-court decision | DWR | [#95](https://github.com/CUPIDS-Lab/co-water-data/issues/95) |
| [admin-calls](pipelines/admin-calls/README.md) | Water calls since 1950 (when senior rights curtailed junior ones), plus a daily archive | DWR | [#96](https://github.com/CUPIDS-Lab/co-water-data/issues/96) |
| [structures](pipelines/structures/README.md) | Ditches, canals and tunnels, and how much water each diverted | DWR | [#97](https://github.com/CUPIDS-Lab/co-water-data/issues/97) |
| [well-permits](pipelines/well-permits/README.md) | Snapshot of every well permit, with personal details removed | DWR, data.colorado.gov | [#99](https://github.com/CUPIDS-Lab/co-water-data/issues/99) |
| [dam-safety](pipelines/dam-safety/README.md) | Dam inventory: hazard class, inspections, storage restrictions | DWR, data.colorado.gov | [#101](https://github.com/CUPIDS-Lab/co-water-data/issues/101) |
| [irrigated-lands](pipelines/irrigated-lands/README.md) | Irrigated parcels by crop and irrigation method, 1936–2025, all seven water divisions | CDSS GIS, DWR | [#103](https://github.com/CUPIDS-Lab/co-water-data/issues/103), [#161](https://github.com/CUPIDS-Lab/co-water-data/issues/161) |
| [dwr-reference](pipelines/dwr-reference/README.md) | Code tables the other DWR datasets join through (divisions, districts, flags) | DWR | [#94](https://github.com/CUPIDS-Lab/co-water-data/issues/94) |

DWR is the Colorado Division of Water Resources; CDSS is its data system. Longer descriptions, caveats and the full source diagram are in [`pipelines/README.md`](pipelines/README.md).

> **Publication waits on quality checks.** No pipeline's data is deposited until it passes the bulletproofing and responsible-data checklists. The reservoir data has passed its first complete keyed build, its reconciliation against Reclamation's figures and a Dataverse dry run. The first deposit ([#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36)) still waits on a second person repeating the build, a review against the data-quality checklist, and a person publishing it.

## Repository map

| Folder | What's inside |
| --- | --- |
| [`pipelines/`](pipelines/README.md) | The fourteen data pipelines and their shared library (`_core/`) |
| [`catalog/`](catalog/README.md) | The source catalog: dated vintages in `vintages/`, plus the code that checks it and matches cited web addresses to it |
| [`docs/`](docs/) | Planning, reference, governance and responsible-data documents, the source-inventory audit behind the catalog, and dated QA records (table below) |
| `.github/` | Automated checks, the monthly refresh, the daily calls archive, the board sync and the wiki mirror ([guide](.github/workflows/README.md)) |
| `.skills/` | Task guidance for agents: data intake, documentation, release |

## Where things stand (December 2026)

- **Built:** all fourteen pipelines run live and are tested offline in CI. A scheduled job refreshes them every month.
- **Next to publish:** reservoir storage, then streamflow, snowpack and climate stations ([#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36), [#79](https://github.com/CUPIDS-Lab/co-water-data/issues/79)).
- **Waiting on the State's daily download limit:** long backfills, such as hourly telemetry ([#153](https://github.com/CUPIDS-Lab/co-water-data/issues/153)) and full groundwater history ([#155](https://github.com/CUPIDS-Lab/co-water-data/issues/155)), run in batches over many days.
- **Waiting on the agencies:** questions to the Division of Water Resources, such as whether the drought index continues past June 2025 ([#151](https://github.com/CUPIDS-Lab/co-water-data/issues/151)).

The [issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and the [project board](https://github.com/orgs/CUPIDS-Lab/projects/1) are always current; this list is a summary. The project is at maturity level **L4** (collaborative, responsible and accessible), with MIT-licensed open code and open data, from public agency data only.

## Documentation

Repository documentation lives in a **[`docs/`](docs/) tree** — the root keeps only `README`, `AGENTS`, `CHANGELOG`, `CONTRIBUTING`, and `CODE_OF_CONDUCT`:

| Folder | What's inside |
| --- | --- |
| **[`docs/planning/`](docs/planning/)** | [PROJECT-MANAGEMENT](docs/planning/PROJECT-MANAGEMENT.md) — how we track work: plans, roadmaps and next steps live in [GitHub issues](https://github.com/CUPIDS-Lab/co-water-data/issues) and on the [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1), not in Markdown |
| **[`docs/context/`](docs/context/source-inventory.md)** | [source-inventory](docs/context/source-inventory.md) — the source-inventory audit behind the catalog: where each Colorado data source lives, with citations and risk analysis |
| **[`docs/reference/`](docs/reference/)** | [DATA-DICTIONARY](docs/reference/DATA-DICTIONARY.md) — catalog schema, grain, provenance, known issues · [GLOSSARY](docs/reference/GLOSSARY.md) — acronyms & terms · [decision-log](docs/reference/decision-log.md) — why key choices were made |
| **[`docs/governance/`](docs/governance/)** — L3 | [GOVERNANCE](docs/governance/GOVERNANCE.md) — access tiers, retention, remedy · [CHARTER](docs/governance/CHARTER.md) — partners, shared definitions, what survives the pilot · [ROLES](docs/governance/ROLES.md) + [`.github/CODEOWNERS`](.github/CODEOWNERS) — who owns what |
| **[`docs/responsible-data/`](docs/responsible-data/)** — L4 | [INSTALLED-BASE](docs/responsible-data/INSTALLED-BASE.md) — values spine as repo requirements · [data-management-plan](docs/responsible-data/data-management-plan.md) · [data-card](docs/responsible-data/data-card.md) — dataset transparency summary · checklists: [responsible-data](docs/responsible-data/responsible-data-checklist.md) · [data-bulletproofing](docs/responsible-data/data-bulletproofing-checklist.md) · [data-quality](docs/responsible-data/data-quality-checklist.md) · [accessibility](docs/responsible-data/accessibility-checklist.md) |
| **[`docs/audits/`](docs/audits/README.md)** | Dated records: QA audits (`qa/`, for example the [reservoir reconciliation](docs/audits/qa/2026-12-09-reservoir-reconciliation.md)), after-action reviews (`after-action/`) and revision plans (`revision-plans/`) |

Also: `CONTRIBUTING.md` (how to work here) · `CODE_OF_CONDUCT.md` · `CHANGELOG.md` (what changed and when).

## Citation

If you use this project, please cite it. Brian Keegan et al., *Colorado Water Data Hub*, CUPIDS Lab, 2026.

## License

Released under the MIT License. See `LICENSE`.

## Contact

Brian Keegan · brian.keegan@colorado.edu · CUPIDS Lab.

**Tell us what you need.** If anything here is hard for you to use or take part in — a document your screen reader can't parse, a term that isn't explained, a table or file you can't open, a meeting time or format that doesn't work — [open an issue](https://github.com/CUPIDS-Lab/co-water-data/issues/new/choose) or email the address above if you'd rather not raise it publicly. We'll acknowledge it within five business days and follow the remedy path in [`GOVERNANCE.md`](docs/governance/GOVERNANCE.md#remedy-and-escalation).
