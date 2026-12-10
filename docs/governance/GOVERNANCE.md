# Governance — Colorado Water Data Hub

This file says who may touch what, how long we keep things, how decisions get made, and how a documented problem becomes a correction. It exists because public-interest data infrastructure sits under chronic pressure to be enclosed, exempted from scrutiny, and quietly eroded; the answers below are how the Colorado Water Data Hub resists each. Read it with `ROLES.md` (who holds these responsibilities) and `CHARTER.md` (what survives the pilot). Acronyms are spelled out on first use below and in the [glossary](../reference/GLOSSARY.md). This project's sensitivity is **public (open government/agency data, published without the private individuals' names, addresses and precise well locations that public DWR (Colorado Division of Water Resources) records carry)**, and its openness posture is **open (MIT-licensed; open data)**.

## Access tiers

Access is documented and tiered so that visibility is legitimate rather than ambient — what is open is deliberately open, and what is restricted is reachable only by accountable people. Least privilege is the default.

| Tier | What it covers | Who may access | How access is granted |
| --- | --- | --- | --- |
| **Public** | The curated source catalog (every vintage, `catalog/vintages/colorado_environmental_data_sources*.json`); processed liberated datasets (e.g. the reservoir-storage CSV), including the **person-free columns** of public DWR records (no owner, contact or applicant names or addresses; well coordinates generalized to 0.01°; §Personal information in public agency records); all documentation. | Anyone. | No request needed; this is the default and the point. |
| **Restricted** | Interim/un-reconciled pipeline outputs; **unredacted DWR records with personal columns**, held only when a reconciliation needs them, outside the repository, for at most 90 days (§Personal information in public agency records). | Named project members and approved collaborators. | Request to the project manager (`ROLES.md`); logged. |

## Retention schedule

Data held without a reason becomes a liability rather than an asset, so each class has a stated life and a custodian (named in `ROLES.md` / `CHARTER.md`).

- **Source catalog (raw):** kept permanently, versioned in git. Immutable — a new vintage is a new file, never an in-place edit (see `decision-log.md`, 2026-06-17).
- **Unredacted DWR records with personal columns:** Restricted tier, outside the repository and CI, deleted when the reconciliation that needed them ends and in any case **90 days** after the fetch. Never committed, never uploaded as a CI artifact. A person-free fetch is ordinary raw cache, not this class.
- **Interim / processed data:** regenerable from raw; not retained as a source of truth — rebuilt by the monthly CI refresh.

Review this schedule at each level climb and at the start of each semester so it does not drift into indefinite retention by default. The project manager is responsible for carrying out disposal.

## Personal information in public agency records

DWR records are public, and anyone can look up a single well permit to see who owns it. Republishing all of them in one table is a different act. The well-permit data alone covers about 650,000 mostly residential wells, each with an owner's name, a home address and coordinates; in bulk that makes it easy to profile households and to join them to county assessor records. The water questions this project exists to answer need none of it. So the **Public tier carries person-free columns only**. This rule applies to every pipeline that ingests Colorado DWR / CDSS (Colorado's Decision Support Systems) / data.colorado.gov records (well permits, wells, water levels, geophysical logs, structures, water rights, dam safety, final permits, discharge measurements), through the REST API or a Socrata mirror. It was adopted for #93; the reasoning is in `decision-log.md` (2026-12-09).

**1. Never fetch personal columns.** Request an explicit column list: `fields=` on the DWR REST API (checked 2026-12-09: `wellpermits/wellpermit/?fields=receipt,permit,latitude` returns only those three keys) and `$select=` on Socrata. Personal columns then never reach `data/original/`, the requests cache, or the audit profile. If a source cannot select columns, the fetch step drops them before it writes the raw file, and the pipeline's `AGENTS.md` says so.

**2. Drop these columns.** Field names are as the DWR REST API spells them; Socrata mirrors (e.g. `wumm-7awb`) spell some differently, and the rule follows the meaning, not the spelling.

