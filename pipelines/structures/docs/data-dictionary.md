# Data dictionary — structures

One CSV per table in `data/processed/`. Text is UTF-8; blank = missing. Column names are DWR's own (REST API v2), with three renames: `latdecdeg`/`longdecdeg` → `latitude`/`longitude`, and `waterclassNum` (water-class endpoint) → `waterClassNum` (the record endpoints' spelling). Identifiers (`wdid`, `gnisId`, `fromWdid`, `toWdid`, `groupWdid`, `abbrev`) are text with leading zeros; read them as strings. `clean.read_table(name)` reads a table back with these types.

## The water class (read this first)

A **diversion record** is a volume (or a daily rate) attached to a **water class**. A water class is DWR's coded answer to "which water, from where, for what, under what operation", written in the `wcIdentifier` as `WDID S:<source> F:<from> U:<use> T:<type> G:<group> To:<to>`:

| part | column(s) | meaning | example |
|---|---|---|---|
| WDID | `wdid` | The structure where the water was diverted (or released, or stored) | `0604655` Moffat Tunnel |
| ACT | `wdidAcctId` (the suffix `.nnn` on the WDID) | An account at that structure | `0404634.002` → `2` |
| S — SOURCE | `sourceCode`, `sourceDescr` | Where the water came from | `1` Natural Stream flow · `2` Reservoir Storage · `4` Transbasin Water · `8` Re-usable Water |
| F — FROM | `fromWdid`, `fromWdidAcctId` | The "enabling" structure for more complex diversions (the reservoir released from, the right exchanged from) | `F:5104655` |
| U — USE | `useCode`, `useDescr` | How the water was used | `1` Irrigation · `2` Municipal · `4` Industrial · `Q` Quantification of amount |
| T — TYPE | `typeCode`, `typeDescr` | The administrative operation | `0` Administrative Record Only · `1` Exchange · `3` Carrier · `4` Alternate Point of Diversion · `7` Released to River |
| G — GROUP | `groupWdid` | A group or authorizing agent (for example the ditch system or plan the diversion is accounted to) | |
| TO | `toWdid`, `toWdidAcctId` | The structure a release is delivered to | |

Besides these coded classes each structure has **total** classes: `<wdid> Total (Diversion)` (class number `1` + WDID, `divrectype` DivTotal), `Total (Release)` (`2` + WDID, RelTotal) and a comment class (`3` + WDID, DivComment). The total is what most stories want ("how much did the tunnel bring over"); the coded classes say whose water it was and what it was for. `water_class_codes.csv` lists every source, use and type code the pulled classes use, with DWR's description. **Join classes to records on `(wdid, waterClassNum)`**: the identifier text differs between endpoints (`Total (Diversions)` vs `Total (Diversion)`).

## `structures` (from `structures`)

