# Responsible data checklist — Colorado Environmental Data Hub

Work through the rights and risks of the people this data is about, at each stage of its life rather than once at the start. The checklist is organized by lifecycle stage — design, getting, understanding, sharing, closure — because a harm introduced at intake is cheapest to prevent there and most expensive to undo at release. Two things are **hard gates** that cannot be waived: **privacy and data-protection law** and the **CARE Principles for Indigenous Data Governance**. Everything else is advisory.

**Where this bites.** The data the repo ships — the source catalog and the liberated water datasets — is public agency data, so many boxes below are quickly satisfied. The exception is DWR records that name private individuals (well permits, wells, structures, water rights, dam safety): the *Getting* box on personal information in public records applies to every pipeline that ingests them. Center the people whose data this is — the well owners, dam owners and State staff named in agency records — not an abstract public, and record whose risks are being carried.

## Design

- [ ] Stated the project's purpose and the specific questions narrowly enough to test collection against them (`CHARTER.md`).
- [ ] Named design partners (the CUPIDS team) separately from beneficiaries (people who use Colorado water and weather data), and recorded whose risks are centered — the private individuals named in agency records (`CHARTER.md`).
- [ ] Identified the applicable regimes up front — each source's terms of use (the State of Colorado's terms for DWR and data.colorado.gov data), privacy of the people named in agency records; IRB **not** engaged (public agency records, not human-subjects collection); CARE N/A today — and confirmed the project can satisfy them (`data-management-plan.md` §Compliance).
- [ ] Made the transparency-versus-privacy tradeoff legible rather than leaving it to defaults (`GOVERNANCE.md` §Transparency vs. privacy).

## Getting

- [ ] **Legal basis:** public open data published by the agency; confirmed the source's terms allow reuse and redistribution.
- [ ] **Data minimization & purpose limitation:** collect and keep only what the questions need; nothing gathered "just in case."
- [ ] Confirmed the authority and license to use, transform, and share each source before ingesting.
- [ ] **Personal information in public records (DWR / CDSS / data.colorado.gov):** fetched person-free columns only (`fields=` / `$select=`), with none of the columns `GOVERNANCE.md` §Personal information in public agency records drops (`contact*`, `physical*`, `parcelName`, `wellName`, `associatedContacts`, `applicantName`, `primaryName`, `primaryContact`, `claimant`, staff names, free-text `comments` / `comment` / remarks); kept authoritative ID numbers (WDIDs, permit and receipt numbers, well, parcel and site IDs) as published, neither dropped nor hashed; kept `structureName` / `waterRightName` only for non-well structures; rounded well coordinates to 0.01°; held any unredacted raw in the Restricted tier outside the repo for at most 90 days; copied no personal URL from dataset attribution metadata (e.g. Socrata `hfwh-wsgi`).
- [ ] Recorded provenance and chain of custody on ingestion (per-row `run_id` and source URL), and kept raw sensitive data and credentials out of the repository.

## Understanding

- [ ] **Harms assessment by stage:** enumerated foreseeable harms — re-identifying a household from well records, joining person-free columns back to owner names through another dataset, misreading an administrative record as a physical measurement — rated likelihood/severity, and recorded mitigations (columns dropped at collection, coordinates generalized, the single-well-cell count in each audit).
- [ ] Checked re-identification risk specifically: assessed whether any published combination of columns could single out a person, especially in sparsely settled areas.
- [ ] Brought in the subject-matter knowledge (`ROLES.md`) needed to interpret the data so patterns are not misread in ways that harm the people behind them.
- [ ] Documented known limitations and biases (`DATA-DICTIONARY.md`, each pipeline's data dictionary, `data-quality-checklist.md`).

## Sharing

- [ ] **Security & least-privilege access:** any unredacted record held in the Restricted tier outside the repository, access scoped to the narrowest role, access and changes audited (`GOVERNANCE.md`).
- [ ] Applied the access tier from `GOVERNANCE.md` — public (catalog, person-free datasets), restricted (interim outputs, unredacted agency records).
- [ ] Desensitized/aggregated before release, and named the out-of-scope uses and foreseeable misuses explicitly (`data-card.md`).
- [ ] Routed anything touching the Restricted tier through the escalation rules in `GOVERNANCE.md` before publishing.

## Closure

- [ ] **Retention & disposal:** retention schedule set per data class and tied to purpose; unredacted records deleted when the reconciliation ends and within 90 days (`GOVERNANCE.md`, `data-management-plan.md`).
- [ ] Communicated wind-down to contributors and partners as the relationship requires; kept the remedy pathway in `GOVERNANCE.md` open throughout, not only at closure.
- [ ] Stated what survives the pilot — CUPIDS Lab as custodian, the Dataverse deposits and git history as the portable core — so the project ends deliberately rather than eroding (`CHARTER.md`).
