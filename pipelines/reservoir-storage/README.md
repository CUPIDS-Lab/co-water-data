# Colorado reservoir storage

A tidy, documented, reproducible dataset of **Colorado reservoir storage** —
volume, pool elevation, and releases — liberated from three public APIs
(CO DWR/CDSS — the Colorado Division of Water Resources' data platform; USBR Reclamation RISE — the U.S. Bureau of Reclamation's Reclamation Information Sharing Environment; Northern Water) into a single long-format
CSV. Part of the [Colorado Water Data Hub](../../README.md); implements
issue [#9](https://github.com/CUPIDS-Lab/co-water-data/issues/9).

Acronyms and specialist terms (DWR, CDSS, RISE, C-BT, USBR, …) are spelled out in the repo [glossary](../../docs/reference/GLOSSARY.md).

| source | reservoir_name | datetime | variable | value | unit | qa_flag |
|---|---|---|---|---|---|---|
| dwr_cdss | Green Mountain Reservoir | 2026-12-06 | storage_af | 19688.9375 | acre-ft | A:O |
| dwr_cdss | Green Mountain Reservoir | 2026-12-06 | elevation_ft | 7836.594583 | ft | A:O |
| reclamation_rise | Blue Mesa Reservoir | 2026-12-07 | storage_af | 203273.0 | acre-ft | |
| reclamation_rise | Blue Mesa Reservoir | 2026-12-07 | elevation_ft | 7428.23 | ft | |
| reclamation_rise | Blue Mesa Reservoir | 2026-12-07 | release_cfs | 130.232 | cfs | |

*(rows from the 2026-12-09 pull; run the pipeline for current values.)*

## Movement context

This follows the civic data-liberation tradition (Sunlight → PDF Liberation →
PUDL → BoulderPublicData): immutable originals, per-vintage parsers, a harmonized
canonical schema with documented caveats, and reconciliation against the source's
own published totals. Open data ≠ information justice — see the *out-of-scope
uses* note in `AGENTS.md`.

## How to run

```bash
cd pipelines/reservoir-storage
uv sync                      # create the pinned environment
uv run pytest                # verify the scaffold (68 tests, offline)
uv run jupyter lab           # then run notebooks/reservoir-pipeline.ipynb top to bottom
```

`notebooks/reservoir-pipeline.ipynb` runs the four stages in one notebook:

1. **Retrieve** — fetch raw responses → immutable `data/original/` + manifest.
2. **Audit** — profile the retrieval (did we get data? shapes? counts?).
3. **Cleanup** — parse → tidy long → screen out impossible values (including
   storage above the reservoir's capacity, from `data/lookups/reservoir_capacities.csv`;
   CDSS stage reported under `ELEV` is published as `gage_height_ft`, not removed)
   → validate → `data/processed/*.csv` (removed rows: `data/audit/screened_out.csv`;
   flat-lined storage kept but listed in `data/audit/flat_storage_runs.csv`).
4. **Publish** — finalize the CSV deliverable + audit summary + reconcile (our
   storage on dated anchor days vs. Reclamation's published values; must pass).

The retrieve cell has a small config block: **`MODE`** (`"live"` = fetch from the
APIs / `"demo"` = offline 1-reservoir sample), **`FRESH`** (`True` clears the
`data/original/` cache first so the CSV reflects exactly that run), and **`SOURCES`**
(split the fast DWR pull from the large RISE one). For the **full dataset**, run with
`MODE="live"`, `FRESH=True` — it pulls full history for all 118 DWR + RISE reservoirs
(large/slow; progress streams). DWR/CDSS and RISE return data; Northern Water is
boundaries-only (its C-BT reservoirs come from RISE).

### Headless / CI

The notebook's automatable twin runs the same four stages without Jupyter:

```bash
uv run python -m reservoir.pipeline --mode live --fresh   # full rebuild
uv run python -m reservoir.pipeline --mode demo --fresh   # offline smoke test
```

It exits non-zero on a regression (zero rows / empty retrieval / reconcile
mismatch / an expected reservoir missing from the CSV, e.g. dropped by a CDSS 403
throttle — see `data/audit/coverage_gaps.json`; the known-empty stations in
`audit.KNOWN_EMPTY`, currently Garnet Mesa, are listed there but do not fail the run), which is what the scheduled monthly refresh keys off — see
[`.github/workflows`](../../.github/workflows/README.md).

## How to load (consumers)

```python
import pandas as pd
df = pd.read_csv("data/processed/reservoir-storage.csv", parse_dates=["datetime"])
```
```r
df <- readr::read_csv("data/processed/reservoir-storage.csv")
```
Wide views: `docs/filter-pivot-recipes.md`. Full schema: `docs/data-dictionary.md`.

## Schema overview

Tidy long, one row per `(source, reservoir_id, datetime, variable)`. Columns:
`source, vintage, reservoir_id, reservoir_name, datetime, variable, value, unit,
qa_flag, concept`. See `docs/data-dictionary.md`.

## Provenance & refresh

Per-extract sidecar at `data/processed/provenance.csv` (`source_url`,
`retrieved_at`, `sha256`, license, parser). Sources update daily (telemetry); the
pipeline is re-runnable and idempotent. Originals in `data/original/` are
immutable (sha256 manifest). The dataset is **rebuilt and re-audited monthly** by
[`.github/workflows/monthly-data-refresh.yml`](../../.github/workflows/README.md).

## Archive & DOI (Dataverse)

The processed dataset, the pipeline code, and the docs can be deposited to
**Harvard Dataverse** for a citable DOI. The deposit kit is in
[`dataverse/`](dataverse/DEPOSIT.md) (`dataset.json` + `deposit-dataverse.sh` /
`deposit_dataverse.py`); it keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`. Validate it offline with
`DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`. The monthly
workflow validates the kit every run and can deposit a draft version when opted in — see
`dataverse/DEPOSIT.md`.

## License

- **Code:** MIT.
- **Data:** the upstream sources are public domain (USGS/Reclamation) or public
  "as-is" (Colorado DWR) / public-verify (Northern Water); the harmonized dataset
  is released CC-BY-4.0. Per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## Citation

> Keegan, B. et al. *Colorado Reservoir Storage* (Colorado Water Data Hub),
> CUPIDS Lab, 2026. https://github.com/CUPIDS-Lab/co-water-data
