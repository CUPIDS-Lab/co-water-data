# 03 — Administration: how the system runs day to day

> **In one sentence:** When a stream cannot fill every decreed right, the most senior unsatisfied user places a **call**. The Division Engineer then **curtails** junior diversions upstream, but only those whose shutdown would actually deliver water to the senior. Juniors can keep diverting only if they **replace** what they take, through augmentation plans, substitute supply plans, or exchanges.

**Source caveat.** The DWR "Water Administration" web page could not be reached from this environment (HTTP 403; see the README's *Sources not reached*). This file relies on statute, the two DWR PDFs, a DWR administration guideline ([R5](references.md#r5)), and **live DWR REST API records** ([R4](references.md#r4)). Check it against the DWR page before teaching.

---

## 1. What "administration" means

Delivering water to users by priority is called **water rights administration**, and it is DWR's job (Beginners Guide, p. 1). The courts decide *what* rights exist. DWR's Division Engineers and water commissioners decide *who diverts today* ([02](02-institutions.md)).

The statutory core is § 37-92-502(2)(a) ([R21](references.md#r21)). Each Division Engineer **must** order a diversion stopped, in whole or in part:

1. to the extent the water "is not necessary for application to a beneficial use" (waste), and
2. to the extent the water is "required by persons entitled to use water under water rights having senior priorities." Such an order may issue only if the diversion "is causing or will cause **material injury**" to those seniors.

## 2. Calls and curtailment

### The call

A **call** is a senior right holder's demand for water it is entitled to but not receiving. The administering engineer responds by ordering diversions **junior to the calling right** to stop, in whole or in part ([R21](references.md#r21)). News reports say **"the call is on"** when such a call is in effect on a stream. Any right whose priority is *junior* to the calling right (that is, has a **larger admin number**) and that sits in the affected reach is then **out of priority**.

- **Senior / junior** are relative terms: a right is senior *to* another if it has the earlier priority (the smaller admin number) ([01](01-foundations.md) §8).
- **In priority / out of priority:** a right is "in priority" when its admin number is smaller than the calling right's, or when no call affects it.
- **"Free river"** is the common term for periods when no call affects a reach, so every right may divert what its decree allows. `[This usage is standard among DWR staff and water users but is not defined in the sources consulted here.]`
- **Posting:** a written order posted in plain sight at the diversion is legally sufficient notice and takes effect when posted ([R21](references.md#r21)).

### How the engineer decides whom to curtail: material injury

The statute lists the factors the engineer must weigh to decide whether shutting off a junior would actually help the senior ([R21](references.md#r21)):

- current and future volumes of water in the stream and its tributaries;
- distance and stream-bed type between the two diversion points;
- how fast the water moves, on the surface and underground;
- how long the available flow will probably last; and
- predictable return flow to the stream.

Each diversion is "evaluated and administered on the basis of the circumstances relating to it" and to the decrees ([R21](references.md#r21)).

### The futile call

If a curtailment order "does not cause water to become available to such senior priorities at the time and place of their need," the order "shall be rescinded" ([R21](references.md#r21), § 37-92-502(2)(a)). The legislative declaration says the same thing in general terms: no lawful diversion may be reduced "unless such reduction would increase the amount of water available to and required by" senior rights ([R9](references.md#r9), § 37-92-102(2)(d)).

*Example.* A junior ditch sits on a dry tributary 80 miles upstream of a calling senior. If the water it would leave in the stream would soak into the channel or evaporate before reaching the senior, curtailing that ditch would be a **futile call**, and the junior may keep diverting. The Colorado Supreme Court discussed these limits, together with the goal of maximizing beneficial use, in *Alamosa-La Jara Water Users Protection Ass'n v. Gould* ([R74](references.md#r74)) `[verify pin cite]`.

### What gets curtailed (and what does not)

| Structure type | Curtailed by a call? | Source |
|---|---|---|
| Junior surface diversions in the affected reach | Yes | [R21](references.md#r21) |
| Junior **tributary wells** | Yes, unless an augmentation plan or SWSP replaces their depletions | Beginners Guide, p. 1; Synopsis, p. 10 |
| **Exempt** household and livestock wells | Generally not: they are "deemed exempt from curtailment in priority" if they meet § 37-92-602 | Synopsis, p. 15; [R22](references.md#r22) |
| **Rain barrels** (≤ 110 gal) | They *may* be curtailed under § 37-92-502(2)(a) | [R31](references.md#r31), § 37-96.5-103(3) |
| Evaporation from gravel pits exposed before 1981 | Not curtailed for evaporation alone | [R21](references.md#r21), § 37-92-502(2)(b) |
| Augmentation-plan diversions | Divert out of priority **because** they replace depletions | Synopsis, p. 25 |

## 3. Staying in business when out of priority: replacement tools

Junior users and cities rely on four main tools, each with a different legal basis. Students often mix them up.

| Tool | What it does | Needs a water court decree? | Has its own priority? | Source |
|---|---|---|---|---|
| **Plan for augmentation** | A "detailed program" to increase the supply available for beneficial use. Lets a junior divert **out of priority** by replacing its depletions (e.g., releasing reservoir water or recharging groundwater) | Yes | **No**; it operates outside the priority system | [R11](references.md#r11), § 37-92-103(9); Synopsis, pp. 25–26 |
| **Substitute water supply plan (SWSP)** | A State Engineer approval to run an augmentation plan or change of water right **temporarily** | No (administrative) | No | [R18](references.md#r18), § 37-92-308; Synopsis, pp. 26–28 |
| **Exchange** | A junior upstream diverts water "otherwise bound for" a senior downstream. In return, the junior supplies the senior with an equal amount of suitable substitute water from a source above the calling right | Yes (or as part of an augmentation plan) | **Yes**; a decreed exchange gets a priority date | Synopsis, p. 26; [R62](references.md#r62); [R63](references.md#r63) |
| **Change of water right** | Changes the use, place, time, or point of diversion of an existing right | Yes | **Keeps** the original priority, with terms to prevent injury | [R11](references.md#r11), § 37-92-103(5); Synopsis, pp. 24, 26 |

### Augmentation plans: details

- **Allowed** means of augmentation include pooling, exchanges, substitute supplies, and new sources (Synopsis, p. 25).
- **Not allowed:** removing water-hungry plants (phreatophytes such as salt cedar or cottonwoods) or paving land to increase runoff. Neither counts ([R11](references.md#r11), § 37-92-103(9); Synopsis, p. 25).
- **Gravel pits** must replace evaporation from exposed groundwater, both during and after mining, under *Zigan Sand & Gravel* ([R68](references.md#r68); Synopsis, p. 25).
- In most river basins, a new non-exempt well needs an augmentation plan (Beginners Guide, p. 1).

### SWSPs: the three types

| Type (subsection of § 37-92-308) | When used | Limits / notice | Source |
|---|---|---|---|
| **"Paragraph 4" plan** (most common) | A water court case for an augmentation plan or change is **pending** | Notice to objectors in the case or the SWSP notification list; 30-day comment period | Synopsis, p. 27 |
| **"Paragraph 5" plan** | **No** court case filed; depletions will not last more than five years (e.g., water for dust control during road building) | Notice to the SWSP notification list; 35-day comments; renewable yearly up to five years | Synopsis, p. 27 |
| **Emergency (§ 37-92-308(7))** | Public health or safety emergency | Up to 91 days; no notice-list provision | Synopsis, pp. 27–28 |

The 2016 Synopsis also describes **interruptible water supply agreements** (§ 37-92-309): temporary transfers of historical consumptive use approved by the State Engineer without adjudication, "for a maximum of three years" at that time (Synopsis, p. 28; [R19](references.md#r19)). It also covers **water banks** (§§ 37-80.5-104, -104.5; Synopsis, p. 28; [R33](references.md#r33)). `[verify current IWSA term limits; § 37-92-309 has been amended since 2016]`

### Exchanges: the four elements

From *Empire Lodge Homeowners' Ass'n v. Moyer* (2002), as summarized in the Synopsis (p. 26; [R62](references.md#r62)):

1. The substitute supply must enter **above** the calling right.
2. It must be **equivalent in amount and suitable in quality** for the downstream senior.
3. There must be **available natural flow** at the upstream diversion point. The exchange "reach" must have water in it.
4. **No injury** to others.

*Picture it:* a city releases 10 AF of stored reservoir water into the river below its intake, where it satisfies a calling senior ditch. The city then diverts 10 AF of native flow at its upstream intake. On paper the river carried the same water to the senior. In practice the city moved water upstream without pumping it.

## 4. Change cases and return flows

A **change of water right** includes a change in "type, place, or time of use," point of diversion, means of diversion, or place of storage, among others ([R11](references.md#r11), § 37-92-103(5); Synopsis, p. 24). Ag-to-municipal transfers ("buy-and-dry," [06](06-contemporary-issues.md)) happen through change cases.

**Key rules:**

- **No injury.** A change is allowed only if it does not injure other vested rights, especially juniors who came to depend on the stream conditions that existed when they appropriated. The **applicant bears the burden of proof** (Synopsis, p. 24; [R66](references.md#r66)).
- **Historical use cap.** The changed right is limited "to the extent of historical, actual use" (Synopsis, p. 25, citing *Hallenbeck*, [R67](references.md#r67)). Courts quantify **historical consumptive use (HCU)**, the part of past diversions actually used up by crops through evapotranspiration, and allow only that amount to move.
- **Return-flow obligations.** Most diverted irrigation water is not consumed. It seeps back or runs off as tail water and becomes part of the supply for downstream juniors. Ditch owners must build tail ditches that return water to the stream "with as little waste as possible" (Synopsis, p. 5). When a right is changed, decrees usually require the new owner to **keep the historical pattern of return flows**, because changing it would injure juniors. The Synopsis names "return flow problems and enlarged use" as the main kinds of injury (p. 25).
- **Retained jurisdiction.** Change and augmentation decrees keep court jurisdiction open so injury can be reconsidered once the plan is operating (§ 37-92-304(6), as described in Synopsis, p. 26).
- **Simple changes.** A "simple change in a surface point of diversion" with no intervening diversion or inflow has a streamlined process (§ 37-92-305(3.5); Synopsis, p. 24).
- Changing the point of diversion is **not** abandonment and does not change priority (Synopsis, p. 25).

**Diversion vs. consumption.** A ditch diverting 100 AF may consume about 50 AF; the rest returns to the river. Students who add up diversions and call the total "water used" will overstate consumption. This is a top misconception (see [07](07-course-design-guide.md)).

## 5. Structures, measurement, and records

### Measurement duties (why diversion data exists)

- Every ditch owner must keep a **headgate** that can control flow, with locks if the Division Engineer requires them (§ 37-84-112; Synopsis, p. 6).
- Owners of ditches and reservoirs that move water between streams or deliver to a stream must install **measuring flumes or weirs**, with self-recording devices if the State Engineer requires them (§ 37-84-113; Synopsis, p. 6).
- Division Engineers **rate** flumes and weirs, and those ratings become part of the State Engineer's records (§ 37-84-114; Synopsis, p. 6).
- Reservoirs need a **gauge rod** marked to hundredths of a foot. Without one, a reservoir may be barred from storing water (§ 37-84-115; Synopsis, p. 7).
- Ditch companies must appoint a superintendent to measure water (§ 37-84-120; Synopsis, p. 7). Water commissioners collect and record field data (Synopsis, p. 4).
- All measuring devices are under the State and Division Engineers' supervision. Noncompliance can mean **losing the right to divert or store** (§ 37-84-116; Synopsis, p. 7).

### WDIDs and structures

DWR identifies each structure (ditch, reservoir, well, pipeline, spring, or administrative point) by a **WDID** (water district ID): a 7-digit code whose first two digits are the water district. Example: `0400524` = Home Supply Ditch, Water District 4, Big Thompson River ([R4](references.md#r4)). The same WDID links structures, water rights, diversion records, and calls in DWR's data.

### The tabulation: net amounts and transactions

By law, each Division Engineer keeps a **tabulation** of all decreed absolute and conditional rights in order of seniority ([R20](references.md#r20), § 37-92-401; Beginners Guide, p. 2). DWR publishes two views ([R4](references.md#r4)):

- **Transactions** (`waterrights/transaction`): one row per decree action (original adjudication, transfer, change, abandonment, and so on). Each row has its case number, adjudication type, decreed rate or volume, and admin number.
- **Net amounts** (`waterrights/netamount`): the current **net** absolute and conditional amount for each structure and priority. The net is "the total of original or supplemental water rights" **plus** transfers in, **minus** transfers out and abandonments. Conditional amounts made absolute move from the conditional column to the absolute column (Beginners Guide, p. 2).

*Example (2026-12-08):* Home Supply Ditch has 29 net-amount rows and 81 pages of transactions ([R4](references.md#r4)). A student who wants "how much water does this ditch have a right to?" should start from net amounts **and** read the `decreedUses`, `seasonalLimitation`, and `comments` fields. Many rights are limited by season or use.

### Diversion records

Water commissioners and owners report how much each structure actually diverted or stored. DWR publishes daily, monthly, and annual records broken into **water classes**: what source the water came from, its use, its type, and where it went ([R4](references.md#r4)). The class identifier string encodes this as `S:` source, `F:` from, `U:` use, `T:` type, `G:` group, `To:` destination.

*Example:* on 2025-06-01, Home Supply Ditch recorded 49.0 cfs of natural streamflow (`S:1`) for irrigation (`U:1`) under one water class, alongside other classes for other sources or uses. Records are marked `approvalStatus: "Approved"`, and these were last modified 2026-01-09. **Records publish with a lag:** the structure's period of record ended 2025-10-07 as of 2026-12-08 ([R4](references.md#r4)).

## 6. Mapping concepts to DWR data

Base URL: `https://dwr.state.co.us/Rest/GET/api/v2/` ([R4](references.md#r4)). Add `?format=json` (or csv) and filters such as `division=`, `wdid=`, `min-…`/`max-…` dates.

| Concept | Endpoint | Key fields / notes |
|---|---|---|
| Active calls | `administrativecalls/active` | `callType` (as of 2026-12-08: `CALL`, `NONCONSUMPTIVE CALL`, `AUTHORIZED DIVERSION`), `locationWdid`/`locationStructureName` (where the call is placed), `priorityWdid`/`priorityStructureName`/`priorityAdminNumber`/`priorityDate` (the calling right), `boundingWdid` (a limit on the call's reach `[verify exact meaning in DWR documentation]`), `dateTimeSet`, `dateTimeReleased`, `setComments` |
| Call history | `administrativecalls/historical` | Same fields, over time. Use for "how many days was the call on?" |
| Which calls affected a structure | `analysisservices/callanalysisbywdid`, `…/callanalysisbygnisid` | DWR's call-analysis services `[verify output semantics before teaching]` |
| Decreed rights | `waterrights/netamount`, `waterrights/transaction` | `adminNumber`, `appropriationDate`, `adjudicationDate`, `priorAdjudicationDate`, `netAbsolute`, `netConditional`, `decreedUnits` (C = cfs, A = AF), `decreedUses` |
| Structures | `structures` | `wdid`, `structureType`, `ciuCode` (current-in-use code), `porStart`/`porEnd`, location fields |
| Diversion records | `structures/divrec/divrecday`, `divrecmonth`, `divrecyear`, `waterclasses`, `stagevolume`, `comments` | `dataValue` + `measUnits`, `wcIdentifier`, `obsCode`, `approvalStatus` |
| Real-time gages and ditch telemetry | `telemetrystations/telemetrystation`, `telemetrytimeseriesraw/hour/day` | Provisional data, used for live administration |
| Historical stream gages | `surfacewater/surfacewaterstations`, `surfacewatertsday` | Used by this repo's `pipelines/streamflow` |
| Well permits | `wellpermits/wellpermit`, `wellpermitactionhistory` | see [05](05-groundwater.md) |
| Groundwater levels | `groundwater/waterlevels/wells`, `…/wellmeasurements` | see [05](05-groundwater.md) |
| Well meter readings | `meterreadings/readings` | used in metered basins such as Division 3 |
| Reference codes | `referencetables/…` (`waterdivision`, `waterdistrict`, `designatedbasin`, `managementdistrict`, `divrectypes`, `diversionnotusedcodes`, `currentinusecodes`, …) | Decode categorical fields **before** analysis |

### A live example of a call (snapshot 2026-12-08)

DWR listed **42 active calls** statewide: 14 in Division 1, 12 in Division 2, 7 in Division 3, 5 in Division 4, and 4 in Division 5 ([R4](references.md#r4)). Examples:

- **Big Thompson River.** A call set 2026-10-31 at the Home Supply Ditch headgate, by its own right with priority date 1881-02-01 (admin 11355). Comment: "affects Big Thompson u/s of Home Supply headgate."
- **Cache la Poudre River.** A call located at the Cache la Poudre Reservoir inlet canal, by the **Mason Hottel Mill Race** right with priority date 1867-04-15 (admin 6314). Only rights senior to April 1867 could divert in the affected reach.
- **Arkansas River.** A call whose priority structure is "ARKANSAS RIVER COMPACT (COLORADO-KANSAS STATE LINE)," admin 36310. That number decodes to 1949-05-31, which appears to match the date the compact took effect with congressional consent `[verify]`. This is a **compact call**: interstate delivery duties enforced through the state priority system. See [04](04-interstate-compacts.md).
- **South Platte River.** A **non-consumptive** call for 30 cfs at Littleton Boat Chute No. 9 "for fishery habitat," which affects exchanges through the chute.

These calls are a snapshot. Calls change daily; always record the query timestamp (`ResultDateTime`).

## 7. Data cautions for students and pipeline builders

1. **Admin numbers are rankings, not IDs.** Compare them only within the same stream system. Recompute and check them as in [01](01-foundations.md) §8.
2. **Decreed ≠ diverted ≠ consumed.** Net amounts are paper rights. Diversion records show what came through the headgate. Consumptive use is smaller still (§4 above).
3. **Units vary.** `decreedUnits` C (cfs) vs A (AF); diversion records in CFS (daily mean) or AF; reservoirs in AF.
4. **Provisional vs approved.** Telemetry is provisional. Diversion records are reviewed and approved with a lag of months.
5. **Access limits.** The repo's climate-stations pipeline notes that a CDSS API key is effectively required since 2025-12-10. The streamflow pipeline documents CDSS 403 throttling. Read `pipelines/*/AGENTS.md` before bulk pulls.

---

**See next:** [04 — Interstate compacts](04-interstate-compacts.md)
