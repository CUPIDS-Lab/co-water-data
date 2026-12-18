# Colorado stream/river flow

A tidy, documented, reproducible dataset of **Colorado streamflow** — daily mean discharge (cubic feet per second) at every Colorado river gage — liberated from two public sources (**USGS NWIS** — the U.S. Geological Survey's National Water Information System, retrieved through the USGS Water Data OGC API, and **CO DWR/CDSS surface water**) into a single long-format CSV. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#10](https://github.com/CUPIDS-Lab/co-water-data/issues/10). Stamped out from the sibling [`reservoir-storage`](../reservoir-storage/) pipeline (#9): same architecture, different domain.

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

**Two refresh tiers.** The **active** in-scope gages (about 1,120 series, about 16 million rows) make up `data/processed/streamflow.csv`. Their full history is pulled once, and the monthly refresh pulls a recent window and merges it onto that history (see [the monthly refresh](#the-monthly-refresh-a-recent-window-merged-onto-the-history-128)). Discontinued gages no longer change, so they are pulled once, on demand, into a frozen extract (`--tier discontinued` → `streamflow-discontinued.csv`). The USGS↔DWR pair of one physical gage can sit in different tiers: USGS daily values end in 2007 for 06714000 (South Platte at Denver) and at the end of 2024 for every Colorado Rio Grande-basin gage, while the DWR copies are current.

### ⚠️ The one caveat to read first: the two sources overlap

Unlike the reservoir pipeline's disjoint sources, **DWR surface water frequently re-serves the USGS gage** — its `dataSource` is literally `USGS`. The same physical gage therefore appears once under `usgs_nwis` (keyed by site number) and once under `dwr_cdss` (keyed by abbrev), joined by `usgs_site_no` in `sites.csv`. They are **not independent measurements** — do not average or sum them; de-duplicate to one series per gage for analysis. This is also a feature: `audit.reconcile_cross_source` uses the overlap as an automatic accuracy check (the two should agree on shared dates). Full caveats in `data/lookups/concepts.yaml`.

## Movement context

This follows the civic data-liberation tradition (Sunlight → PDF Liberation → PUDL → BoulderPublicData): immutable originals, per-source parsers, a harmonized canonical schema with documented caveats, and reconciliation against independent truth. Open data ≠ information justice — see the *out-of-scope uses* note in `AGENTS.md`.

## How to run

```bash
cd pipelines/streamflow
uv sync                      # create the pinned environment
uv run pytest                # verify the scaffold (61 tests, offline)
uv run jupyter lab           # then run notebooks/streamflow-pipeline.ipynb top to bottom
```

The pipeline runs four stages (retrieve → audit → cleanup → publish). The headless twin:

```bash
# Sample: a handful of gages, both sources, full history each (fast)
uv run python -m streamflow.pipeline --mode live --fresh \
    --sites 09095500,09106150,08220000,06714000,07091200

# The monthly refresh: every active gage × both sources, from the start of the
# previous water year, merged onto the deposited history (#128; see below)
uv run python -m streamflow.pipeline --mode live --fresh --recent \
    --base history/streamflow.csv --base-provenance history/provenance.csv

# The one-off historical extract of discontinued gages -> streamflow-discontinued.csv
uv run python -m streamflow.pipeline --mode live --fresh --tier discontinued

# Offline smoke test (no network; seeds one gage from a fixture)
uv run python -m streamflow.pipeline --mode demo --fresh
```

`--recent` pulls from October 1 of the previous water year; `--since YYYY-MM-DD` pulls from any date. `--division` keeps the DWR stations in the listed water divisions (DWR only, so pair it with `--sources dwr_cdss`). `--sites` is the sampling hook (comma-separated `site_id`s or USGS site numbers; a USGS number also selects its DWR mirror). It names gages explicitly, so it overrides `--tier` and also reaches deferred or discontinued stations. `--sources` restricts to `usgs_nwis` or `dwr_cdss`.

**Rate limits.** CDSS limits calls and rows per day (anonymous: 1,000 calls and 600,000 rows; a 403 "Exceeded Daily Data Limit" when spent), so set `CDSS_API_KEY` (the `CDSS_API_KEY` repository secret in CI). A key raises the limit but does not lift it: on 2026-12-09 the keyed full-record pull of the active tier stopped after 207 of 786 DWR series, about 2.45 million rows of the roughly 10.7 million the DWR half needs ([#128](https://github.com/CUPIDS-Lab/co-water-data/issues/128), [audit](../../docs/audits/qa/2026-12-09-streamflow-keyed-refresh.md)). That is why the full history is a one-off backfill and the monthly run is a window. When the limit is hit, the fetch stops asking that source after three throttled requests in a row (`STREAMFLOW_MAX_THROTTLED`), records the skipped gages in `data/audit/fetch_errors.json`, finishes with what it has, reports the gap in `summary-latest.md` and **exits 4**; `--no-fresh` resumes later on the same machine without re-downloading saved files. USGS needs no key; an optional `USGS_API_KEY` raises its rate limit. The CLI exits non-zero on a regression (1 zero rows · 2 reconcile mismatch · 3 empty retrieval · 4 partial retrieval · 5 the history base is missing or ends before the window), which is what the scheduled monthly refresh keys off — see [`.github/workflows`](../../.github/workflows/README.md).

### The monthly refresh: a recent window merged onto the history (#128)

Each month the workflow pulls every active gage from October 1 of the previous water year (`--recent`) and merges that window onto the deposited history (`--base`, the `STREAMFLOW_BASE_URL` repository variable). A window is about 800 DWR calls and 340,000 to 550,000 DWR rows (14 to 23 months, depending on the month), under even the anonymous daily limit, plus 336 USGS calls. Measured on 2026-12-10 with the key: all 1,122 series in 16.5 minutes, no errors, 308,766 DWR and 127,020 USGS rows (a 55 MB CSV), exit 0 ([audit](../../docs/audits/qa/2026-12-10-streamflow-keyed-window.md)). On a window, DWR's copies of USGS gages agree less than on the full record (median pair 83% of shared days, against 99.3%): DWR's approved values match USGS exactly, and the gap is in values DWR has not yet approved.

**How rows are deduplicated.** The key is `(source, site_id, datetime, variable)`. Where the window and the history both hold a key, the window's row wins: it is the most recently retrieved value, so a provisional value the agency has since revised or approved is replaced. History rows outside the window are kept as they are. A value an agency deleted upstream stays until the next full-history pull, so re-run the backfill about once a year. The window starts at least twelve months back, so a history deposit up to a year old still meets it; if the history ends before the window starts, the run exits 5 instead of publishing a gap. Without `--base` the CSV holds the window only, and `summary-latest.md` says so. The merge streams the history in chunks and adds little memory to the audits, which read the full CSV (about 11 GB at 16 million rows).

### One-time DWR history backfill (#128)

The full DWR record for the active tier is about 10.7 million rows in 786 calls. The calls fit in a day; the rows do not. Pull it in batches by DWR water division, on consecutive days, on one machine that keeps `data/original/` between days. Every command uses `--no-fresh`, so files already saved are never requested again; a batch cut off by the limit exits 4 and the same command finishes it the next day.

| order | batch | DWR series (calls) | rows, estimated | rows, seed period of record |
|--:|---|--:|--:|--:|
| 1 | `--division 1` (South Platte) | 252 | 2.56 M | 2.90 M |
| 2 | `--division 2` (Arkansas) | 186 | 2.14 M | 2.42 M |
| 3 | `--division 3,4` (Rio Grande; Gunnison) | 141 | 2.41 M | 2.73 M |
| 4 | `--division 5` (Colorado) | 107 | 1.93 M | 2.18 M |
| 5 | `--division 6,7` (Yampa/White; San Juan/Dolores) | 100 | 1.67 M | 1.89 M |
| | total | 786 | 10.7 M | 12.1 M |

The estimate scales each division's seed period of record by the 88% the first 207 series actually returned. DWR does not publish the keyed limit. **Measured 2026-12-16 to 2026-12-18: about 5.0 million rows a day** (the key stopped at that total on two days running), so run the batches in order and repeat a batch that exits 4 the next day. The first backfill took **three keyed days** (divisions 1, 2 and part of 3,4; then the rest of 3,4, 5 and most of 6,7; then the last 14 series). The final command took 14 minutes, peaked at 10.1 GB of memory and wrote 15,405,829 rows (DWR 10,224,961; USGS 5,180,868) to a 1.95 GB `streamflow.csv`, under Dataverse's 2.5 GiB per-file limit. Raw JSON came to 4.7 GB (#128). Run on a day when no other DWR pipeline is pulling with the same key.

```bash
# Days 1-5: one batch a day (repeat a day's command until it exits 0)
uv run python -m streamflow.pipeline --mode live --no-fresh --sources dwr_cdss --division 1 --no-publish
uv run python -m streamflow.pipeline --mode live --no-fresh --sources dwr_cdss --division 2 --no-publish
uv run python -m streamflow.pipeline --mode live --no-fresh --sources dwr_cdss --division 3,4 --no-publish
uv run python -m streamflow.pipeline --mode live --no-fresh --sources dwr_cdss --division 5 --no-publish
uv run python -m streamflow.pipeline --mode live --no-fresh --sources dwr_cdss --division 6,7 --no-publish

# Last day: the USGS history (336 calls, about 18 minutes, no daily limit) and the
# full active tier from the saved files; DWR files already on disk are not requested
uv run python -m streamflow.pipeline --mode live --no-fresh
```

The last command must exit 0: then `data/processed/streamflow.csv` (about 2 GB, under Dataverse's 2.5 GiB per-file limit) and `provenance.csv` are the history vintage. Deposit them, publish the version, and set `STREAMFLOW_BASE_URL` (and `STREAMFLOW_BASE_PROVENANCE_URL`) to their download URLs. Each batch run also rewrites `data/processed/streamflow.csv` with that batch alone, so only the last command's output is the history.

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

Per-extract sidecar at `data/processed/provenance.csv` (`source_url`, `retrieved_at`, `sha256`, license, parser). USGS approves values on a lag (recent data is provisional); the pipeline is re-runnable and idempotent. Originals in `data/original/` are immutable (sha256 manifest). Each month a recent window is merged onto the deposited history and re-audited (#128) by [`.github/workflows/monthly-data-refresh.yml`](../../.github/workflows/README.md).

## Archive & DOI (Dataverse)

The processed dataset, the pipeline code, and the docs can be deposited to **Harvard Dataverse** for a citable DOI. The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md) (`dataset.json` + `deposit-dataverse.sh` / `deposit_dataverse.py`); it keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`. Validate it offline with `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`.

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

> Keegan, B. et al. *Colorado Stream/River Flow* (Colorado Water Data Hub), CUPIDS Lab, 2026. https://github.com/CUPIDS-Lab/co-water-data
