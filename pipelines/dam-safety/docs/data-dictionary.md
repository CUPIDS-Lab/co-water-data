# Data dictionary: dam-safety

Every table is in `data/processed/`. Column names are DWR's REST spellings, verbatim; the Socrata design-review columns are renamed into the same vocabulary. Blank means the source sent null. Dates are `YYYY-MM-DD`; `modified` is DWR's last-change timestamp as sent. Every row carries `run_id` (the UTC start of the run, plus the GitHub Actions run id in CI).

## `dams.csv` (one row per `damId`)

| Column | Type | Meaning |
| --- | --- | --- |
| `jurisdiction` | text | `jurisdictional` (the State Engineer regulates it for safety, C.R.S. 37-87-105: generally over 10 ft high, 100 acre-feet of capacity, or 20 surface acres) or `non-jurisdictional` (on file, below those thresholds) |
| `damId` | text | DWR dam id, six digits with leading zeros (first two digits = water district at registration) |
| `damName`, `otherDamNames` | text | Official name and aliases. Kept: a dam is a non-well structure (GOVERNANCE.md rule 2, the `structureName` rule) |
| `nidId` | text | DWR's five-digit National Inventory of Dams number (jurisdictional only) |
| `wdid` | text | Water District Identifier of the dam's structure (seven digits); joins to DWR structures and diversion records. Its first two digits can differ from `waterDistrict` (the district of the decreed source) |
| `physicalStatus` | text | `Active`, `Breached`, `Never Built`, `Abandoned`, `Unknown` |
| `division`, `waterDistrict` | integer | DWR water division (1-7) and water district |
| `county` | text | County |
| `pm`, `township`, `range`, `section`, `q160`, `q40` | text / integer | Public Land Survey System location (principal meridian, township, range, section, quarter and quarter-quarter) |
| `utmX`, `utmY` | number | UTM easting and northing, NAD83 zone 13 (meters) |
| `latitude`, `longitude` | number | Decimal degrees, as DWR publishes them (not generalized: no row is a well) |
| `locationAccuracy` | text | How the location was set (`GPS`, `Digitized`, `Spotted from quarters` ...) |
| `stream` | text | Stream the dam impounds |
| `downstreamTown`, `townDistance` | text / number | Nearest downstream town and its distance (miles) |
| `yearCompleted` | integer | Year construction was completed |
| `purposes` | text | Purpose codes (NID codes, one letter per purpose: `I` irrigation, `S` water supply, `R` recreation, `C` flood control, `F` fish and wildlife, `P` fire protection or farm pond ...) |
| `federalLand`, `federalRegulations` | text | `Y`/`N`: on federal land; regulated by a federal agency |
| `damType` | text | Construction type code (NID codes, concatenated for composite dams: `RE` earth, `ER` rockfill, `PG` concrete gravity, `CN` concrete, `VA` arch, `OT` other ...) |
| `damLength`, `damHeight`, `crestElevation` | number | Feet |
| `normalStorage` | number | Normal storage, acre-feet |
| `surfaceArea` | number | Surface area at normal storage, acres |
| `drainageArea` | number | Drainage area above the dam, acres |
| `spillwayCapacity`, `outletCapacity` | number | Cubic feet per second |
| `outletDescription`, `outletInspection` | text | The outlet works, and when they were last inspected |
| `hazardClass` | text | Hazard if the dam failed: `High` (loss of life expected), `Significant` (significant damage, no loss of life expected), `Low`, `NPH` (no public hazard), `N` (not classified). A rating of consequence, not of condition |
| `eap`, `eapDate` | text / date | Emergency action plan on file: `Yes`, `No`, `Not Required`; date of the current plan |
| `eapInundationMap`, `inundationMapDate` | text / date | Whether the EAP has an inundation map, and its date |
| `lastInspectionDate` | date | Last State inspection |
| `overallConditions` | text | Condition rating from the last inspection: `Satisfactory`, `Conditionally Satisfactory`, `Unsatisfactory` |
| `safeStorage` | text | The State Engineer's storage finding: `Full Storage`, `Conditional Full Storage`, `Continue Existing Restriction`, `Recommended Restriction` |
| `currentRestrictions` | text | `YES` if the dam is under a storage restriction, else `No` |
| `modified` | timestamp | DWR's last change to the record |
| `moreInformation` | URL | The dam's DWR page (owner and documents are there, one record at a time) |
| `nidFederalId` | text | Derived: `CO` + `nidId` (the USACE NID id); blank without a five-digit `nidId`. Not yet checked against the NID (#146) |
| `divisionName`, `waterDistrictName` | text | Derived: from the DWR reference lookups (`co_pipeline_core.reference`, #94) on the row's own `division` / `waterDistrict` |

Non-jurisdictional rows leave the jurisdictional-only columns blank (`nidId`, `downstreamTown` ... `currentRestrictions`).

## `livestock_erosion_dams.csv` (one row per `receipt`)

Livestock water tanks and erosion-control dams filed with the State Engineer (C.R.S. 35-49), 1941 on. Same location columns as above, plus:

| Column | Type | Meaning |
| --- | --- | --- |
| `receipt` | integer | Filing receipt number |
| `applicationType` | text | `LIVESTOCK WATER TANK` or `EROSION CONTROL DAM` (5 blank) |
| `titleNo` | text | Filing number (`1-1941`) |
| `applicationDate`, `completionDate` | date | Filed; completed |
| `damHeight`, `spillwayHeight`, `spillwayWidth` | number | Feet |
| `drainageArea` | number | Acres |
| `tankCapacity` | number | Acre-feet |
| `outletSize`, `outletType` | text | Outlet |
| `moreInformation` | URL | The filing in DWR's document system |

Not published: `applicantName` and `title` (the filing's title, usually the applicant's name).

## `design_review.csv` and `snapshots/design_review_<date>.csv`

One row per project on the Active Design Review list (data.colorado.gov `m6vb-k9fw`) as seen on `snapshot_date`. There is no project id, and one dam can have two projects received on the same day, so the table has no unique key.

| Column | Socrata column | Meaning |
| --- | --- | --- |
| `snapshot_date` | | UTC date of the refresh that saw the row |
| `damId`, `damName`, `division`, `waterDistrict`, `county`, PLSS, `utmX`, `utmY`, `locationAccuracy`, `latitude`, `longitude` | `damid`, `dam_name`, `div`, `wd` ... `utm_x`, `umt_y` (sic), `latdecdeg`, `longdecdeg` | As in `dams.csv` |
| `projectType` | `project_type` | `NEW DAM`, `REPAIR PROJECT FOR AN EXISTING DAM`, `MODIFICATION OF AN EXISTING DAM`, `ENLARGEMENT OF AN EXISTING DAM` |
| `receivedDate`, `approvedDate`, `rejectedDate` | `received`, `approved`, `rejected` | Plans received, approved, rejected (blank if not yet) |
| `designFirm` | `company` | Engineering firm of record (spelled as entered: `W.W. WHEELER` and `W. W. WHEELER & ASSOCIATES` are one firm) |
| `status` | `status` | Review stage, with its phase in parentheses (`PLANS APPROVED (DESIGN PHASE)`) |
| `daysUnderSeoReview` | `days_under_seo_review` | Days under State Engineer's Office review since received |
| `moreInformation` | `more_information` | The dam's DWR page |
| `source_rows_updated_at` | | The dataset's `rowsUpdatedAt` (UTC) at retrieval |

Not requested: `primary_name`, `primary_contact` (owner) and `location` (a duplicate of the coordinates).

## `provenance.csv`

One row per source (`co_pipeline_core.provenance`): URL, retrieval time, sha256 of the raw response, extraction quality, license; for the design review, `extraction_notes` carries `rowsUpdatedAt=`.

## Known issues

- 150 dams (2026-12-09) have a WDID whose district differs from `waterDistrict`; most are district 2 reservoirs with district 7 WDIDs. Two WDIDs are malformed. Three dams and eight livestock filings have no water district.
- Hazard classes mix words and codes (`High`, `Significant`, `Low`, `NPH`, `N`); DWR sends both.
- Design-firm names are free text and unstandardized.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
