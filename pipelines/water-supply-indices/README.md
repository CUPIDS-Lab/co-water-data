# Colorado water supply indices (issue #102)

Drought framing and temporary augmentation plans, from four datasets that exist **only** on data.colorado.gov (the Colorado Information Marketplace): the Colorado Division of Water Resources' **Surface Water Supply Index (SWSI)** by major basin, by 8-digit HUC sub-basin and by component, and the **active Substitute Water Supply Plans (SWSPs)**, with dated snapshots of the plans because plans expire and drop off the list.

Part of the DWR data-liberation epic (#104). A thin domain package (`src/water_supply_indices/`) on the shared `co_pipeline_core` (`pipelines/_core/`), reading Socrata through `co_pipeline_core.socrata` (explicit `$select`, `$order=:id`, `$limit`/`$offset` paging). **No API key or app token.**

## What's in it

| File (`data/processed/`) | Rows (2026-12-09) | One row per | Source |
| --- | --: | --- | --- |
| `swsi_basin.csv` | 1,239 | basin × month (7 basins, 2010-10 to 2025-06) | [`gs59-iraj`](https://data.colorado.gov/d/gs59-iraj) |
| `swsi_huc.csv` | 7,257 | HUC8 sub-basin × month (41 sub-basins) | [`m9cg-gqek`](https://data.colorado.gov/d/m9cg-gqek) |
| `swsi_components.csv` | 22,659 | component × sub-basin × month (74 reservoirs, 51 streamflow gages, 51 forecast points) | [`xbs6-xrne`](https://data.colorado.gov/d/xbs6-xrne) |
| `swsp_plans.csv` | 308 | active plan × statute (307 plan ids) | [`izbn-diak`](https://data.colorado.gov/d/izbn-diak) |
| `snapshots/swsp_plans_<date>.csv` | 308 on 2026-12-09 | plan, as seen on that date | the same list, **committed and append-only** |
| `provenance.csv` | 4 | dataset | URL, dataset id, retrieval time, sha256, license, the dataset's `rowsUpdatedAt` |

Every row carries `run_id`. See [`docs/data-dictionary.md`](docs/data-dictionary.md).

**What the SWSI is.** The SWSI compares the water available in a basin this month (reservoir storage, last month's streamflow and forecast runoff, depending on the season) with the same month in past years. It runs from -4.17 (extremely dry) to +4.17 (extremely wet); NEP, the non-exceedance probability, is the percent of past years with less water. In June 2025 every basin was below normal, from South Platte -0.52 to San Juan-Dolores -2.91.

**The published SWSI stops at 2025-06.** On 2026-12-09 all three SWSI datasets end at report month 2025-06, although their `rowsUpdatedAt` is current. The audit reports how many months behind each table is; whether DWR still publishes the index is #151.

## Harmonization

- **`basin` → DWR division → snowpack basins.** `data/lookups/swsi_basins.csv` (hand-curated, committed) maps each of the seven SWSI basins to its DWR water division (`division` on every SWSI row) and to the snowpack pipeline's basins (#78): `Yampa-White` covers `Yampa-Green`, `White` and `North Platte` (Division 6), and `San Juan-Dolores` covers `San Juan` and `Dolores-San Miguel`. A test holds the crosswalk to the snowpack seed, so SWSI can be read beside basin percent of median. Reservoir storage joins on division (through the reservoir's water district and `co_pipeline_core.reference`) or, for the 74 reservoir components, on the component name.
- **`huc8`** is text with its leading digit kept (`10190002`), the USGS Watershed Boundary Dataset code.
- **`wdid`** on the plans joins to DWR structures (`pipelines/structures/`); `division`, `water_district` and their names come from the shared reference lookups (#94). 178 of 308 plan rows have no WDID.
- **No-index sentinel.** The source writes `-99.99` (sometimes `-99`) when a sub-basin has no SWSI that month (some HUCs have no components from October to December: 467 sub-basin-months). These are blanked in the SWSI and NEP columns.

## Substitute water supply plans are snapshotted

An SWSP lets a water user run an augmentation plan or a change of water right temporarily, with State Engineer approval, while a court case is pending or for up to five years (C.R.S. § 37-92-308, § 37-90-137(11) for gravel pits, § 37-83-105 for instream-flow loans). The list holds only active plans, so a plan that expires, is withdrawn or is replaced by next year's plan disappears. A live run writes `data/processed/snapshots/swsp_plans_<YYYY-MM-DD>.csv` (exclusive-create; never rewritten), and the monthly refresh's `persist-snapshots` job commits it. The first snapshot is 2026-12-09. Each plan's documents are in DWR's WebLink (`more_information`).

## Personal information

Following `docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93), the plans' `plan_name` is not requested. It is the applicant's title for the plan and is sometimes a person's full name; this PR added it to the GOVERNANCE.md rule-2 table and to `co_pipeline_core.personal_info`. The plans' section and quarter-section columns are not requested either: a plan can cover a single household's well, and township and range are precise enough for the questions here. A reader can still open one plan on DWR's site from `more_information` or `plan_id`. The SWSI tables name no one.

## How to run

```bash
uv sync --extra dev
uv run pytest -q                                                    # offline (16 tests)
uv run python -m water_supply_indices.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m water_supply_indices.pipeline --mode live --fresh  # live pull + dated plan snapshot
```

Exit codes: 0 ok · 1 a table is missing or failed to parse · 3 retrieval produced no raw files. `--no-snapshot` skips the snapshot; `--snapshot` writes one in demo mode.

## License

Code: MIT. Data: the four datasets are marked Public Domain on data.colorado.gov. Attribute them to the Colorado Division of Water Resources and each dataset's data.colorado.gov page. The State of Colorado's Terms of Service disclaimer applies.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
