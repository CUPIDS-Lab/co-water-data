# Colorado administrative calls

A tidy, documented, reproducible dataset of **Colorado's administrative water calls** — when a senior water right "placed a call" and junior rights in the reach were curtailed — liberated from the **Colorado Division of Water Resources (DWR) REST API**. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#96](https://github.com/CUPIDS-Lab/co-water-data/issues/96) (epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104)). A thin domain package over the shared [`co_pipeline_core`](../_core/README.md).

Two products:

1. **Call history** — `data/processed/admin-calls.csv`: every call DWR has recorded since 1950-04-03 (36,094 on 2026-12-08), one row per call, keyed on `call_number`. Rebuilt from the API on every run.
2. **Daily archive of active calls** — `data/processed/snapshots/active_calls_<YYYY-MM-DD>.csv`: what DWR's active-calls list showed on each day, one append-only file per day, taken by a scheduled GitHub Actions job ([`daily-active-calls-archive.yml`](../../.github/workflows/daily-active-calls-archive.yml)). DWR overwrites the active list in place and can edit a call's record later, so these snapshots are the only as-published record. **They are committed to git and are not regenerable** (the repository's snapshot convention, as for snowpack's #78). The archive starts 2026-12-08. **2026-12-09 through 2026-12-15 are missing:** the scheduled job's direct push to `main` was refused by the branch rule added on 2026-12-09, and those days cannot be rebuilt. The 2026-12-16 snapshot was taken by hand and landed through a pull request. **2026-12-20 is missing too:** another pull had spent the shared DWR key's daily call limit before the job ran; the job now retries without the key when that happens.

| call_number | call_type | division | water_source | location_wdid | location_structure_name | priority_admin_number | priority_date | set_date | released_date |
|---|---|---|---|---|---|---|---|---|---|
| 1653 | CALL | 1 | SOUTH PLATTE RIVER | 0200824 | FARMERS INDEPENDENT DITCH | 5803.00000 | 1865-11-20 | 1950-04-03 | 1950-04-04 |
| 27720 | CALL | 1 | BIG THOMPSON RIVER | 0400524 | HOME SUPPLY DITCH | 14093.00000 | 1888-08-01 | 2020-11-01 | 2021-04-15 |
| 39869 | CALL | 1 | SOUTH PLATTE RIVER | 0100687 | NORTH STERLING CANAL | 26302.23953 | 1922-01-05 | 2026-12-01 | *(still on)* |

*(real rows from the 2026-12-08 pull, abridged to ten of 30 columns; see the [data dictionary](docs/data-dictionary.md) for every column.)*

## What the columns mean, briefly

- **`priority_admin_number`** ranks the calling right's seniority: smaller is more senior. Any junior right (larger number) in the affected reach is **out of priority** while the call is on. Decode it with `admin_calls.schema.admin_number_dates`.
- **`location_wdid`** is the WDID of the calling structure (where the call is placed); **`priority_wdid`** is the structure holding the calling right; **`bounding_wdid`**, when set, is the call's upper limit (blank = to the headwaters). WDIDs are 7-digit text; the first two digits are the water district.
- **`set_at` / `released_at`** are DWR's timestamps with their local UTC offset; **`set_date` / `released_date`** are the local calendar days; **`is_active`** is true while `released_at` is blank.

Background on calls, curtailment and admin numbers: [`docs/reference/colorado-water/03-administration.md`](../../docs/reference/colorado-water/03-administration.md).

### Caveats to read first

- **The history is a current view.** A call edited after the fact shows only its latest version (`modified`). Use the archive for what DWR published on a given day (from 2026-12-08 on).
- **Reach is not in the table.** "Days out of priority" computed by stream name approximates; DWR's `analysisservices/callanalysisbywdid` is authoritative per structure. See [`docs/call-analysis-recipes.md`](docs/call-analysis-recipes.md).
- **Wells are generalized** (#93, GOVERNANCE.md rules 2–3): a structure DWR types as a well (looked up by WDID in the committed seed `data/lookups/structure_types.csv`, #157; the name test, "contains the word WELL", only for a WDID the seed lacks) has its name blanked (the WDID stays), and a calling well's coordinates are rounded to 0.01° (`coord_precision_deg` = 0.01).

## How to run

```bash
cd pipelines/admin-calls
uv sync                                                   # pinned environment
uv run pytest                                             # 52 tests, offline
uv run python -m admin_calls.pipeline --mode demo --fresh # offline smoke test (fixtures)
uv run python -m admin_calls.pipeline --mode live --fresh # live: two requests, ~10 s
uv run python -m admin_calls.archive                      # today's active-calls snapshot
```

No API key is needed: a full refresh is two requests and the daily archive is one, far inside DWR's anonymous limit (1,000 requests and 600,000 rows a day). If `CDSS_API_KEY` is set (environment or a git-ignored `dwr_api.json`), it is sent in the `Token` header, never in the URL. The CLI exits non-zero on a regression (no raw files, zero rows). The notebook `notebooks/admin-calls-pipeline.ipynb` runs the same stages with commentary.

## How to load (consumers)

```python
import pandas as pd
calls = pd.read_csv("data/processed/admin-calls.csv",
                    dtype={"location_wdid": str, "priority_wdid": str,
                           "bounding_wdid": str, "priority_number": str})
on_now = calls[calls.is_active]

from admin_calls import analysis, archive
analysis.call_days_per_year(calls, by=("division", "water_source"))   # days the call was on
snapshots = archive.load_archive()                                    # every archived day
```

## License

- **Code:** MIT.
- **Data:** DWR administrative-call records are public, "as-is" data under the State of Colorado's Terms of Service (no warranty; the disclaimer below is required). The harmonized dataset is released CC-BY-4.0. The per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## Roadmap (not in this build)

- **Per-structure call analysis** — DWR's `analysisservices/callanalysisbywdid` answers "was this structure out of priority?" with the stream network applied. It is a per-WDID request, so it belongs with the water-rights pipeline (#95) once the rights to query are chosen.
- **Join to water rights** — `priority_wdid` + `priority_admin_number` join to `waterrights/netamount` (#95).
