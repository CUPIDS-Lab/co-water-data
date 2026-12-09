# Data dictionary — water rights

Three tables in `data/processed/`, plus `provenance.csv`. Source: the Colorado Division of Water Resources (DWR) water-rights tabulation, CDSS REST API v2 (`waterrights/netamount`, `waterrights/transaction`; help: <https://dwr.state.co.us/rest/get/help>). Field meanings below follow DWR's API help pages (retrieved 2026-12-09) unless marked otherwise. The machine-readable contract is `src/water_rights/schema.py`.

## `net-amounts.csv` — one row per net-amount right

The **net** amount is what is left of a right after every decree action: the original or supplemental adjudication, plus transfers in, minus transfers out and abandonments, with conditional amounts moved to absolute as they are made absolute.

| column | type | meaning | DWR field |
|---|---|---|---|
| `right_id` | integer | DWR's id for the net-amount record. **Primary key.** | `waterRightNetAmtNum` |
| `wdid` | string (7 chars, keep as text) | Structure id; the first two digits are the water district. Joins `structures.csv`. | `wdid` |
| `permit` | string | The structure's well permit number, e.g. `37316-F`; blank for ditches, reservoirs and other non-well structures. Published as DWR publishes it, also on well rows whose name is dropped (GOVERNANCE.md "Authoritative ID numbers are published", #103). Joins the well-permits pipeline's `permit`. | `permit` |
| `division` | integer 1–7 | DWR water division. Compare priorities only within one division. | `division` |
| `water_district` | integer | DWR water district. | `waterDistrict` |
| `admin_number` | decimal | Administration number: the seniority rank. **Smaller = more senior.** See *Priority* below. | `adminNumber` |
| `order_number` | integer | Breaks ties between rights with the same admin number. | `orderNumber` |
| `priority_number` | string | The early district courts' priority number, where one exists. Historical; not used for ranking. | `priorityNumber` |
| `appropriation_date` | date `YYYY-MM-DD` | When water was first put to the decreed use, or the date of the first open act showing intent to do so. | `appropriationDate` |
| `adjudication_date` | date | When a court confirmed the right. Since 1969, December 31 of the year the application was filed. | `adjudicationDate` |
| `prior_adjudication_date` | date, nullable | The previous adjudication date. Null when there is none (DWR sends `0001-01-01`). | `priorAdjudicationDate` |
| `unit` | `cfs` \| `af` | Unit of the four amount columns. `cfs` = cubic feet per second (a rate; direct-flow rights). `af` = acre-feet (a volume; storage rights). DWR codes `C` / `A`. | `decreedUnits` |
| `net_absolute` | decimal | Net absolute amount: water already put to beneficial use. | `netAbsolute` |
| `net_conditional` | decimal | Net conditional amount: a priority held for a project not yet completed. | `netConditional` |
| `net_apex_absolute` | decimal | Absolute amount usable at an alternate point or by exchange. It duplicates water counted above; don't add it to totals. | `netApexAbsolute` |
| `net_apex_conditional` | decimal | Conditional alternate-point / exchange amount. | `netApexConditional` |
| `decreed_uses` | string of codes | Beneficial uses, one character each (`01A` = storage, irrigation, augmentation). Decode with `water_rights.schema.decode_uses`; table below (DWR's legend, also on its data dictionary page). | `decreedUses` |
| `seasonal_limitation` | boolean | True if the decreed amount varies by date. | `seasonalLimitation` |
| `associated_case_numbers` | string | Water-court case numbers associated with the right, comma-separated. | `associatedCaseNumbers` |
| `last_modified` | ISO timestamp | When DWR last changed the record. | `lastModified` |
| `source` | string | `dwr_netamount`. Joins `provenance.csv`. | — |
| `vintage` | date | Snapshot date (UTC) of the retrieval. Joins `provenance.csv`. | — |

Natural key: `(wdid, admin_number, order_number, unit)` is unique (checked on districts 2 and 6, 2026-12-09). A right decreed as both a rate and a volume is two rows, one per unit.

## `transactions.csv` — one row per decree transaction

Each court action that created or changed a right. Joins net amounts on `(wdid, admin_number, order_number)`; a priority whose net amount has been fully abandoned or transferred away has transactions but no net-amount row.

| column | type | meaning | DWR field |
|---|---|---|---|
| `transaction_id` | integer | DWR's id for the transaction. **Primary key.** | `WaterRightNum` |
| `wdid`, `permit`, `division`, `water_district` | | As above. | |
| `case_number` | string | Water-court case number of this action. | `caseNumber` |
| `case_number_url` | URL | Search link for the case in DWR's document archive (Laserfiche WebLink). | `caseNumberUrl` |
| `adjudication_type` | string of codes | Type of action, comma-separated codes as DWR sends them (e.g. `O`, `S,C`, `O,AP,AB`). Decoded in the next column; legend below. | `adjudicationType` |
| `adjudication_type_decoded` | string | The codes decoded with DWR's legend, in the same order, `; `-separated (`S,C` → `supplemental; conditional`). A code missing from the legend is kept as-is, and the audit counts it. | — (from `data/lookups/adjudication-types.csv`) |
| `adjudication_date`, `prior_adjudication_date`, `appropriation_date` | date | As above. | |
| `signature_date` | date, nullable | Date the decree was signed. | `signatureDate` |
| `admin_number`, `order_number`, `priority_number` | | As above. | |
| `rate_cfs` | decimal, nullable | Maximum annual decreed rate, **cfs**. A decree may set seasonal rates that differ. | `maxDecreedRate` |
| `volume_af` | decimal, nullable | Maximum annual decreed volumetric limit, **acre-feet**. | `totalVolumetricLimit` |
| `decreed_uses`, `seasonal_limitation` | | As above. | |
| `associated_wdid` | string | WDID of an associated structure (e.g. the other end of a transfer). | `associatedWdid` |
| `plan_type` | string code | Type of associated plan, as DWR sends it: `A`, `R`, `E`, `P` (and `0` on two rows). Decoded in the next column; legend below. | `planType` |
| `plan_type_decoded` | string, nullable | `augmenting` (`A`) or `replacing` (`R`), from HydroBase's `aug_role` legend. **Null for `E`, `P` and `0`**, which no published legend explains, and for rows with no plan. | — (from `data/lookups/plan-types.csv`) |
| `plan_wdid` | string | WDID of the associated plan (e.g. an augmentation plan). | `planWdid` |
| `last_modified`, `source` (`dwr_transaction`), `vintage` | | As above. | |

## `structures.csv` — one row per structure (WDID)

Built from the location and name fields carried on every net-amount and transaction row: net-amount rows are preferred, then the most recently modified.

| column | type | meaning | DWR field |
|---|---|---|---|
| `wdid` | string | **Primary key.** | `wdid` |
| `structure_name` | string, nullable | Name of the structure. **Null for wells** (personal-information rule, below). | `structureName` / `waterRightName` |
| `structure_type` | string | Ditch, Reservoir, Pipeline, Well, Well Field, Spring, Minimum Flow, ... | `structureType` |
| `privacy_redacted` | boolean | True for wells (or a blank type): name dropped, coordinates generalized. | — |
| `water_source` | string | Water source as named in the court case. | `waterSource` |
| `gnis_id` | string | GNIS id of the water source. | `gnisId` |
| `stream_mile` | decimal | Miles to the confluence with the next downstream source (or the state line). | `streamMile` |
| `division`, `water_district`, `county` | | Administrative units. | |
| `division_name` | string, nullable | DWR's name for `division` (`divisionName` in the shared reference table `waterdivision`, read through `co_pipeline_core.reference`, #122). Derived. | |
| `water_district_name` | string, nullable | DWR's name for `water_district` (`waterDistrictName` in `waterdistrict`; district numbers are unique statewide). Blank for a blank, `0` or unknown code. Derived. | |
| `latitude`, `longitude` | decimal degrees | Location. **Rounded to 0.01° for wells.** | `latitude`, `longitude` |
| `coord_precision_deg` | decimal, nullable | `0.01` where coordinates were generalized; null where they are as DWR published them. | — |
| `location_accuracy` | string | DWR's note on how the location was determined. | `locationAccuracy` |

## Priority: the admin number

DWR ranks every right in a division by its **administration number**. Day counts run from **December 31, 1849**:

- No previous adjudication date, or appropriation date **later** than it: `admin = days(appropriation)` (the decimal part is `.00000`).
- Appropriation date the **same as or earlier** than the previous adjudication date (the right was adjudicated after others on the stream, so it is junior to all of them): `admin = days(previous adjudication) + days(appropriation) / 100000`.

**Worked example (this pipeline's fixture, Anderson Ditch, WDID 0600501, Boulder Creek):**

| right | appropriation | previous adjudication | computation | admin number |
|---|---|---|---|---|
| `right_id` 1865365 | 1860-10-01 | none | days(1860-10-01) = 3927 | **3927.00000** |
| `right_id` 1865373 | 1904-11-04 | 1907-03-13 | appropriation is earlier, so 20890 + 20031 / 100000 | **20890.20031** |

The 1904 right is junior to every right adjudicated by March 13, 1907, including rights appropriated after 1904. `water_rights.priority.admin_number` implements the formula and the audit reports how many rows match DWR's value (100% for water districts 2 and 6 on 2026-12-09). Some rights (most exchanges, nontributary groundwater, exempt wells) are tabulated by other rules, so a mismatch is a flag to read, not an error. Background: [`docs/reference/colorado-water/01-foundations.md`](../../../docs/reference/colorado-water/01-foundations.md) §8.

## Decreed-use codes

`0` storage · `1` irrigation · `2` municipal · `3` commercial · `4` industrial · `5` recreation · `6` fishery · `7` fire · `8` domestic · `9` stock · `A` augmentation · `B` sub-basin export · `C` change of use return flow · `E` evaporative · `F` federal reserved · `G` geothermal · `H` household use only · `K` snow making · `M` minimum streamflow · `P` power generation · `Q` other · `R` recharge · `S` export from state · `T` transmountain export · `W` wildlife · `X` all beneficial uses.

## Adjudication-type codes

From DWR's own legend, the "Adjudication Type" row of the **Water Rights Transactions data dictionary** (<https://dwr.state.co.us/Tools/WaterRights/TransactionsDataDictionary/GetDataDictionary>, linked from the Transactions tool; retrieved 2026-12-09). The REST help pages carry no legend. Committed as `data/lookups/adjudication-types.csv` (code, meaning, source URL, retrieval date), written by `scripts/build_code_lookups.py`.

`A` absolute · `AB` abandoned · `AP` alternate point · `C` conditional · `CA` conditional made absolute · `EX` exchange · `O` original · `S` supplemental · `TF` transfer from · `TT` transfer to.

A transaction usually carries one adjudication kind (`O` original or `S` supplemental) plus the actions it records (`S,C,AB` = a supplemental adjudication abandoning conditional water). Every code in the statewide transaction table on 2026-12-09 is in the legend (311,291 rows; 75 distinct combinations; 5,820 rows blank). `C` means **conditional**, not "change": DWR's legend has no change-of-use code; read a change case through `case_number_url`. Transfers show up as pairs (`TF` on the structure the water leaves, `TT` on the one it moves to, in the same case and priority, linked by `associated_wdid`; see `recipes.md`).

## Plan-type codes (partly decoded)

DWR's data dictionary defines `planType` only as "Type of association plan", with no code list. No code list was found in the REST reference tables or the Transactions and Net Amounts tool pages either.

**`A` and `R`** are decoded from the State's own HydroBase software. The CDSS HydroBase Java library (OpenCDSS [`cdss-lib-dmi-hydrobase-java`](https://github.com/OpenCDSS/cdss-lib-dmi-hydrobase-java/blob/58f4336a3996c866c601193f6ec9befffbcb0dc6/src/DWR/DMI/HydroBaseDMI/HydroBase_TableModel_Transact.java#L566-L569), `HydroBase_TableModel_Transact.java`, Copyright Colorado Department of Natural Resources; read 2026-12-09) labels HydroBase's `transact.aug_role` column:

> Describes the amount as related to an augmentation plan, whereby the structure is either Augmenting (A) or Replacing (R); if applicable.

HydroBase shows `aug_role` beside the plan's water district and ID (`plan_wd`, `plan_id`; the library's report prints "Aug Role / Plan WD / Plan ID"), and those two make up the WDID the REST API serves as `planWdid`. `aug_role` is the only plan code in HydroBase's transaction table, so `planType` is read as that column. DWR has not stated this match. The data agree with it: `A` and `R` usually point at the same plan WDIDs, nearly all of them DWR structures of type *Augmentation/Replacement Plan*.

**`E`, `P` and `0`** are not in the HydroBase legend or any other source found, so they are listed with status `undecoded` and `plan_type_decoded` is null on those rows. Do not label them in published work until DWR confirms them (issue #143). Other sources checked on 2026-12-09: the CDSS HydroBase REST client library (`cdss-lib-dmi-hydrobase-rest-java`, which repeats "Type of association plan"), the StateMod plan-type documentation (model plan types, not HydroBase codes), the DWR structure pages, and a 2002 DWR printed tabulation (its legend covers structure types and uses, not plans). The CWCB *Water Rights Data Directory* (Laserfiche WebLink, CWCB doc 123932, 2008) may describe plan roles but could not be reached.

| code | meaning | status | transactions | distinct `plan_wdid`s |
|---|---|---|--:|--:|
| `A` | Augmenting | decoded (HydroBase) | 42,791 | 3,476 |
| `R` | Replacing | decoded (HydroBase) | 26,086 | 3,201 |
| `E` | — | undecoded | 675 | 26 |
| `P` | — | undecoded | 181 | 125 |
| `0` | — | undecoded | 2 | 0 |

Counts are statewide on 2026-12-09. `E` plans are a mix of *Exchange Plan* and *Augmentation/Replacement Plan* structures.

## Units

1 cfs ≈ 448.8 gallons per minute. 1 acre-foot = 43,560 ft³ ≈ 325,851 gallons. 1 cfs flowing for one day ≈ 1.983 AF; for a year ≈ 724 AF. A cfs right and an AF right cannot be added.

## Personal information (#93)

Applies [GOVERNANCE.md → Personal information in public agency records](../../../docs/governance/GOVERNANCE.md#personal-information-in-public-agency-records):

- **Fetched columns** are an explicit `fields=` list (`data/lookups/sources.yaml`). Not requested: `comments` (free text that can name people), the PLSS legal location (`section`, `q10/q40/q160`, `township`, `range`, `pm`), section-line footage, UTM, and `moreInformation`. `permit` (the well permit number) is requested and published: authoritative ID numbers are kept (#103).
- **Well names are dropped**: `structureName` / `waterRightName` is null when `structureType` is a well (Well, Well Field, Well Group: any type containing "well") or is blank. Names of every other type (ditches, reservoirs, pipelines, springs, ...) are kept.
- **Well coordinates are rounded to 0.01°** (`coord_precision_deg = 0.01`).
- The API selects columns but not rows, so the name and coordinate rules run in the fetch step **before** a page is written to `data/original/`, and no HTTP cache is kept on disk. The definitions are the shared `co_pipeline_core.personal_info` helper (#115); `tests/test_personal_info.py` enforces the rule offline. The audit reports the number of 0.01° cells holding exactly one well.

## `provenance.csv`

One row per saved response page: `source`, `vintage`, `source_url` (the exact request, with `fields=` and `pageIndex`; never a key), `retrieved_at`, `sha256` (of the saved, minimized page), `extraction_quality`, `extraction_notes`, `parser_module`, `source_license`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
