# Colorado water management: a reference dossier

**Status:** first draft, compiled 2026-12-09. Time-sensitive facts carry an "as of" date and a source. Items still marked `[verify]` or `[unverified]` are listed under [Open items](#open-items) below.

## What this is

A short, sourced reference on how water is owned, allocated, and administered in Colorado. It covers the legal basics (prior appropriation), the agencies and courts, day-to-day administration (calls, priorities, augmentation), interstate compacts, groundwater, and current issues. Every legal or policy claim cites an entry in [`references.md`](references.md), using IDs such as [R1](references.md#r1).

It is **not legal advice** and not a textbook. Its two primary inputs are DWR publications written for water commissioners and the public:

- the *Synopsis of Colorado Water Law*, revised 2016 edition ([R1](references.md#r1)), and
- the *Beginners Guide to Colorado Water Rights*, July 2020 ([R2](references.md#r2)).

Both are older than this dossier. Where later statutes, data, or events change the picture, the text says so (see [Where the PDFs are out of date](#where-the-pdfs-are-out-of-date)).

## Who it is for

- **Instructors and TAs** designing INFO 4871/5871 (Spring 2027). In this course students pull Colorado water data (streamflow, reservoir storage, snowpack, climate, and later DWR water rights, administrative calls, and diversion records) and reproduce Colorado water news stories.
- **Students** who need a plain-language reference while they work with the data. Terms are defined at first use and collected in [`08-glossary-addendum.md`](08-glossary-addendum.md), which extends the project's [`GLOSSARY.md`](../GLOSSARY.md).
- **Contributors to `co-water-data`** who are building the planned water-rights, call, and diversion-record pipelines. They need to know what the fields mean in law. Example: an *administration number* is a priority encoding, not an ID.

## How to use it for course design

1. Start with [`07-course-design-guide.md`](07-course-design-guide.md). It maps each topic to a proposed week, the matching repo dataset or DWR REST endpoint, assignment ideas, and common misconceptions. It ends with a one-page cheat sheet you can hand out.
2. Use files 01–06 as lecture background. Each one stays on a single topic and is meant to be read in 15–30 minutes.
3. To build an assignment, follow the citations back to the primary source (statute, case, compact, DWR record) and have students do the same. The course's core skill is checking a claim against primary data, which is the same habit the repo applies to its own data (see the repo's `AGENTS.md`).
4. Before each term, re-check everything marked "as of." Colorado River operations, drought status, and pending litigation change every few months.

## Files

| File | What it covers |
|---|---|
| [`01-foundations.md`](01-foundations.md) | Prior appropriation, beneficial use, the Colorado Doctrine, the constitution, kinds of water, conditional and absolute rights, abandonment, and priority / administration-number math |
| [`02-institutions.md`](02-institutions.md) | Who does what: DWR and the State Engineer, divisions, districts, commissioners, water courts, CWCB, the Ground Water Commission, water districts and providers, federal agencies |
| [`03-administration.md`](03-administration.md) | Calls, curtailment, futile call, augmentation, SWSPs, exchanges, change cases, return flows, structures and WDIDs, measurement, and how each maps to DWR data |
| [`04-interstate-compacts.md`](04-interstate-compacts.md) | The nine compacts and two equitable-apportionment decrees; the Colorado River (with post-2026 status as of December 2026), Rio Grande, South Platte, Arkansas, and Republican rivers |
| [`05-groundwater.md`](05-groundwater.md) | Groundwater categories, the Denver Basin, designated basins, the San Luis Valley subdistricts and RGDSS, well permits, exempt wells |
| [`06-contemporary-issues.md`](06-contemporary-issues.md) | Drought and shortage, Lake Powell and Lake Mead, buy-and-dry, instream flows, rain barrels, anti-speculation, environmental justice and tribal water rights, aridification |
| [`07-course-design-guide.md`](07-course-design-guide.md) | Topic → unit → dataset/endpoint → assignments → misconceptions, plus the handout cheat sheet |
| [`08-glossary-addendum.md`](08-glossary-addendum.md) | Water-law terms that are missing from [`GLOSSARY.md`](../GLOSSARY.md) |
| [`references.md`](references.md) | Full bibliography with stable anchors (`#r1`, `#r2`, …) |

## Citation conventions used in these files

- `[R12](references.md#r12)` points to a bibliography entry.
- **Synopsis page numbers** are the printed page numbers at the foot of each page ("- 1 -" through "- 35 -"). They are not PDF page numbers. Printed p. 1 is PDF p. 6, so PDF page = printed page + 5. The front matter (preface, purpose, contents) is pp. i–iv. Example: "Synopsis, p. 22" means [R1](references.md#r1), printed page 22.
- **Beginners Guide** pages are 1 and 2 of 2.
- **C.R.S.** means the Colorado Revised Statutes. Section text was read from the 2024 C.R.S. as mirrored by colorado.public.law (see [R8](references.md#r8)). The official version is published by the Colorado General Assembly.
- **DWR data observations** ("as of 2026-12-08") come from live queries to the DWR REST API ([R4](references.md#r4)). They are snapshots. Re-query before you quote them.

## Sources not reached

- **DWR "Water Administration" page** (`https://dwr.colorado.gov/services/water-administration`) and its linked DWR pages: **not reached.** Requests from this environment got HTTP 403 (a CloudFront "Request blocked" page) with both `curl` and WebFetch on 2026-12-09. The same thing happened for `https://dwr.colorado.gov/` and `https://cwcb.colorado.gov/`. An archived copy was not used. This dossier **does not describe what that page says**. File 03 relies instead on the statutes, the two PDFs, the DWR Division One administration-number guideline ([R5](references.md#r5)), and live DWR REST API records ([R4](references.md#r4)). DWR's *Beginners Guide to Water Administration* (2020) and *Beginners Guide to Augmentation Plans for Wells* (2020), both cited in the Beginners Guide (p. 2), sit on the same blocked host and were not consulted.
- **`usbr.gov`** returned empty replies to `curl`. Reclamation facts come from the Interior Department press release ([R53](references.md#r53)), the document URLs listed in [R54](references.md#r54), and news reports of Reclamation data ([R55](references.md#r55)).
- **Water Education Colorado Citizen's Guides** (recommended in Beginners Guide, p. 2) were not consulted.

**Action for instructors:** open the DWR water-administration page in a browser before the term and check file 03 against it. Note anything that conflicts in the decision log.

## Where the PDFs are out of date

As of 2026-12-09, these points in the source PDFs conflict with current law, data, or practice:

| PDF says | Current status | Source |
|---|---|---|
| (Task brief) the Synopsis runs about 62 pages | The supplied PDF has **40 pages**: front matter i–iv plus printed pp. 1–35 | file inspection |
| DWR website `www.water.state.co.us`; Ask DWR at `www.colorado.gov/water` | DWR now publishes at `dwr.colorado.gov` (blocked here); its data API is at `dwr.state.co.us` | [R4](references.md#r4) |
| "Water Rights Administration and Determination Act of 1969" (Synopsis, p. 8) | The official short title is the **Water Right Determination and Administration Act of 1969** | [R8](references.md#r8) |
| Diligence statute cited as "section 37-90-301" (Synopsis, p. 23) | Typo for **§ 37-92-301**; the six-year rule is in § 37-92-301(4)(a)(I) | [R15](references.md#r15) |
| Abandonment defined by intent plus non-use (Synopsis, p. 29) | Still correct, but § 37-92-103(2) now also **tolls** (pauses) non-use during approved conservation programs and federal land-conservation enrollment | [R11](references.md#r11) |
| "13 local ground water management districts" (Synopsis, p. 11) | DWR's reference table lists **14** named management districts, plus an "UNKNOWN" code, as of 2026-12-08. The difference may be a newer district or a coding artifact `[verify]` | [R4](references.md#r4) |
| Colorado gets "less than 15 inches of rainfall per year on average" (Synopsis, p. 1) | Statewide averages are usually given as higher (roughly 17 in.). Treat the 15-inch figure as approximate `[verify]` | — |
| Rain-barrel guidance points to the "Colorado Department of Public Health and Safety" (Synopsis, p. 17) | The agency is the Colorado Department of Public Health and **Environment** | — |
| The *City of Colorado Springs v. Yust* citation gives 1951 (Synopsis, p. 24) | Reporter volume 249 P.2d points to 1952 `[verify]` | [R66](references.md#r66) |

The PDFs are reliable on core doctrine, which these files cite heavily. The table covers names, numbers, and URLs that have moved since publication.

## Open items

Every `[verify]` / `[unverified]` tag in the dossier, by file. Resolve these before the term, or teach them as open questions.

- **02:** water-court appeals going directly to the Colorado Supreme Court (C.A.R. 1(a)(2)); the 13 vs. 14 management-district count; federal land-agency water rights (not covered in the sources).
- **03:** the pin cite for *Alamosa-La Jara v. Gould*; current interruptible water supply agreement terms (§ 37-92-309 has been amended since 2016); the meaning of `boundingWdid` and of the call-analysis services; the 1949-05-31 compact-call date; "free river" (common usage, not defined in the sources).
- **04:** the older "three decrees" count; the Animas-La Plata compact year (1968 vs. 1969); whether any Upper Basin curtailment has been imposed; the Final EIS date (reported as July 31, 2026); the 3,490 ft minimum power pool; the Division 3 curtailment-percentage practice; Colorado's role in *Texas v. New Mexico*; Perkins County Canal status; reporter citations for *Kansas v. Colorado* (2001/2004/2009); the year of the $4 million Republican River payment; the South Fork retirement deadline (2027 vs. 2029/2030); the 1922 *Wyoming v. Colorado* citation.
- **05:** the *Simpson v. Bijou* holding summary and the South Platte well-curtailment history; SB 85-5 as the Denver Basin bill number; the Denver Basin / Statewide Nontributary rule CCR numbers; the year Division 3 metering started; which decree called RGDSS "valid but imperfect"; whether the Division 3 court has ruled on the Subdistrict No. 1 plan.
- **06:** 2026 snowpack, record low vs. lowest since 1987 (a planned student exercise); whether the 2026 revegetation bill passed; the anti-speculation work group's basis and report date; Ute Mountain Ute / Dolores Project water; the status of federal Indian water settlement bills; the Shoshone water-court case (25CW3177).
- **07:** water-class overlap (check `divrectypes`).
- **references.md:** entries marked "via search excerpt" were not read in full ([R48](references.md#r48), [R49](references.md#r49), [R52](references.md#r52), [R54](references.md#r54), [R56](references.md#r56), [R57](references.md#r57) in part, [R76](references.md#r76), [R79](references.md#r79), [R81](references.md#r81), [R84](references.md#r84), [R86](references.md#r86)), and several reporter citations are flagged.
- **README table above:** average precipitation; the *Yust* year.

## How to cite this dossier

> CUPIDS Lab. *Colorado Water Management: A Reference Dossier* (draft of 2026-12-09). `co-water-data` repository, `docs/reference/colorado-water/`. https://github.com/CUPIDS-Lab/co-water-data

When you rely on a specific fact, cite the **primary source** in [`references.md`](references.md), not this dossier. Quote the PDFs sparingly: they are DWR publications, and this dossier summarizes them rather than reproducing them. Record changes to this dossier in [`decision-log.md`](../decision-log.md).