| Dataset | Columns | Rule |
| --- | --- | --- |
| Well permits (`wellpermits/wellpermit`, `wellpermits/wellpermitactionhistory`, Socrata `wumm-7awb`) | every `contact*` column: `contactName`, `contactType`, `contactAddress`, `contactCity`, `contactStateOrProvince`, `contactPostalCode` | Drop |
| Well permits | every `physical*` column: `physicalAddress`, `physicalCity`, `physicalStateOrProvince`, `physicalPostalCode` | Drop. (Dam safety's `physicalStatus`, a dam's condition such as Active or Breached, is not an address and is kept.) |
| Well permits, any dataset that carries them | `parcelName` | Drop. It is the owner's name for the parcel. (The parcel's ID number is kept: see "Authoritative ID numbers are published" below.) |
| Well permits | `latitude`, `longitude` | Generalize (rule 3) |
| Well permits, wells, geophysical logs, structures (well rows) | `utmX`, `utmY`, `coordsNs`, `coordsNsDir`, `coordsEw`, `coordsEwDir` (footage from section lines; the water-level wells spell them `coordinatesNs`, `coordinatesNsDir`, `coordinatesEw`, `coordinatesEwDir`), `section`, `q160`, `q40`, `q10`, `locationNumber` / `locnum` (the Bureau of Reclamation location string, which encodes the section and quarters) | Drop. Each one restores a precise location. |
| Wells, water levels, geophysical logs | `wellName`, `contact` | Drop. `wellName` is often the owner's surname. |
| Structures | `associatedContacts` | Drop |
| Structures, water rights | `structureName`, `waterRightName` | Keep when `structureType` is not a well (ditch, canal, reservoir, pipeline, spring, and so on). Drop when it is a well or blank. |
| Dam safety | `primaryName`, `primaryContact`, `applicantName` (owners) | Drop |
| Dam safety | `inspector`, `assignedTo` (State staff) | Drop |
| Dam safety, livestock water tanks and erosion-control dams (`damsafetydaminfolswtecd`) | `title` (the application's title, usually the applicant's name, such as a surname or a full name) | Drop |
| Substitute water supply plans (Socrata `izbn-diak`) | `plan_name` (the applicant's title for the plan, sometimes a person's full name) | Drop |
| Final permits | `claimant` | Drop |
| Discharge measurements | `measMadeBy` (staff initials) | Drop |
| Any DWR dataset: free-text comments and remarks (water rights `netamount` and `transaction`, meter readings, diversion-record comments `structures/divrec/comments`, geophysical-log picks, Socrata final permits `4rcf-bncv`, well-permit action history, discharge measurements, administrative calls) | `comments`, `comment`, `actionComment`, `measRemarks`, `setComments`, `releaseComment` | Drop. Free text is not reviewed row by row and can name people (for example a transfer note "TFR TO ... FOR <NAME>"). Maintainer decision 2026-12-09 (#142). |
| Any DWR dataset | any other column holding a person's name, street address, phone or email, or any other free-text comment or remark field | Drop, and add it to this table in the same PR |

**Authoritative ID numbers are published.** An identifier that a public agency assigns to a record (a WDID (Water District Identifier), a well permit or receipt number, a well ID such as DWR's `wellId`, a parcel ID such as DWR's `parcelId` or the irrigated-lands `PARCEL_ID` and `MASTER_ID`, a case number, a USGS site number, a National Inventory of Dams (NID) ID, DWR's `damId`) is published as the agency publishes it: not dropped, not blanked on well rows, and not hashed. These are public data with no names attached, and keeping them keeps the cost of joining one dataset to another low. Names, contact details, street addresses and free-text comments stay on the drop list above, and well coordinates are still generalized under rule 3: the ID is kept, the name and the precise location are not. A location code such as `locationNumber` / `locnum`, which encodes the section and quarters, is a location, not an ID, and stays on the well-rows list. A pipeline that drops or hashes an authoritative ID needs a decision-log entry that says why. The maintainer decided this on 2026-12-09 (#103; `decision-log.md`).

What stays, then: those ID numbers, administrative units (`county`, `division`, `waterDistrict`, `designatedBasinName`, `managementDistrictName`, `pm`, `township`, `range`), and licensed contractors acting professionally (`driller`, `drillerLic`, `pumpInstaller`, `pumpLic`). A reader can take one permit number to DWR's own site and see its owner. That one-record lookup is the State's service; we don't rebuild it in bulk.

**Drop, don't hash, by default.** This applies to the personal columns above, never to an authoritative ID number, which is published as-is. Hash a personal column only when a named analysis has to link records that belong to the same person (counting wells per owner, for example) and the decision log records that analysis. The hash is a keyed HMAC-SHA256 whose key lives outside the repository (a CI secret). Never use an unkeyed hash of a name: names are guessable, and a list of Colorado surnames reverses one in seconds. A hashed column stays in the Restricted tier unless a decision-log entry, approved by the project manager, argues that it is safe to publish.

**3. Generalize well coordinates to 0.01°.** Round every well's `latitude` and `longitude` to two decimal places and publish a `coord_precision_deg` column set to `0.01`. At Colorado's latitudes a 0.01° cell is about 1.1 km north–south by 0.85 km east–west, roughly 0.94 km² (230 acres). The one exception is a well on a public agency's monitoring network (for example DWR's water-level observation wells), identified by its data source, never inferred from a name; those keep full precision.

- *Why not three decimals:* a 0.001° cell is about 110 m by 85 m, or 2.3 acres, the size of one rural lot. It would generalize nothing.
- *Why not the PLSS (Public Land Survey System) quarter-quarter:* a quarter-quarter is 40 acres. Colorado's 35-acre exemption from county subdivision review (C.R.S. § 30-28-101(10)(b)) makes 35-acre home sites common in the rural areas where exempt domestic wells are, so a quarter-quarter often holds one house. A 230-acre cell covers at least six such parcels. Rounding is also a one-line transform that needs no PLSS grid to map.
- *Cost:* 1 km is precise enough for county, basin and aquifer analysis and for well-density maps. It is not precise enough for well-to-stream distance work. That needs exact coordinates under rule 4, with a decision-log entry.
- *Residual risk:* in sparsely settled areas a cell can still hold a single well. Each pipeline's audit reports how many cells hold exactly one well, so a reviewer sees the exposure before a release.

**4. Unredacted raw is Restricted, and temporary.** Fetch personal columns only when a reconciliation cannot be done without them, for example deduplicating well permits against the Socrata mirror when the permit keys disagree. Then:

- Store the file outside the repository working tree (not under `pipelines/<name>/data/`, where a broad `git add` can sweep it up), in an access-controlled location the project manager names in the access log. Never commit it, never fetch it in CI, and never upload it as a CI artifact.
- Only named project members with Restricted-tier access may read it. The project manager logs who and why.
- Delete it when the reconciliation ends, and in any case **90 days after the fetch**. Record the deletion in the access log.
- Anything that moves from the reconciliation into the Public tier must itself pass rules 2 and 3.

**5. Keep personal data out of metadata too.** The attribution metadata of the Socrata dataset `hfwh-wsgi` links to a State staff member's personal social-media profile. Don't copy that URL into the source catalog, a data dictionary, a Dataverse `dataset.json`, or anything else we publish. Attribute a State dataset to the agency and the dataset's own data.colorado.gov page, never to a person's link.

**6. Prove it in tests.** Each DWR pipeline has an offline test that fails if its fetch column list or its processed schema contains a column that rule 2 drops, and, where it publishes wells, if any well outside the monitoring-network exception has a coordinate with more than two decimal places. The shared helper `co_pipeline_core.personal_info` (`pipelines/_core/`, #115) implements rules 2 and 3 and the single-well-cell count; its own test parses the rule-2 table above, so a change to the table must change the helper in the same PR.

## Decision-making

Routine decisions are made by the role that owns the affected path in `.github/CODEOWNERS` (e.g. the data engineer decides a pipeline's grain; the subject-matter expert decides what a water term means). Larger decisions — scope, a new data source, a definition that changes the dataset's meaning, a level climb, anything touching the personal-information rules above — are made by **consensus among the core roles, with the project manager breaking ties**. Record every non-obvious decision as a dated entry in `decision-log.md` so the reasoning is reviewable by people who join later.

## Contestable oversight

Oversight here is testable, not nominal. What is logged and reviewable:

- **Provenance and change history** — every pipeline run stamps a `run_id`, tool versions, source method, and timestamps on each row it writes; `decision-log.md` and `CHANGELOG.md` carry the human-legible history; git carries the rest.
- **Access to the Restricted tier** — recorded by the project manager when granted.
- **Releases** — each pipeline has one Dataverse dataset and DOI, and each deposit adds a new version (#200). Every version is human-reviewed and human-published (CI only adds drafts); the published version + UNF (Universal Numeric Fingerprint, Dataverse's content hash) is recorded.

The **project manager** holds audit rights and reviews access and release logs at each level climb; the **subject-matter expert** is authorized to interpret and contest audit and quality-check evidence rather than merely receive it. The point is that no powerful actor — including an upstream data provider that decommissions a dataset — can quietly carve out an exemption from scrutiny: the catalog's `enclosure`/`erosion` flags and each pipeline's immutable raw cache make erosion itself visible and reviewable.

## Remedy and escalation

A documented problem must have a path to becoming a correction, or oversight is theater. Anyone — a contributor, a person named in a source agency's records, a collaborating organization, or a member of the public — can raise a concern by contacting **brian.keegan@colorado.edu**. A raised concern is acknowledged within a stated timeframe (target: five business days), reviewed by the project manager with the relevant subject-matter expert, escalated to University Counsel if it concerns licensing or privacy, and its outcome communicated back to the person who raised it and recorded in `decision-log.md`. The pathway is accessible, protects the person raising the concern, and is consequential.

## Transparency vs. privacy

This project publishes in the public interest and protects the people in its data at the same time, and those goals pull against each other. Standing posture: **default to openness** for the catalog, the liberated environmental datasets, and non-sensitive aggregate findings; **default to protection** for the private individuals named in public agency records (§Personal information in public agency records). Resolve specific tradeoffs deliberately, recording the reasoning in `decision-log.md`. When the two genuinely conflict, the duty to the people in the data takes precedence over the convenience of disclosure — concretely, the Public tier carries person-free columns and generalized well coordinates, even though full copies of the agency records would be more convenient.

## Sensitive data — affordances ship with duties

The data is public agency data, but DWR records name private people (well owners, dam owners, State staff) and well records locate homes, so the coupling above is load-bearing and not optional. Every linkability or retention affordance a pipeline introduces — a person-linked hash, a new person-level identifier, a retention extension for unredacted records, new access logging — must ship together with the access tier that limits who can reach it and the remedy pathway that lets its use be contested. Do not add one without updating the access tiers, the personal-information rules and the escalation process here in the same PR. Affordances without duties are surveillance dressed as service. (No Indigenous data is implicated today; if any source in scope changes that, apply the CARE Principles (Collective benefit, Authority to control, Responsibility, Ethics) alongside these tiers.)
