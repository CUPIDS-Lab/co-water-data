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
| `nidFederalId` | text | Derived: `CO` + `nidId` (the USACE NID id); blank without a five-digit `nidId`. Checked against the NID on every live run (#146; see *National Inventory of Dams cross-check*) |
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

## National Inventory of Dams cross-check (#146)

`data/audit/nid_crosscheck.csv` (an audit file, not a published table) has one row per DWR dam with a `nidFederalId` or an NID record, plus one per Colorado NID record that no DWR dam matched. It is built by `dam_safety.nid` from the USACE NID national CSV (<https://nid.sec.usace.army.mil/api/nation/csv>; public, no key). Only the Colorado rows and 22 person-free columns are kept. The NID's `Owner Names` holds private owners' names, so it and `Designer Names` are dropped while the file streams and never saved.

**Matching**, in order: (1) `agency_id`: the NID's *State or Federal Agency ID* equals DWR's `damId`. (2) `associated_name`: several NID records share the NID ID `nidFederalId` (a main dam and its associated structures) and exactly one of them has a name that agrees with DWR's. A dike or spillway the NID lists as an associated structure shares its main dam's NID ID and gets a suffixed Federal ID (`CO01656S002`); DWR gives each embankment of such a complex the main dam's id. (3) `federal_id`: the NID's *Federal ID* equals `nidFederalId`. (4) `nid_id`: the NID's *NID ID* equals `nidFederalId` and is unique.

| column | meaning |
|---|---|
| `damId`, `nidFederalId`, `jurisdiction`, `physicalStatus` | DWR side (blank on `nid_only` rows) |
| `match_status` | `matched`, `dwr_only` (DWR's `nidFederalId` is not in the NID), `nid_only` (Colorado NID record no DWR dam matched) |
| `match_method` | `agency_id`, `associated_name`, `federal_id` or `nid_id` (above) |
| `nid_federal_id`, `nid_id`, `nid_source_agency`, `nid_agency_id`, `nid_associated_structure` | NID side |
| `dwr_name`, `nid_name`, `name_agrees` | Names agree if any DWR name (`damName`, `otherDamNames`) and NID name (*Dam Name*, *Other Names*, *Former Names*) match once words like DAM, RESERVOIR, LAKE and punctuation are removed, or one's words contain the other's |
| `distance_km`, `location_disagrees` | Great-circle distance between the two coordinates; disagrees above 1 km |
| `height_dwr_ft`, `height_nid_ft`, `height_disagrees` | DWR `damHeight` vs NID *Dam Height (Ft)*; disagrees if the difference exceeds 1 ft and 5% of DWR's value |
| `storage_dwr_af`, `storage_nid_af`, `storage_disagrees` | DWR `normalStorage` vs NID *Normal Storage (Acre-Ft)*; disagrees above 1 af and 5% |
| `hazard_dwr`, `hazard_nid`, `hazard_comparison` | `agrees` / `disagrees` over High, Significant and Low. `no_equivalent` for DWR's `NPH` and `N`, which have no NID class. `dwr_blank` where DWR has no class (the non-jurisdictional inventory) |
| `eap_dwr`, `eap_nid`, `eap_disagrees` | DWR `eap` vs NID *EAP Prepared* (both use Yes / No / Not Required) |

**Results, 2026-12-09.** NID data last updated 2026-12-09; 1,984 Colorado records. DWR side: the data.colorado.gov mirrors of the two inventories (`mgjv-xmr5`, `6smc-zj6j`, refreshed 2026-12-09), because the DWR REST quota was used up that day.

- Matched **1,936**: 1,694 jurisdictional; by `agency_id` 1,805, `federal_id` 119 and `associated_name` 12. No matched DWR `nidFederalId` named a different record than the one found. Four DWR dams of the Horsetooth complex (Spring Canyon, Dixon Canyon, Soldier Canyon, Satanka) all carry Horsetooth's `CO01659`; the NID lists them as Horsetooth's associated structures `CO01659S001`–`S004`, and the name rule pairs each with its own record. Carter Lake Dams #1–#3 (`CO01650`) and Marys Lake #1–#2 (`CO01660`) match the same way. Among records sharing an id, an exact name wins over a looser word match, so `GRANBY` pairs with Granby Dam rather than Granby Dike 2.
- **242 DWR non-jurisdictional dams are in the NID**, matched on `damId`, and the NID marks them state-regulated. DWR's own inventory says they fall below the jurisdictional thresholds. Ask DWR which is current before counting them either way.
- **DWR only: 471** `nidFederalId`s are not in the NID: 144 breached, 39 abandoned, 27 never built and 261 active. 253 of the active ones are Low, `NPH` or `N` hazard; 8 are high or significant: Otter Pond (410208), Onion Valley Auxiliary (400752), Coal Creek (590117), Bunger (070140), Discovery Park (510212), High Peak Camp #4 (050342), and Chimney Hollow and its saddle dam (040248, 040249).
- **NID only: 49** Colorado records match no DWR dam: Forest Service 16, Bureau of Reclamation 12, State-sourced 9, Mine Safety and Health Administration 6, other federal 6. 15 of them are associated structures (dikes).
- **Hazard class: 1,515 agree, 41 disagree.** DWR → NID: High → Significant 19, Low → Significant 8, Significant → High 5, Significant → Low 4, Low → High 3, High → Low 2. In addition, 138 dams are `NPH` or `N` in DWR (135 `NPH` are Low in the NID), and 242 have no DWR class. Where they differ, DWR is the regulator of record for state-jurisdictional dams. Most of the NID's Colorado records name Colorado as their source agency.
- **EAP: 20 disagree** (DWR → NID: Yes → No 7, Yes → Not Required 5, Not Required → No 2, No → Not Required 1, Not Required → Yes 5).
- **Height: 70 disagree (65 jurisdictional), storage: 110 (106)**, beyond the tolerances. Height compares DWR's dam height with the NID's *Dam Height*. The NID's own *NID Height* and *NID Storage* are the maxima of several measures and are not comparable.
- **Location: 19 pairs over 1 km** (4 over 5 km, up to 129 km for Case #1, where the NID latitude is 39.5 against DWR's 40.66). Five NID records have no coordinates.
- **Name: 9** pairs share no name. Most are spelling variants (Mount / Mt. Elbert Forebay, Fruit Growers / Fruitgrowers, Soap Retention / "Retenton", J.N. / J.H. Holland No. 2, the Mill Creek numbering, Browning and Reese #1 / "Timpas 1"), one is a renaming (Welton / Fortune), and one DWR record is named only `470311` (NID: Anderson Reservoir). Read these by hand before treating them as different dams.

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
