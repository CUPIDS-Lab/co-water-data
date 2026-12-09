# 07 — Course design guide (INFO 4871/5871, Spring 2027)

> **Purpose:** turn files 01–06 into a 15-week course. Students retrieve Colorado water data, learn the law and institutions that produce it, and **reproduce Colorado water news stories**. Each topic below is mapped to (a) a proposed week, (b) the repo dataset or DWR REST endpoint that illustrates it, (c) one or two assignment ideas, and (d) common student misconceptions. A handout-ready cheat sheet is at the end.

**Data sources referenced**

- **Built repo pipelines:** `pipelines/streamflow` (USGS NWIS + DWR/CDSS surface water), `pipelines/reservoir-storage` (DWR/CDSS + Reclamation RISE), `pipelines/snowpack` (NRCS SNOTEL + snow courses), `pipelines/climate-stations` (DWR/CDSS climate).
- **Planned:** water rights, administrative calls, structures and diversion records, groundwater levels, well permits.
- **DWR REST base:** `https://dwr.state.co.us/Rest/GET/api/v2/` ([R4](references.md#r4)).

**Before the term:**

1. Get a CDSS API key for the class. The climate-stations pipeline notes that a key is effectively required as of 2025-12-10, and the streamflow pipeline documents CDSS 403 throttling.
2. Read each pipeline's `AGENTS.md`.
3. Do **not** present `pipelines/reservoir-storage/data/processed` as publish-ready until issue #38 (reconciliation) is closed (repo `AGENTS.md`).
4. Re-verify every "as of" item in files 04 and 06.

---

## 1. Unit map

| Wk | Topic (dossier file) | Data / endpoint | Assignment ideas | Common misconceptions |
|---|---|---|---|---|
| 1 | **Why water data? Water years and units** ([01](01-foundations.md) §10) | `pipelines/streamflow` (daily cfs); `pipelines/snowpack` | Plot the WY2026 hydrograph at a Front Range gage against its period-of-record median; convert cfs-days to AF | "cfs" is a volume; the water year starts January 1 (it starts **Oct 1**) |
| 2 | **Snow to runoff** ([06](06-contemporary-issues.md) §1, §8) | `pipelines/snowpack` (April 1 SWE, peak SWE date); `pipelines/streamflow` (April–July volume) | **Reproduce a story:** "2026 snowpack was a record low" vs. "lowest since 1987." Which is true, for which basins, at which stations? ([R57](references.md#r57)) | A statewide "% of median" equals what any single basin experiences; SNOTEL and snow courses measure the same sites (they do not; see the snowpack pipeline's `AGENTS.md`) |
| 3 | **Prior appropriation and priority** ([01](01-foundations.md)) | `waterrights/netamount` (`appropriationDate`, `adjudicationDate`, `priorAdjudicationDate`, `adminNumber`) | Recompute `adminNumber` for 50 rights in one water district and explain every mismatch; rank the five most senior rights on a river | Older appropriation date always means more senior (the **postponement doctrine** says otherwise); the water belongs to the right holder (it is public; the *use* is owned) |
| 4 | **Institutions and the water court** ([02](02-institutions.md)) | Water court **resumes** (monthly PDFs, Colorado Judicial Branch [R90](references.md#r90)); `waterrights/transaction` (case numbers) | **Data liberation:** extract one month's resume into a table (case no., applicant, type of application, source, county); count applications by type | DWR decides who owns water rights (courts decree, DWR administers); the "Water Conservation Board" enforces calls (DWR does) |
| 5 | **Calls and curtailment** ([03](03-administration.md) §2) | `administrativecalls/active`, `administrativecalls/historical` | **Explain a call** (template §3) for a live call; compute days per year the call was on at one location, 2000–2026 | A call shuts off *everyone*; whoever is upstream wins; a call means the river is dry |
| 6 | **Structures and diversion records** ([03](03-administration.md) §5) | `structures`, `structures/divrec/divrecday`, `waterclasses`, `referencetables/*` | Build a season-long diversion profile for one ditch and compare it to its decreed rate and to the call record | Decreed = diverted = consumed; summing all water classes gives the total (classes can overlap; check the `divrectypes` reference table first `[verify]`) |
| 7 | **Reservoirs, storage, exchanges** ([03](03-administration.md) §3) | `pipelines/reservoir-storage`; `structures/divrec/stagevolume` | Explain the storage season for a Front Range reservoir; diagram an exchange from decree language | Reservoirs "make" water; an exchange moves water physically upstream |
| 8 | **Augmentation, SWSPs, change cases, buy-and-dry** ([03](03-administration.md) §3–4; [06](06-contemporary-issues.md) §3) | `waterrights/transaction` (changes, abandonments); news archives | **Reproduce a story:** Crowley County / Aurora ag-to-urban transfers ([R85](references.md#r85)). Trace the rights through transactions; estimate acres dried | Selling a water right sells the whole diversion (only historical consumptive use moves); augmentation means adding new water to the river |
| 9 | **Groundwater I: categories, Denver Basin, exempt wells** ([05](05-groundwater.md) §1–5, §7) | `wellpermits/wellpermit`, `wellpermitactionhistory` | Map exempt-well permits issued per year in a fast-growing county; relate them to the 35-acre presumption | "Not-nontributary" means tributary; any landowner can drill any well; exempt wells need no permit |
| 10 | **Groundwater II: San Luis Valley, designated basins** ([05](05-groundwater.md) §4, §6) | `groundwater/waterlevels/wells`, `…/wellmeasurements`; `meterreadings/readings` | **Reproduce a story:** "San Luis Valley aquifer hits record low" ([R92](references.md#r92)). Which wells, what baseline, what trend? | Groundwater and surface water are legally separate everywhere; designated basins promise stable water levels (they expressly do not) |
| 11 | **Interstate compacts on the eastern rivers** ([04](04-interstate-compacts.md) §5–8) | `administrativecalls/historical` (the Arkansas compact call); state-line gages via `pipelines/streamflow` | **Explain a call:** the Arkansas River compact call ([03](03-administration.md) §6). How often was the South Platte below 120 cfs at the state line in irrigation season? | Compacts split water 50/50; Colorado "owes" a fixed amount every year (most are formula- or condition-based) |
| 12 | **The Colorado River** ([04](04-interstate-compacts.md) §3–4) | `pipelines/reservoir-storage` (RISE: Powell, Mead, Blue Mesa); `pipelines/streamflow` (Colorado River at Lees Ferry) | Reconstruct the 10-year Lee Ferry flow and compare it to 75 MAF; chart Powell against the 3,540 / 3,510 ft guideline thresholds and the ~3,490 ft power pool | Colorado's share is 51.75% of the river (it is 51.75% of the **Upper Basin's** consumptive use after obligations); the compact guarantees the Lower Basin 7.5 MAF (contested framing) |
| 13 | **Climate and aridification** ([06](06-contemporary-issues.md) §8) | `pipelines/climate-stations`; `pipelines/snowpack`; `pipelines/streamflow` | Runoff efficiency (April–July flow ÷ April 1 SWE) over time; discuss the competing studies ([R87](references.md#r87)–[R89](references.md#r89)) | One graph proves attribution; scientists disagree about *whether* warming matters (they disagree about *how much*) |
| 14 | **Instream flows, tribes, justice** ([06](06-contemporary-issues.md) §4, §7) | `waterrights/netamount` (CWCB-held ISF rights, located by owner or name); non-consumptive calls in `administrativecalls` | Map ISF segments in one basin and their priority dates; discuss the Shoshone case and the Ute settlement (with CARE principles) | ISF rights are senior or top priority (most are junior); tribal water is "just another user" (reserved rights and federal trust duties differ) |
| 15 | **Final projects** | Any of the above | Students present a reproduced story with a methods appendix and a data-provenance log (`run_id`, query timestamps) | — |

Weeks 3 and 5 are prerequisites for most assignments. If you need to compress the schedule, merge weeks 9–10 and weeks 13–14.

## 2. "Reproduce a story" assignment template

1. **Pick a story.** It must contain a checkable quantitative claim (e.g., "lowest since 1987," "the call has been on for 60 days," "the county lost 90% of its irrigated land").
2. **Identify the claim's data lineage.** Which agency, which station/structure/right, which period, which statistic (mean, median, percent of median, peak)?
3. **Retrieve the data** with a repo pipeline or a documented API query. Save the raw response unchanged (the repo's "raw is immutable" rule) and record the query URL and timestamp.
4. **Recompute the statistic.** Write down every choice you made: baseline period, missing-data handling, units.
5. **Verdict:** *reproduced*, *reproduced with caveats*, or *not reproduced*, with the most likely reason for any gap.
6. **Law/institution paragraph.** Which rule or institution (files 01–05) explains why the number matters?
7. **Do not republish article text.** Quote under 25 words with attribution, link the archived URL, and follow the repo's fair-use posture (`AGENTS.md`).

**Graduate (5871) extension:** turn the reproduction into a reusable notebook that a newsroom could re-run next season.

## 3. "Explain a call" assignment template

Given one row from `administrativecalls/active` or `…/historical`:

1. **Decode the row.** Calling structure and right (`priorityStructureName`, `priorityDate`, `priorityAdminNumber`), location (`locationStructureName`), dates set and released, `callType`, comments.
2. **Decode the admin number.** Convert it back to a date (days since 1849-12-31) and explain whether it reflects the appropriation date or a later adjudication ([01](01-foundations.md) §8).
3. **Find who is out of priority.** List three upstream structures with junior rights. Show their admin numbers and whether their diversion records drop after the call is set.
4. **Find who is *not* curtailed and why.** Possible reasons: senior rights, exempt wells, augmentation plans, exchanges, a futile-call determination, or a location outside the affected reach.
5. **Connect to supply.** Plot streamflow at the nearest gage and the snowpack upstream over the call period.
6. **Write a 300-word explainer for a general audience.** Define every term the first time you use it.

## 4. Misconceptions to address explicitly

| Misconception | Correction | Where |
|---|---|---|
| "Colorado owns its water and can use it all" | Colorado's use is limited by 9 compacts, 2 decrees, and 2 treaties | [04](04-interstate-compacts.md) |
| "Senior means oldest appropriation date" | Seniority is by **admin number**, which reflects the adjudication round first (postponement) | [01](01-foundations.md) §8 |
| "A call is a phone call / a complaint" | A call is a formal demand by a senior right that triggers curtailment orders | [03](03-administration.md) §2 |
| "Use it or lose it" (literally) | Abandonment needs **intent**; but non-use does shrink transferable historical use | [01](01-foundations.md) §7 |
| "Farmers waste water through return flows" | Return flows are someone else's supply; changing them can injure juniors | [03](03-administration.md) §4 |
| "Rain barrels are illegal in Colorado" | Legal since 2016, within limits (2 barrels, 110 gal, outdoor use) | [06](06-contemporary-issues.md) §5 |
| "Groundwater is separate from rivers" | Tributary groundwater *is* river water legally and physically | [05](05-groundwater.md) §3 |
| "The data is the truth" | Decreed ≠ diverted ≠ consumed; provisional ≠ approved; snapshots change | [03](03-administration.md) §7 |
| "An official summary is authoritative" | Even the 2025 Legislative Council memo contains errors; read the compact text | [04](04-interstate-compacts.md) §2 |

---

## 5. Handout: one-page cheat sheet

> **Colorado water in one page** (INFO 4871/5871). Sources and details: `docs/reference/colorado-water/`.

**The rule.** Water in natural streams is **public**. A **water right** is a property right to *use* a set amount, in **priority**: "first in time, first in right" (Colo. Const. art. XVI §§ 5–6). Rights are created by **diversion + beneficial use** and confirmed by a **water court decree**.

**The players.** **Water courts** decree rights (7 divisions). The **State Engineer / DWR** administers them: Division Engineers, **78 water districts**, water commissioners. The **CWCB** plans, holds **instream flows**, and runs the Water Plan. The **Ground Water Commission** governs the **8 designated basins**.

**The call.** When a senior right is short, it places a **call**. Upstream **juniors** (larger admin numbers) are **curtailed**, unless curtailment would not deliver water to the senior in time (**futile call**) or they **replace** their depletions (**augmentation plan**, **SWSP**, **exchange**).

**Admin number** (smaller = more senior), with days counted from **Dec 31, 1849**:

- If appropriation date > previous adjudication date: `admin = days(appropriation)`
- Otherwise: `admin = days(prev. adjudication) + days(appropriation)/100000`

*Worked example (Barnes Ditch, DWR record):* appropriated **1969-06-02**, application filed in **1987**, so the previous adjudication date is **1986-12-31**.
days(1986-12-31) = 50038; days(1969-06-02) = 43617 → **admin = 50038.43617**.
This right is junior to **every** right adjudicated through 1986, including rights appropriated after 1969.

**Units.** 1 cfs for 1 day ≈ **1.98 AF**. 1 cfs for 1 year ≈ **724 AF**. 1 AF ≈ 325,851 gal. Water year = **Oct 1–Sep 30**.

**Kinds of water.** Surface · **tributary** groundwater (same priority system) · **designated** (Ground Water Commission) · **nontributary** / **not-nontributary** (Denver Basin; tied to land ownership; 100-year life).

**Key numbers (as of 2026-12-09; re-check).** 9 compacts + 2 decrees. Colorado = **51.75%** of Upper Basin use. Upper Division owes **75 MAF / 10 yrs** at Lee Ferry. 2027–28: Lower Basin cut **1.25 MAF/yr**. Powell low **3,516.62 ft** (Sep 15, 2026).

**DWR API.** `https://dwr.state.co.us/Rest/GET/api/v2/` → `administrativecalls/active` · `waterrights/netamount` · `waterrights/transaction` · `structures` · `structures/divrec/divrecday` · `wellpermits/wellpermit` · `groundwater/waterlevels/wells`. Always log the query URL and `ResultDateTime`.

**Look up terms in:** [`docs/reference/GLOSSARY.md`](../GLOSSARY.md) (agencies, units) and [`08-glossary-addendum.md`](08-glossary-addendum.md) (water law: appropriation, adjudication, call, augmentation, SWSP, ISF, compact call, …).