| column | type | meaning |
|---|---|---|
| `wdid` | text (7 digits) | Water District Identifier: district (2 digits) + structure number. Primary key. |
| `structureName` | text | Structure name. **Blank on well rows** (#93). |
| `associatedAkas` | text | Alternate names and station abbreviations (`ADANETCO, ADATUNCO, …`). **Blank on well rows.** |
| `structureType` | text | DITCH, RESERVOIR, WELL, PIPELINE, SPRING, OTHER, AUGMENTATION/REPLACEMENT PLAN, … (DWR upper case) |
| `ciuCode`, `ciuCodeLong` | text | "Currently in use" status and its meaning (from `dwr-reference` `currentinusecodes`): `A` active with contemporary diversion records, `H` historical, `U` active without maintained records, `C` conditional, … |
| `is_conveyance` | bool | The WDID is in the conveyance seed (`data/lookups/conveyances.csv`) |
| `waterSource`, `gnisId`, `streamMile` | text, text, number | Water source named in the decree, its GNIS id, and miles to the confluence downstream |
| `division`, `divisionName` | int, text | Water division and its name (`dwr-reference` `waterdivision`) |
| `waterDistrict`, `waterDistrictName` | int, text | Water district and its name (`dwr-reference` `waterdistrict`) |
| `subdistrict` | text | User association the structure belongs to |
| `county`, `designatedBasinName`, `managementDistrictName` | text | Administrative units |
| `latitude`, `longitude` | number | Decimal degrees. **Rounded to 0.01° on well rows.** |
| `coord_precision_deg` | number | `0.01` on well rows (generalized); blank = as published by DWR |
| `utmX`, `utmY` | number | UTM zone 13, NAD83. **Blank on well rows.** |
| `locationAccuracy` | text | How the location was determined (GPS, Digitized, Spotted from quarters, …) |
| `associatedCaseNumbers`, `associatedPermits`, `associatedMeters` | text | Water-court case numbers, well-permit numbers and meter ids tied to the WDID (identifiers; no names) |
| `porStart`, `porEnd` | date | First and last date of the diversion-record period of record |
| `modified` | datetime | Last change in DWR's database |

Not requested at all (#93): `associatedContacts`, the PLSS legal location (`pm`, `township`, `range`, `section`, `q10`/`q40`/`q160`) and the section-line footage (`coordsns`/`coordsew` and directions).

## `water_classes` (from `structures/divrec/waterclasses`)

| column | type | meaning |
|---|---|---|
| `wdid`, `waterClassNum` | text, int | Key |
| `wdidAcctId` | int | The account at `wdid` that the class belongs to: the `.nnn` suffix of the WDID in `wcIdentifier` (`0404634.002 S:4 ...` → `2`). Blank on classes not tied to an account (most classes, and the total and comment classes). Requested since 2026-12-09 (#181); on Adams Tunnel (0404634) 21 of its 81 classes carry one (accounts 1, 2 and 4). |
| `wcIdentifier` | text | The coded identifier (above) |
| `divrectype` | text | WaterClass · DivTotal · RelTotal · DivComment · RelComment · StageVolume (`dwr-reference` `divrectypes`) |
| `sourceCode`/`sourceDescr`, `useCode`/`useDescr`, `typeCode`/`typeDescr` | text | The S, U and T parts. Where DWR returns one class twice with two descriptions for a code, both are kept, joined with ` \| `. |
| `fromWdid`, `fromWdidAcctId`, `groupWdid`, `toWdid`, `toWdidAcctId` | text / int | The F, G and To parts (WDIDs; join to `structures` for names) |
| `availableTimesteps` | text | Which record intervals exist (`Day,Month,Year`) |
| `porStart`, `porEnd` | date | The class's period of record |
| `ciuCode`, `structureType`, `division`, `waterDistrict` | | As in `structures` |
| `modified` | datetime | Last change |

## `water_class_codes` (derived)

| column | meaning |
|---|---|
| `part` | `source`, `use` or `type` |
| `code`, `description` | The code and DWR's description |
| `water_classes` | How many pulled classes use it |

## `diversions_annual`, `diversions_monthly`, `diversions_daily`

| column | type | meaning |
|---|---|---|
| `wdid`, `waterClassNum`, `wcIdentifier` | | The class (join to `water_classes` on `wdid, waterClassNum`) |
| `measInterval` | text | How the value was recorded: `Daily` (summed from daily records) or `Monthly`. Part of the annual and monthly key: a period can have one row of each; its total is their sum. |
| `measCount` | int | Number of records behind the value (annual and monthly only) |
| `dataMeasDate` | text | `YYYY` (annual, DWR's record year), `YYYY-MM` (monthly) or `YYYY-MM-DD` (daily) |
| `dataValue` | number | Acre-feet (annual, monthly) or cubic feet per second (daily) |
| `measUnits` | text | `ACFT` or `CFS` |
| `obsCode`, `obsCodeLong` | text | Observation code and its meaning **in the record's year** (`dwr-reference` `divrecobservationcodes`, keyed on code + start year); blank when the code is undefined (lower-case `k`, `c` in old records) |
| `approvalStatus` | text | `Approved` or `Provisional` (not yet reviewed by the water commissioner) |
| `modified` | datetime | Last change |

## `telemetry_discharge_daily` (from `telemetrystations/telemetrytimeseriesday`, `DISCHRG`)

`abbrev` (station), `wdid` (from the seed), `parameter`, `measDate`, `measValue` (daily mean, cfs), `measUnit`, `flagA`/`flagB` (decode with `dwr-reference` `stationflags`), `measCount` (readings in the day), `modified`. Pulled only for the cross-check (keyed runs).

## `conveyance_crosscheck` (derived)

| column | meaning |
|---|---|
| `wdid`, `abbrev`, `month` | Structure, station, `YYYY-MM` |
| `divrec_af` | Monthly total-diversion record (sum over `measInterval`), acre-feet |
| `telemetry_af` | Sum of the month's daily mean discharge × 1.9835, acre-feet |
| `telemetry_days`, `days_in_month`, `complete_month` | Days with a telemetry value; whether every day had one |
| `diff_af`, `diff_pct` | Telemetry minus record, and as a percent of the record |

## The conveyance seed: `data/lookups/conveyances.csv`

Built by `scripts/build_conveyance_seed.py` from `telemetrystations/telemetrystation` (one call): every station with `stationType` = `Diversion Structure`, one row per (WDID, station); a station listing two WDIDs (`0304603, 4704603`) gets two rows. Columns: `wdid`, `abbrev`, `stationName` (blank for well-type stations), `structureType` (the telemetry network's own type: Ditch, Other, Pipeline, Pump, …), `dataSourceAbbrev` (DWR, NWSDR, NCSDR, LPWCD, NWBOR, BOR, AURO, DWB, COSP, …), `division`, `waterDistrict` (the **station's** district: for 24 of 674 rows it differs from the WDID's first two digits, a gage below the headgate or across a district line), `county`, `waterSource`, `usgsStationId`, `stationPorStart`. `data/lookups/manifest.csv` records the request, retrieval time and checksums; a test fails if the CSV is edited by hand.

## `provenance.csv`

The shared per-extract columns (`co_pipeline_core.provenance`), one row per saved page: `source` = `<endpoint>/<request>`, `vintage` = the page number. `data/original/manifest.json` adds each page's rows, bytes and the exact `fields=` list.

## State of Colorado data disclaimer

The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require this disclaimer, verbatim, on anything that redistributes the data:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
