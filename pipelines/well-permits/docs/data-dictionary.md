# Data dictionary — well-permits

Two published tables plus a provenance sidecar, all under `data/processed/`. Every row carries `source`, `snapshot_date` (the UTC date the snapshot was fetched, `YYYY-MM-DD`) and `run_id` (the UTC time the clean step ran, `YYYYMMDDTHHMMSSZ`). Column names are DWR's own (camelCase on REST, snake_case on Socrata) so they can be looked up in the source documentation.

**Personal information.** Owner, contact, physical-address and parcel columns, the precise-location columns, and the final permits' `claimant` are never fetched (`GOVERNANCE.md` §Personal information in public agency records). `tests/test_personal_info.py` fails if one is added.

## `well-permits.csv` — DWR well permits and applications

Source: DWR REST `wellpermits/wellpermit` (<https://dwr.state.co.us/Rest/GET/Help/Api/GET-api-v2-wellpermits-wellpermit>). One row per permit *location record*: a permit can have an application location and a construction-report location (`locationType`). DWR's response repeats a record once per contact; once the contact columns are left out those rows are identical and are collapsed.

| Column | Type | Meaning |
|---|---|---|
| `source` | text | `dwr_wellpermit` |
| `snapshot_date` | date | Date the snapshot was fetched (UTC) |
| `run_id` | text | Clean-run identifier |
| `receipt` | text | DWR receipt number of the application (the record's identifier; trailing padding removed). Not unique alone: see `locationType`. |
| `permit` | text | Well permit number, e.g. `1987001-AB`; blank until a permit is issued |
| `permitCurrentStatusDescr` | text | Current status (Application Received, Well Constructed, Permit Expired, Well Abandoned, ...) |
| `permitCategoryDescr` | text | Permit category (Residential, General Purpose, Monitoring/Observation, Final Permit, Geoexchange System Loop Fields, ...) |
| `division` | integer | DWR water division 1–7; blank for about 2,700 records |
| `waterDistrict` | integer | DWR water district |
| `divisionName` | text | DWR's name for `division` (`divisionName` in the shared reference table `waterdivision`, read through `co_pipeline_core.reference`, #122). Derived; blank when `division` is blank. |
| `waterDistrictName` | text | DWR's name for `waterDistrict` (`waterDistrictName` in `waterdistrict`; district numbers are unique statewide). Derived; blank for a blank, `0` or unknown code. |
| `county` | text | County |
| `designatedBasinName` | text | Designated ground water basin (Eastern Plains), if any |
| `managementDistrictName` | text | Ground water management district within a designated basin, if any |
| `denverBasinAquifer` | text | Whether the well is in a Denver Basin aquifer |
| `locationType` | text | `Well (Application/Permit)`, `Well (Construction Report)` or `Well (DWR Located)` |
| `pm`, `township`, `range` | text | PLSS principal meridian, township and range (a 36-square-mile township; section and quarter-quarters are not published) |
| `latitude`, `longitude` | decimal degrees | **Rounded to 0.01°** (about 1.1 km by 0.85 km) |
| `coord_precision_deg` | decimal | Always `0.01`: the precision of `latitude` / `longitude` |
| `locationAccuracy` | text | How DWR located the well (GPS, spotted from quarters, ...); describes the source coordinate, before rounding |
| `dateApplicationReceived` | date | Application received |
| `datePermitIssued` | date | Permit issued |
| `datePermitExpires` | date | Permit expires (if the well is not constructed) |
| `dateWellCompleted` | date | Well construction completed |
| `datePumpInstalled` | date | Pump installed |
| `date1stBeneficialUse` | date | First beneficial use of water |
| `dateWellPlugged` | date | Well plugged and abandoned |
| `associatedAquifers` | text | Aquifer(s) named on the permit |
| `asBuiltAquifers` | text | Aquifer(s) the constructed well draws from |
| `associatedUses` | text | Permitted uses (Domestic, Household use only, Irrigation, Commercial, Stock, ...) |
| `elevation` | feet | Ground elevation |
| `depthTotal` | feet | Total well depth |
| `topPerforatedCasing`, `bottomPerforatedCasing` | feet | Depth to the top and bottom of the perforated casing |
| `pumpTestYield` | gpm | Yield from the pump test |
| `staticWaterLevel` | feet | Depth to static water level at construction |
| `staticWaterLevelDate` | date | Date of that measurement |
| `wdid` | text | DWR structure identifier, when the well is also a diversion structure |
| `associatedCaseNumbers` | text | Water court case number(s) |
| `driller`, `drillerLic` | text | Licensed well-construction contractor and license number (kept: a contractor acting professionally) |
| `pumpInstaller`, `pumpLic` | text | Licensed pump installer and license number |
| `modified` | datetime | Last time DWR modified the record |
| `moreInformation` | URL | The record's page on DWR's site (where one permit's owner can still be looked up, one at a time) |

## `final-permits.csv` — Colorado Ground Water Commission final permits

Source: Socrata `4rcf-bncv` on data.colorado.gov (<https://data.colorado.gov/d/4rcf-bncv>), the "DWR Final Permit" dataset, marked Public Domain. A final permit establishes, or adjudicates, an absolute designated ground water right within a designated basin. One row per `permit_no` + `permit_suf`. **No coordinates**: the dataset locates a well only by UTM, PLSS section and footage, which are not published.

| Column | Type | Meaning |
|---|---|---|
| `source`, `snapshot_date`, `run_id` | | As above (`source = gwc_final_permits`) |
| `permit_no`, `permit_suf` | integer, text | Permit number and suffix (e.g. `18` + `RFP` reads as permit 18-RFP) |
| `status` | text | Final Permit Completed, Pending, Evaluation Complete, or blank |
| `designated_basin`, `management_district` | text | Designated basin and management district |
| `date_issued`, `date_amended` | date | Issued and last amended |
| `div`, `wd` | integer | Water division and water district |
| `division_name`, `water_district_name` | text | DWR's names for `div` and `wd`, from the same reference tables (#122). Derived; blank for a blank, `0` or unknown code. |
| `county`, `pm`, `township`, `range` | text | County and PLSS township/range |
| `location_accuracy` | text | How the (unpublished) location was determined |
| `priority_date` | date | Priority date of the right |
| `appropriation` | acre-feet/year | Annual appropriation |
| `pump_rate` | gpm | Permitted pumping rate |
| `flow_meter` | text | Whether a flow meter is required |
| `acres` | acres | Irrigated acres |
| `use1`, `use2`, `special_use` | text | Uses |
| `aquifer1`, `aquifer2`, `aquifer_other` | text | Aquifers |
| `commingled_authorization`, `commingled_wells`, `commingled_approp`, `commingled_acres` | | Commingling: whether authorized, the other wells' permit numbers, combined appropriation and acres |
| `altpt_authorization`, `altpt_wells` | | Alternate points of diversion |
| `expacres_authorized`, `expacres_priority`, `expacres_acres`, `expacres_approp` | | Expanded acres: whether authorized, priority, acres, appropriation |
| `more_information` | URL | The permit's documents in DWR's Laserfiche archive |

Not published from this dataset: `claimant` (the owner), `section`, `q160`/`q40`/`q10`, `coordsew`/`coordsns` and directions, `utm_x`/`utm_y`, the `location` point, and the free-text `comment`, which has not been reviewed for names.

## `permit-actions.csv` — permit action history (#140)

Source: DWR REST `wellpermits/wellpermitactionhistory` (<https://dwr.state.co.us/Rest/GET/Help/Api/GET-api-v2-wellpermits-wellpermitactionhistory>). One row per action on a permit, collapsed from DWR's one-row-per-contact response. Joins `well-permits.csv` on `receipt`.

| Column | Type | Meaning |
|---|---|---|
| `source` | text | `dwr_permitaction` |
| `snapshot_date`, `run_id` | | As above |
| `receipt` | text | Receipt number of the permit (padding removed); joins `well-permits.csv` |
| `permit` | text | Permit number as DWR lists it on the action |
| `division` | integer | Water division the action was queried under (the partition; DWR requires an area filter) |
| `actionName` | text | DWR's action name (reference table `permitactionname`): Application Received, Permit Issued, Well Constructed, Pump Installed, Well Plugged and Abandoned, Hydrogeology Review Completed, Well Inspected (Key Phase / Routine), Dry Hole Constructed, Amended Final Permit Issued |
| `actionDate` | date | Date of the action, `YYYY-MM-DD`, the local calendar date DWR recorded. Recent actions carry a time of day in DWR's data; it is not published. |

Not published: `actionComment` (free text, not reviewed for names), every permit column the endpoint repeats (contact, physical address, parcel, PLSS and UTM included), and the **"Change in Owner Name / Mailing Address"** action. That action dates a change of owner, not anything about the well (225,876 rows statewide on 2026-12-09). Actions on permits with no water division can't be queried, because the endpoint requires an area. Statewide row counts by action name (raw, before de-duplication, 2026-12-09) are in `survey-notes.md`.

## `provenance.csv`

One row per saved response page: `source`, `vintage` (= `snapshot_date`), `source_url` (the exact request, including its column list), `retrieved_at`, `sha256` of the raw page, `extraction_quality`, `extraction_notes`, `parser_module`, `source_license`.

## Audit outputs (`data/audit/`, not published)

`summary-latest.md` (row counts, status/category/decade tables, the personal-information checks: rows over 0.01° precision, which must be 0, and **cells holding exactly one well**), `count-reconciliation.md` (REST vs Socrata counts per division, and rows fetched per division in a snapshot), the action-history section of `summary-latest.md` (rows by action name × division, and actions whose `receipt` is not in `well-permits.csv`), `fetch_errors.json`, `extraction_errors.json`, `raw-profile-*.md`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
