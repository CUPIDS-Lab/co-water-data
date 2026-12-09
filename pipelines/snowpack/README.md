# Colorado snowpack (SWE)

A tidy, documented, reproducible dataset of **Colorado snowpack** — snow water
equivalent (SWE), snow depth, and water-year precipitation accumulation at NRCS (USDA Natural Resources Conservation Service)
**SNOTEL** (snow telemetry) and **snow-course** sites — liberated from the **NRCS AWDB REST API** (Air and Water Database)
into a single long-format CSV. Part of the [Colorado Water Data Hub](../../README.md);
implements issue [#11](https://github.com/CUPIDS-Lab/co-water-data/issues/11).
Stamped out from the sibling [`streamflow`](../streamflow/) pipeline (#10): same
architecture, different domain.

Acronyms and specialist terms (SWE, NRCS, SNOTEL, AWDB, …) are spelled out in the repo [glossary](../../docs/reference/GLOSSARY.md).

| source | site_id | site_name | datetime | variable | value | unit | qa_flag |
|---|---|---|---|---|---|---|---|
| nrcs_snotel | 680:CO:SNTL | Park Cone | 2020-02-03 | swe_in | 6.9 | in | V |
| nrcs_snotel | 680:CO:SNTL | Park Cone | 2020-02-03 | snow_depth_in | 30 | in | V |
| nrcs_snotel | 680:CO:SNTL | Park Cone | 2020-02-03 | precip_accum_in | 6.7 | in | E |
| nrcs_snowcourse | 06L02:CO:SNOW | Park Cone | 2020-02-27 | swe_in | 7.4 | in | P |

*(illustrative rows; run the pipeline for live values. Note the last two: the
**same place**, Park Cone, measured two ways — an automated SNOTEL sensor and a
manual snow course nearby. See the co-location caveat below.)*

## What's in it

Daily **SWE / snow depth / water-year precipitation accumulation** for **all
active Colorado SNOTEL stations** (automated telemetry, record since ~1980), plus
semimonthly **SWE / snow depth** for **all active Colorado snow courses** (manual
surveys, many back to the 1930s–40s), each pulled for its **full period of
record**. The committed seed (`data/lookups/sites.csv`) is **199 stations** (118
SNOTEL + 81 snow courses) across every Colorado river basin — full-state coverage,
not a sample. Regenerate or expand it (to discontinued stations, for even deeper
history) with [`scripts/build_sites_seed.py`](scripts/build_sites_seed.py).

The headline product is **basin SWE as a percent of normal** — the number every
Colorado runoff and drought story leads with — computed in
[`audit.basin_percent_normal`](src/snowpack/audit.py) from the liberated SNOTEL
record and **NRCS's own published 1991–2020 medians**, which
[`medians.py`](src/snowpack/medians.py) fetches from AWDB in one request per refresh
(issue [#223](https://github.com/CUPIDS-Lab/co-water-data/issues/223)). Stations
NRCS publishes no median for are left out of the basin sums and listed in the run
summary.

### ⚠️ The caveats to read first

- **Two networks, NEARBY not identical.** A SNOTEL and a snow course with the same
  name (e.g. Park Cone) sit at roughly the same place but are **distinct sites**
  (different aspect/elevation/exposure) measured on different cadences. They are
  **complementary** — snow courses extend the record decades before SNOTEL — **not
  duplicate**. `audit.reconcile_cross_source` treats their agreement as a *looser*
  sanity check, never an identity (contrast streamflow's USGS↔DWR re-serve).
- **Missing ≠ zero.** Absence of a value means the site wasn't reporting, not "no
  snow." Off-season SWE is a real 0; a gap is NA. Impossible negatives (AWDB
  missing sentinels) are mapped to NA, never zero-filled.
- **`precip_accum_in` is water-year cumulative** (resets to 0 each Oct 1) — it is a
  running total, not a daily increment.
- **Temperature is out of scope here** and SNOTEL has a *documented extended-range
  temperature-sensor bias*; if you add the declared `air_temp_obs_f`, read the
  caveat in `data/lookups/concepts.yaml` first.

Full caveats in [`data/lookups/concepts.yaml`](data/lookups/concepts.yaml).

## Movement context

This follows the civic data-liberation tradition (Sunlight → PDF Liberation →
PUDL → BoulderPublicData): immutable originals, per-source parsers, a harmonized
canonical schema with documented caveats, and reconciliation against independent
truth. Open data ≠ information justice — see the *out-of-scope uses* note in
[`AGENTS.md`](AGENTS.md).

## How to run

```bash
cd pipelines/snowpack
uv sync                      # create the pinned environment
uv run pytest                # verify the scaffold (offline)
uv run jupyter lab           # then run notebooks/snowpack-pipeline.ipynb top to bottom
```

The pipeline runs four stages (retrieve → audit → cleanup → publish). The headless
twin:

```bash
# Sample: a handful of stations, both networks, full history each (fast)
uv run python -m snowpack.pipeline --mode live --fresh \
    --sites 680:CO:SNTL,06L02:CO:SNOW,713:CO:SNTL

# Full dataset: all 199 stations × full POR (larger/slower)
uv run python -m snowpack.pipeline --mode live --fresh

# Offline smoke test (no network; seeds one SNOTEL station from a fixture)
uv run python -m snowpack.pipeline --mode demo --fresh
```

`--sites` is the sampling hook (comma-separated station triplets **or** bare ids);
`--sources` restricts to `nrcs_snotel` or `nrcs_snowcourse`. The CLI exits
non-zero on a regression (zero rows / empty retrieval / reconcile mismatch) and
exits 4 when stations still fail to fetch after retries (#232; they are listed in
`summary-latest.md`, and `--no-fresh` fetches only them), which
is what the scheduled monthly refresh keys off — see [`.github/workflows`](../../.github/workflows/README.md).

## How to load (consumers)

```python
import pandas as pd
df = pd.read_csv("data/processed/snowpack.csv", parse_dates=["datetime"])
# SNOTEL SWE only (the daily automated series):
swe = df[(df.source == "nrcs_snotel") & (df.variable == "swe_in")]
```
```r
df <- readr::read_csv("data/processed/snowpack.csv")
```
Wide views & a basin-% -of-normal recipe: `docs/filter-pivot-recipes.md`. Full
schema: `docs/data-dictionary.md`.

## Schema overview

Tidy long, one row per `(source, site_id, datetime, variable)`. Columns:
`source, vintage, site_id, site_name, datetime, variable, value, unit, qa_flag,
concept, collection_date_reported`. A snow-course value whose NRCS `collectionDate`
is missing, more than 45 days from its survey period, or shared with another survey
is dated from its period, flagged in `qa_flag` (`dated_by_period:<reason>`), and
listed in `data/audit/survey_date_repairs.csv`; NRCS's date is kept in
`collection_date_reported` (#222). Populated `variable`s: `swe_in`, `snow_depth_in`, `precip_accum_in` (all
inches). `snow_density_pct` and `air_temp_obs_f` are declared for extensibility.
See `docs/data-dictionary.md`.

## Provenance & refresh

Per-extract sidecar at `data/processed/provenance.csv` (`source_url`,
`retrieved_at`, `sha256`, license, parser). Recent SNOTEL values are provisional
(`qaFlag=P`) and may be revised; the pipeline is re-runnable and idempotent.
Originals in `data/original/` are immutable (sha256 manifest). The dataset is
**rebuilt and re-audited monthly** by [`.github/workflows/monthly-data-refresh.yml`](../../.github/workflows/README.md).

## Dated snapshots of basin % of normal (as published vs. as revised)

A rebuild recomputes every figure from the current API, and NRCS revises
provisional SNOTEL values. So a later run cannot tell you what basin % of normal
was on the day a story ran. Each full live refresh therefore also writes a dated,
**append-only** snapshot pair to `data/processed/snapshots/`:

- `basin_pct_normal_<YYYY-MM-DD>.csv`: one row per basin plus `STATEWIDE`;
- `station_swe_<YYYY-MM-DD>.csv`: one row per SNOTEL station (current SWE, NRCS's
  median for that date, the percent; the median is empty for a station NRCS gives
  no median for).

Every row carries `snapshot_date`, `as_of_date`, `normals_period` (`1991-2020`),
`normal_basis` and `run_id`. **The median changed method (#223):** snapshots up to
and including 2026-12-09 used a median recomputed from the pipeline's own record
(`normal_basis` = `baseline` or `full_record`); later ones use NRCS's published
median (`normal_basis` = `nrcs_median`). Committed snapshots are never rewritten,
so check `normal_basis` before comparing two of them. A snapshot is never overwritten: the first full run of
a day is the record for that day. Unlike the rest of `data/processed/`, these files
are **committed to git**; the monthly workflow commits each new pair. Partial runs
(`--sites`, `--sources`) and demo runs take no snapshot unless you pass `--snapshot`.

```python
from snowpack import snapshots
snapshots.list_snapshots()                    # dates on disk
snapshots.read_snapshot("2027-02-01")         # basin table as it was published
snapshots.read_snapshot("2027-02-01", level="station")
```

## Archive & DOI (Dataverse)

The processed dataset (including the dated snapshots), the pipeline code, and the docs can be deposited to
**Harvard Dataverse** for a citable DOI. The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md)
(`dataset.json` + `deposit-dataverse.sh` / `deposit_dataverse.py`); it keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`. Validate it offline with
`DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`.

## License

- **Code:** MIT.
- **Data:** NRCS AWDB (SNOTEL + snow courses) is public domain (U.S. federal); the
  harmonized dataset is released CC-BY-4.0. Per-source license is recorded in
  `provenance.csv`.

## Citation

> Keegan, B. et al. *Colorado Snowpack (SWE)* (Colorado Water Data Hub),
> CUPIDS Lab, 2026. https://github.com/CUPIDS-Lab/co-water-data
