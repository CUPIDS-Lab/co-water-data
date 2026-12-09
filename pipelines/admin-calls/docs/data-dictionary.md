# Data dictionary — Colorado administrative calls

Two deliverables, one set of call columns:

| File | Unit of observation | Key | Regenerable? |
|---|---|---|---|
| `data/processed/admin-calls.csv` | one administrative call (1950 → today) | `call_number` | yes — rebuilt from the DWR API on every run |
| `data/processed/snapshots/active_calls_<YYYY-MM-DD>.csv` | one call in effect on one day, as DWR's active list showed it | `(snapshot_date, call_number)` | **no** — DWR overwrites the active list; these files are the only record |

`data/processed/provenance.csv` holds one row per extract (`source`, `vintage`, `source_url`, `retrieved_at`, `sha256`, `extraction_quality`, `parser_module`, `source_license`); join on `(source, vintage)`. The machine contract is `src/admin_calls/schema.py` (`CALL_COLUMNS`, `ARCHIVE_COLUMNS`, the pandera model `CanonicalCalls`).

## Background: what a call is

When a stream cannot fill every decreed water right, the most senior right that is short **places a call**. The Division Engineer then orders rights **junior** to the calling right, upstream of the calling structure, to stop diverting (curtailment) — unless shutting them off would not deliver water to the caller (a **futile call**). Seniority is ranked by the **priority administration number**: a smaller number is more senior. A right is **out of priority** while a call by a more senior right affects its reach. See [`docs/reference/colorado-water/03-administration.md`](../../../docs/reference/colorado-water/03-administration.md) §2 for the water-law background, and [`01-foundations.md`](../../../docs/reference/colorado-water/01-foundations.md) §8 for priority dates and the admin number formula.

## Call columns (both files)

