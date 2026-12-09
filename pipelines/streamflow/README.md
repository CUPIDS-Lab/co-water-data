# Colorado stream/river flow

A tidy, documented, reproducible dataset of **Colorado streamflow** — daily mean discharge (cubic feet per second) at every Colorado river gage — liberated from two public sources (**USGS NWIS** — the U.S. Geological Survey's National Water Information System, retrieved through the USGS Water Data OGC API, and **CO DWR/CDSS surface water**) into a single long-format CSV. Part of the [Colorado Environmental Data Hub](../../README.md); implements issue [#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10). Stamped out from the sibling [`reservoir-storage`](../reservoir-storage/) pipeline (#9): same architecture, different domain.

Acronyms and specialist terms (USGS, NWIS, DWR, CDSS, OGC, …) are spelled out in the repo [glossary](../../docs/reference/GLOSSARY.md).

| source | site_id | site_name | datetime | variable | value | unit | qa_flag |
|---|---|---|---|---|---|---|---|
| usgs_nwis | 09095500 | COLORADO RIVER NEAR CAMEO, CO. | 2024-06-03 | discharge_cfs | 12400 | cfs | A |
| usgs_nwis | 09152500 | GUNNISON RIVER NEAR GRAND JUNCTION | 2024-06-03 | discharge_cfs | 6230 | cfs | A |
| dwr_cdss | COLCAMCO | COLORADO RIVER NEAR CAMEO, CO. | 2024-06-03 | discharge_cfs | 12400 | cfs | A |
| usgs_nwis | 08220000 | RIO GRANDE NEAR DEL NORTE, CO | 2024-06-03 | discharge_cfs | 1840 | cfs | A |

*(illustrative rows; run the pipeline for live values. Note rows 1 and 3: the **same gage**, same value, two sources — DWR re-serves USGS. See the overlap caveat below.)*

## What's in it

Daily **mean** discharge for **every Colorado river gage with a daily-discharge record**, active or discontinued, from USGS and from every operator the CDSS surface-water catalog serves (DWR, USGS, Northern Water, Reclamation, Aurora, Colorado Springs, the conservancy districts, …), each pulled for its **full period of record** (some back to the 1890s). The scope rule is issue [#76](https://github.com/CUPIDS-Lab/co-water-data/issues/76); it replaced a hand-picked list of 33 gages that had missed, among others, the Colorado River below the Grand Valley diversions near Palisade (USGS 09106150 / DWR `COLPALCO`).

The committed seed (`data/lookups/sites.csv`, built 2026-12-09) lists **3,696 stations** and gives each a `scope` and a `status`:

| | active | discontinued |
|---|--:|--:|
| **In scope**, USGS (`usgs_nwis`) | 336 | 891 |
| **In scope**, CDSS (`dwr_cdss`; 894 re-serve a USGS gage) | 786 | 836 |
| Deferred: ditches, canals, feeders, pipelines, tunnels (#97) | 698 | 76 |
| Deferred: DWR storage structures (#97) | 0 | 6 |
| Out: springs, lakes, storm sewers, mine tunnels, wells, groundwater | 13 | 12 |
| Out: CDSS stations outside Colorado | 40 | 2 |

In-scope gages cover eleven basins (Arkansas, Colorado, Dolores-San Miguel, Gunnison, North Platte, Republican, Rio Grande, San Juan, South Platte, White, Yampa-Green), labeled from each gage's hydrologic unit code. A station's class comes from structured fields (the USGS site type, DWR's telemetry station type, or a reviewed entry in `data/lookups/station_class_review.csv`), **never from its name**: Palisade's "...GRAND VALLEY **DIV**..." is a river gage. Stations nothing classifies stay in scope as `unclassified` until reviewed. Regenerate the seed with [`scripts/build_sites_seed.py`](scripts/build_sites_seed.py); the rule is in [`src/streamflow/scope.py`](src/streamflow/scope.py) and the columns are in [`docs/data-dictionary.md`](docs/data-dictionary.md).

**Two refresh tiers.** The monthly refresh pulls the **active** in-scope gages (about 1,120 series, up to about 18 million rows) into `data/processed/streamflow.csv`. Discontinued gages no longer change, so they are pulled once, on demand, into a frozen extract (`--tier discontinued` → `streamflow-discontinued.csv`). The USGS↔DWR pair of one physical gage can sit in different tiers: USGS daily values end in 2007 for 06714000 (South Platte at Denver) and at the end of 2024 for every Colorado Rio Grande-basin gage, while the DWR copies are current.

### ⚠️ The one caveat to read first: the two sources overlap

Unlike the reservoir pipeline's disjoint sources, **DWR surface water frequently re-serves the USGS gage** — its `dataSource` is literally `USGS`. The same physical gage therefore appears once under `usgs_nwis` (keyed by site number) and once under `dwr_cdss` (keyed by abbrev), joined by `usgs_site_no` in `sites.csv`. They are **not independent measurements** — do not average or sum them; de-duplicate to one series per gage for analysis. This is also a feature: `audit.reconcile_cross_source` uses the overlap as an automatic accuracy check (the two should agree on shared dates). Full caveats in `data/lookups/concepts.yaml`.

## Movement context

This follows the civic data-liberation tradition (Sunlight → PDF Liberation → PUDL → BoulderPublicData): immutable originals, per-source parsers, a harmonized canonical schema with documented caveats, and reconciliation against independent truth. Open data ≠ information justice — see the *out-of-scope uses* note in `AGENTS.md`.

## How to run

```bash
cd pipelines/streamflow
uv sync                      # create the pinned environment
uv run pytest                # verify the scaffold (53 tests, offline)
uv run jupyter lab           # then run notebooks/streamflow-pipeline.ipynb top to bottom
```

The pipeline runs four stages (retrieve → audit → cleanup → publish). The headless twin:

```bash
# Sample: a handful of gages, both sources, full history each (fast)
uv run python -m streamflow.pipeline --mode live --fresh \
    --sites 09095500,09106150,08220000,06714000,07091200

# The monthly refresh: every active in-scope gage × both sources, full POR
# (~1,120 series, ~16M rows, ~2 GB CSV, about an hour; set CDSS_API_KEY, see below)
uv run python -m streamflow.pipeline --mode live --fresh            # --tier active

# The one-off historical extract of discontinued gages -> streamflow-discontinued.csv
uv run python -m streamflow.pipeline --mode live --fresh --tier discontinued

# Offline smoke test (no network; seeds one gage from a fixture)
uv run python -m streamflow.pipeline --mode demo --fresh
```

`--sites` is the sampling hook (comma-separated `site_id`s or USGS site numbers; a USGS number also selects its DWR mirror). It names gages explicitly, so it overrides `--tier` and also reaches deferred or discontinued stations. `--sources` restricts to `usgs_nwis` or `dwr_cdss`.

**Rate limits.** CDSS limits calls and rows per day (anonymous: 1,000 calls and 600,000 rows; a 403 "Exceeded Daily Data Limit" when spent), so set `CDSS_API_KEY` (the `CDSS_API_KEY` repository secret in CI). A key raises the limit but does not lift it: on 2026-12-09 the keyed pull of the active tier stopped after 207 of 786 DWR series, about 2.45 million rows of the roughly 10.7 million the DWR half needs ([#128](https://github.com/CUPIDS-Lab/co-water-data/issues/128), [audit](../../audits/qa/2026-12-09-streamflow-keyed-refresh.md)). When the limit is hit, the fetch stops asking that source after three throttled requests in a row (`STREAMFLOW_MAX_THROTTLED`), records the skipped gages in `data/audit/fetch_errors.json`, finishes with what it has, reports the gap in `summary-latest.md` and **exits 4**; `--no-fresh` resumes later on the same machine without re-downloading saved files. USGS needs no key; an optional `USGS_API_KEY` raises its rate limit. The CLI exits non-zero on a regression (1 zero rows · 2 reconcile mismatch · 3 empty retrieval · 4 partial retrieval), which is what the scheduled monthly refresh keys off — see [`.github/workflows`](../../.github/workflows/README.md).

## How to load (consumers)

```python
import pandas as pd
df = pd.read_csv("data/processed/streamflow.csv", parse_dates=["datetime"])
# one series per gage (drop the DWR re-serve of USGS):
usgs = df[df.source == "usgs_nwis"]
# station table: basin, coordinates, status; DWR division / district names on DWR rows
sites = pd.read_csv("data/processed/sites.csv", dtype={"site_id": str})
dwr = df[df.source == "dwr_cdss"].merge(
    sites[["source", "site_id", "division_name", "water_district_name"]], on=["source", "site_id"])
```
```r
df <- readr::read_csv("data/processed/streamflow.csv")
```
Wide views: `docs/filter-pivot-recipes.md`. Full schema: `docs/data-dictionary.md`.

## Schema overview

Tidy long, one row per `(source, site_id, datetime, variable)`. Columns: `source, vintage, site_id, site_name, datetime, variable, value, unit, qa_flag, concept`. The only `variable` populated in this build is `discharge_cfs` (cfs); `gage_height_ft` is declared for extensibility. See `docs/data-dictionary.md`.

## Provenance & refresh

Per-extract sidecar at `data/processed/provenance.csv` (`source_url`, `retrieved_at`, `sha256`, license, parser). USGS approves values on a lag (recent data is provisional); the pipeline is re-runnable and idempotent. Originals in `data/original/` are immutable (sha256 manifest). The dataset is **rebuilt and re-audited monthly** by [`.github/workflows/monthly-data-refresh.yml`](../../.github/workflows/README.md).

## Archive & DOI (Dataverse)

The processed dataset, the pipeline code, and the docs can be deposited to **Harvard Dataverse** for a citable DOI. The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md) (`dataset.json` + `deposit-dataverse.sh` / `deposit_dataverse.py`); it creates a **draft** and only publishes on explicit confirmation. Validate it offline with `DRY_RUN=1 python dataverse/deposit_dataverse.py --no-publish`.

## License

- **Code:** MIT.
- **Data:** USGS NWIS is public domain (U.S. federal); Colorado DWR is public "as-is"; the harmonized dataset is released CC-BY-4.0. Per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## Citation

> Keegan, B. et al. *Colorado Stream/River Flow* (Colorado Environmental Data Hub), CUPIDS Lab, 2026. https://github.com/CUPIDS-Lab/co-water-data
