# Data dictionary: water-supply-indices

Every table is in `data/processed/`. Column names are the data.colorado.gov field names; the plans' `div` and `wd` become `division` and `water_district`. Blank means the source sent null (or, in the SWSI and NEP columns, the no-index sentinel `-99.99`). Dates are `YYYY-MM-DD`. Every row carries `run_id` (the UTC start of the run, plus the GitHub Actions run id in CI).

## `swsi_basin.csv` (key: `basin`, `report_year`, `report_month`)

| Column | Type | Meaning |
| --- | --- | --- |
| `basin` | text | One of seven major river basins: `South Platte`, `Arkansas`, `Rio Grande`, `Gunnison`, `Colorado`, `Yampa-White`, `San Juan-Dolores` |
| `division` | integer | Derived: the DWR water division the basin matches (`data/lookups/swsi_basins.csv`) |
| `report_year`, `report_month` | integer | The SWSI's month |
| `report_date` | date | Derived: the first day of that month |
| `swsi` | number | Surface Water Supply Index, -4.17 (extremely dry) to +4.17 (extremely wet); 0 is the median |
| `nep` | number | Non-exceedance probability, percent: the share of past years with less water this month |
| `swsi_previous_month`, `change_from_previous_month` | number | Last month's SWSI and the change |
| `swsi_previous_year`, `change_from_previous_year` | number | The same month last year and the change |

## `swsi_huc.csv` (key: `huc8`, `report_year`, `report_month`)

As above, per 8-digit HUC sub-basin, plus:

| Column | Type | Meaning |
| --- | --- | --- |
| `huc8`, `huc8_name` | text | USGS Watershed Boundary Dataset sub-basin code (text, 8 digits) and name |
| `reservoir_storage_nep`, `stream_flow_nep`, `forecasted_runoff_nep` | number | NEP of each component group in the sub-basin (blank when the group isn't used that month) |

No `swsi_previous_month` columns (the source has none). 467 sub-basin-months have no index (`swsi` blank); in 238 of them the source still gives `nep` = 50, kept as sent.

## `swsi_components.csv` (key: `huc8`, `report_year`, `report_month`, `component_type`, `component_id`, `component_name`)

| Column | Type | Meaning |
| --- | --- | --- |
| `basin`, `division`, `huc8`, `huc8_name`, `report_*` | | As above |
| `component_type` | text | `ReservoirStorage`, `PrevMoStreamflow` (last month's streamflow), `ForecastedRunoff` |
| `component_id` | text | Identifier: an 8-digit SWSI reservoir id, a USGS site number, or a forecast point |
| `component_name` | text | Reservoir, gage or forecast point name. Part of the key: in 2016-07 the id `07099400` was used for both `ARKANSAS RIVER ABOVE PUEBLO` and `PUEBLO RESERVOIR INFLOW` |
| `component_volume` | number | Water available to the component at the start of the month, acre-feet |
| `component_nep` | number | The component's non-exceedance probability, percent |

A component can appear in several sub-basins in one month (a main-stem gage counted for each sub-basin it serves).

## `swsp_plans.csv` and `snapshots/swsp_plans_<date>.csv` (key: `plan_id`, `plan_type`)

| Column | Type | Meaning |
| --- | --- | --- |
| `snapshot_date` | date | UTC date of the refresh that saw the row |
| `plan_id` | integer | State Engineer's Office plan id. One plan can be listed under two statutes (plan 9344), hence the key |
| `plan_type` | text | Statutory basis: `37-92-308(4) PLAN PENDING COURT APPLICATION`, `37-92-308(5) PLANS LESS THAN 5 YEARS`, `37-92-308(7) PLAN EMERGENCY`, `37-90-137(11) GRAVEL PIT PLAN`, `37-83-105(2)(a) Instream Flow Loan` |
| `plan_status` | text | Status of this year's plan (`Approved`, `Pending`, `Additional Info Needed`, `Decreed`, `Withdrawn` ...) |
| `wdid` | text | Structure the plan operates (blank for 178 of 308 rows) |
| `division`, `water_district` | integer | DWR water division and district |
| `division_name`, `water_district_name` | text | Derived: DWR reference lookups (`co_pipeline_core.reference`, #94) |
| `county`, `pm`, `township`, `range` | text | County and Public Land Survey System township and range (section and quarters are not requested) |
| `submitted_date`, `date_notice_sent`, `start_date`, `expiration_date` | date | This year's plan: submitted, notice sent to parties, operation starts, expires |
| `case_number` | text | Pending water-court case (e.g. `22CW3126`) |
| `drms_permit_no` | text | Division of Reclamation, Mining and Safety permit, for mining operations |
| `more_information` | URL | The plan's documents in DWR's WebLink |
| `source_rows_updated_at` | timestamp | The dataset's `rowsUpdatedAt` (UTC) at retrieval |

Not requested: `plan_name` (sometimes a person's name), `section`, `q160`, `q40`.

## `provenance.csv`

One row per dataset (`co_pipeline_core.provenance`): URL, retrieval time, sha256 of the saved rows, extraction quality, license; `extraction_notes` carries `dataset=<id>` and `rowsUpdatedAt=`.

## `data/lookups/swsi_basins.csv` (committed, hand-curated)

| Column | Meaning |
| --- | --- |
| `basin` | SWSI basin name, as the source spells it |
| `division` | DWR water division (1 South Platte, 2 Arkansas, 3 Rio Grande, 4 Gunnison, 5 Colorado, 6 Yampa-White and North Platte, 7 San Juan-Dolores) |
| `snowpack_basins` | The snowpack pipeline's `basin` values that fall in it, `;`-separated |

## Known issues

- The SWSI ends at 2025-06 on the 2026-12-09 pull (#151).
- Two component rows have a negative `component_volume`; kept as sent.
- 15 plans have a WDID whose district differs from `water_district`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