DWR field names are given in parentheses. Three derived reference labels (`division_name`, `location_water_district`, `location_water_district_name`, #122) are in the call table only: the daily snapshots keep the columns they were committed with. DWR's free-text `setComments` and `releaseComment` are not requested (GOVERNANCE.md rule 2, #142); snapshots committed before that change (through 2026-12-09) still carry them as `set_comments` and `release_comment`, and are not rewritten. Text is passed through as DWR publishes it (trimmed; an empty string becomes missing).

| Column | Type | Meaning |
|---|---|---|
| `call_number` (`callNumber`) | integer | DWR's unique identifier for the call. The key of the call table; stable across the active list and the history, so it joins the archive to the history. |
| `call_type` (`callType`) | text | DWR's help page lists four types: "Call, Futile Call, Nonconsumptive Call, or Authorized Diversion". `CALL` — a senior right is calling for water, and juniors in the affected reach are curtailed. `FUTILE CALL` — a reach or right for which curtailment would not deliver water to the caller, so juniors there may keep diverting (mostly Division 3). `NONCONSUMPTIVE CALL` — a call by a non-consumptive right, such as the 30 cfs fishery call at Littleton Boat Chute No. 9, which limits exchanges through the reach. `AUTHORIZED DIVERSION` — a diversion DWR authorizes while a call is on; 315 of 349 are in Division 2 (Arkansas), at storage canals and reservoirs. DWR does not define the last two further; check a call's `more_information` page before interpreting one. Counts on 2026-12-08: 34,913 `CALL`, 555 `FUTILE CALL`, 277 `NONCONSUMPTIVE CALL`, 349 `AUTHORIZED DIVERSION` of 36,094. |
| `division` (`division`) | integer 1–7 | DWR water division (1 South Platte, 2 Arkansas, 3 Rio Grande, 4 Gunnison, 5 Colorado, 6 Yampa/White, 7 San Juan/Dolores). |
| `division_name` | text | **Call table only** (#122). DWR's name for `division`, from the shared reference table `waterdivision` (`co_pipeline_core.reference`). Derived. |
| `water_source` (`waterSourceName`) | text | The stream the call is on, as DWR names it. Missing on 25 calls. Names are DWR's, not GNIS-normalized. |
| `location_wdid` (`locationWdid`) | text, 7 digits | **WDID of the calling structure** — where the call is placed (usually the headgate of the senior ditch, canal or reservoir inlet). A WDID is DWR's structure id: the first two digits are the water district, so keep it as text (`0200824`, not `200824`). Joins to DWR structures, water rights and diversion records. |
| `location_water_district` | integer | **Call table only** (#122). The calling structure's water district: the first two digits of `location_wdid` (`co_pipeline_core.reference.water_district_of_wdid`). Derived. |
| `location_water_district_name` | text | **Call table only** (#122). DWR's name for `location_water_district`, from the reference table `waterdistrict`; blank for a district the table doesn't know (none in the 2026-12-09 history: all 36,094 calls are named). Derived. |
| `location_structure_name` (`locationStructureName`) | text | Name of the calling structure. Blank when the structure is a well (see *Personal information*). |
| `location_stream_mile` (`locationWdidStreammile`) | number | DWR stream mile of the calling structure on its stream network. |
| `location_latitude`, `location_longitude` | decimal degrees | Location of the calling structure (DWR's coordinates for the WDID). Rounded to two decimals when the calling structure is a well (see *Personal information*). |
| `coord_precision_deg` | number | `0.01` when the calling structure's coordinates were rounded because it is a well; blank when they are as DWR publishes them. Derived. |
| `priority_wdid` (`priorityWdid`) | text, 7 digits | **WDID of the structure that holds the calling right.** Equal to `location_wdid` on 59% of calls. It differs (41%) when the call is administered at one structure on behalf of a right decreed to another, for example a call located at the Home Supply Ditch by a right of Mariano Reservoir, or a compact delivery point. |
| `priority_structure_name` (`priorityStructureName`) | text | Name of the structure that holds the calling right (well names blanked; see below). |
| `priority_admin_number` (`priorityAdminNumber`) | number, 5 decimals | **Priority administration number of the calling right — its seniority.** Smaller = more senior. DWR's rule: the integer part is the number of days from 1849-12-31 to the appropriation date; if the right was adjudicated after rights in an earlier adjudication that are junior to it (the Subordination Doctrine), the integer part is the days to that *previous adjudication date* and the five-digit fractional part is the days to the appropriation date. Example: `26302.23953` = adjudication date 1922-01-05, appropriation date 1915-08-01. Decode with `admin_calls.schema.admin_number_dates`. Compare admin numbers only within one stream system. Every junior right in the affected reach with a *larger* admin number is out of priority while this call is on. |
| `priority_order_number` (`priorityOrderNumber`) | integer | Distinguishes rights with identical dates that a court decreed to have different priorities. 0 when not needed. |
| `priority_date` (`priorityDate`) | date | The date in the integer part of the admin number. DWR describes it as "the appropriation date or the previous adjudication date"; on all 36,094 calls (2026-12-09) it equals `1849-12-31 + floor(priority_admin_number)` days, so for a subordinated right it is the adjudication date, not the appropriation date. |
| `priority_number` (`priorityNumber`) | text | The early district courts' priority number for the right (e.g. `3`, `G79`). Missing for about 45% of calls; not unique across districts. |
| `bounding_wdid` (`boundingWdid`) | text, 7 digits | **Upper terminus of the call.** Rights above this structure are not curtailed by it. Blank (on 98% of calls) means the call extends to the headwaters of the basin. |
| `bounding_structure_name` (`boundingStructureName`) | text | Name of the bounding structure. |
| `bounding_latitude`, `bounding_longitude` | decimal degrees | Location of the bounding structure. |
| `set_at` (`dateTimeSet`) | ISO-8601 text | **When the call was set**, with DWR's local UTC offset (`-06:00` daylight, `-07:00` standard), kept exactly as published. Two-thirds of calls are set at 08:00 local. |
| `released_at` (`dateTimeReleased`) | ISO-8601 text | **When the call was released.** Blank while the call is still in effect. |
| `set_date` | date | Local calendar date of `set_at` (its first ten characters). Derived. Use this, not a UTC conversion, for day counts: converting to UTC would move an evening event to the next day. |
| `released_date` | date | Local calendar date of `released_at`. Derived. |
| `is_active` | true/false | True when `released_at` is blank: the call was in effect when retrieved. Derived. |
| `modified` (`modified`) | ISO-8601 text | Last time the record changed in DWR's database. A call can be edited after it is released; the history shows the latest version only. |
| `more_information` (`moreInformation`) | URL | DWR's page for the call. |

### Call-table columns only (`admin-calls.csv`)

| Column | Meaning |
|---|---|
| `source` | Which endpoint the kept row came from: `dwr_calls_historical` (`administrativecalls/historical`) or `dwr_calls_active` (`administrativecalls/active`). The history includes the calls still in effect, so most rows come from it; when both endpoints return a call, the row with the later `modified` is kept, and on a tie the active list. |
| `vintage` | `current` — a live pull. The retrieval time is `provenance.csv:retrieved_at`. |

### Archive columns only (`active_calls_<date>.csv`)

| Column | Meaning |
|---|---|
| `snapshot_date` | The Mountain-time calendar date the active list was retrieved. Equals the date in the file name. |
| `retrieved_at` | DWR's own `ResultDateTime` for the response (local time with offset). |
| `run_id` | The run that wrote the file: `gh-<run id>-<attempt>` for the daily GitHub Actions job, `local-<UTC stamp>` otherwise. |
| `response_sha256` | SHA-256 of the raw response bytes, so a snapshot can be tied to exactly what DWR returned. |

A snapshot with a header and no rows records that DWR listed no call in effect that day. A day with no file is a day the job did not run (see `audit.archive_report`). Snapshots are written once and never edited; to correct one, add a note in the decision log rather than changing the file.

## Personal information (#93)

This follows [`GOVERNANCE.md`](../../../docs/governance/GOVERNANCE.md) §Personal information in public agency records. The call endpoints carry no contact, address, owner or parcel fields; the pipeline requests 23 of the 25 documented columns by name with `fields=` (rule 1; the two free-text comments are dropped under rule 2, #142), so a column DWR adds later is not cached without review, and `tests/test_personal_info.py` checks the field list and both schemas against the shared rule (rule 6). Structure names of ditches, canals and reservoirs are public landmarks and are kept. A **well's** structure name is often its owner's name. The call record has no `structureType`, so each location, priority and bounding WDID is looked up in a committed seed, `data/lookups/structure_types.csv` (#157): DWR's own `structureType` for every WDID in the call history, from the `structures` endpoint (the source the structures pipeline, #97, publishes). A structure DWR types `WELL`, or leaves untyped, is a well (`co_pipeline_core.personal_info.is_well_type`). Only a WDID the seed does not hold (a structure that first places a call after the seed was built) falls back to the old name test: a name containing the word `WELL`. A well's `*_structure_name` is blanked in both deliverables, and when it is the calling structure its coordinates are rounded to 0.01° with `coord_precision_deg` = 0.01 (rule 3). On the 2026-12-09 history this blanks 18 location and 24 priority names (5 distinct wells; no bounding structure is a well), and rounds the coordinates of 3 distinct calling wells. The type test catches a well whose name lacks the word (`MOGOTE CAMPGROUND NO 1`) and keeps the name of a structure DWR types `DITCH` although its name contains it (a `... SUMP WELL`). The audit reports how many 0.01° cells hold exactly one calling well (1 on 2026-12-09) and lists any call WDIDs missing from the seed. The WDID is kept: a reader can look one structure up on DWR's site. Free-text comments are not fetched: the maintainer's 2026-12-09 decision on #142 drops every DWR free-text comment or remark column, because no one reviews them row by row. Those in the 2026-12-08 snapshot name districts and storage pools, not people.

### `data/lookups/structure_types.csv`

The seed the rule reads: `wdid` (7-digit text) and `structureType` (DWR upper case: DITCH, RESERVOIR, MINIMUM FLOW, PIPELINE, PUMP, WELL, …; blank if DWR gives none). One row per WDID in the call history (2,672 on 2026-12-09, all found; 5 typed WELL). Built by `scripts/build_structure_type_seed.py` (one call-history request plus one `structures?fields=wdid,structureType` request per 50 WDIDs); `data/lookups/manifest.csv` records the request, retrieval time, WDIDs asked for, rows and the CSV's SHA-256, and `tests/test_structure_types.py` fails if the CSV is edited by hand. Regenerate it, rather than editing it, when the audit reports unseeded WDIDs, and log the regeneration in `docs/reference/decision-log.md`. Snapshots already committed are not rewritten: a snapshot keeps the rule that was in force on its date (the 2026-12-08 snapshot used the name test).

## Known limitations

- **Reach is not in the table.** A call curtails juniors upstream of `location_wdid` (and below `bounding_wdid` when set) on the stream network. The table does not say which structures that covers; DWR's `analysisservices/callanalysisbywdid` does, per structure. Counting days "out of priority" by `water_source` alone is an approximation; see [`call-analysis-recipes.md`](call-analysis-recipes.md).
- **The history is a current view.** Records edited after the fact show only their latest version (`modified`). The daily archive starts 2026-12-08; before that there is no as-published record.
- **Early records are reconstructions.** Division 1 calls from the 1950s onward were entered from official paper records (SPDSS Task 7.1); coverage before about 2000 is uneven across divisions (`data/audit/calls-per-year.csv`).

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
