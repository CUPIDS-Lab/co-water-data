# Disposal and breach-response procedures — Colorado Environmental Data Hub

> **Status: NOT ADOPTED (maintainer decision, 2026-12-09, #83).** The maintainer judged these procedures unnecessary because the project handles public data. The draft is kept for reference only; nothing in it is in force, and it does not gate the corpus.
>
> *Original status line:* **DRAFT, not in force.** Written for #83. It takes effect only when the project manager (the PI, per `ROLES.md`) signs it off in the table at the end. The notification steps in §B5 also need review by CU's Office of University Counsel. Until then, **no journalist record or article text may be ingested** (the `blocking` issues #32–#35 and #83), and no unredacted DWR record with personal columns may be fetched (`GOVERNANCE.md` §Personal information in public agency records, rule 4).

`GOVERNANCE.md` requires a disposal procedure before any Sensitive-tier record is ingested, and `responsible-data-checklist.md` requires a breach-response path. This document supplies both. It covers every class of data that is not Public:

| Data class | Tier | Retention limit (`GOVERNANCE.md` §Retention schedule) |
| --- | --- | --- |
| Licensed-database manual exports (Nexis Uni, NewsBank, ProQuest, Factiva) | Restricted | Until the license entitlement ends, or sooner if the license says so |
| Raw article HTML and archived snapshots (Cloudflare R2) | Restricted | Life of the corpus |
| Unredacted DWR records with personal columns (#93) | Restricted | End of the reconciliation that needed them; at most 90 days after the fetch |
| Journalist records beyond a public byline; article text linked to journalist identity | Sensitive (empty today) | Set when access is approved; recorded in the access log |
| Credentials that protect any of the above (R2 keys, the CDSS API key, Dataverse API token, CI secrets) | Not data, but in scope for §B | Rotated on any suspected exposure |

## Roles

The names behind each role are in `ROLES.md`; this document uses the roles so it survives turnover.

| Role | Who (today) | Duty here |
| --- | --- | --- |
| **Custodian** | Project manager (the PI) | Owns the access log, the disposal log and the incident log. Approves every Restricted or Sensitive copy and every disposal. Leads breach response. |
| **Holder** | Whoever has a copy (project member, collaborator, a CI job) | Keeps the copy only where the access log says, carries out disposal of their copy, reports any suspected breach at once. |
| **Verifier** | A second named person, not the holder | Confirms each disposal independently. *Open decision for the PI:* while the PI holds most roles, name the verifier (a data engineer from the onboarding team, or a CEJ or CU Libraries contact). |
| **Deputy** | Data engineer | Acts for the custodian when the custodian cannot be reached within the timelines below. |
| **Advisors** | CU Office of University Counsel; CU Boulder's IT security office; CU Libraries (for licensed content) | Decide legal notification duties; advise on containment; hold the vendor relationship for licensed databases. |

AI agents working in this repository are holders with no authority to approve anything. An agent that finds a possible breach stops, does not try to undo it (no history rewrite, no force-push, no deletion of others' work), and reports to its human operator, who reports to the custodian.

## Records the procedures depend on

- **Access log.** One row per Restricted or Sensitive copy: data class, location, holder, purpose, date obtained, delete-by date, approval. Disposal can only be verified against this list, so a copy that isn't in it must not exist.
- **Disposal log.** One row per disposal: what (by access-log row), where, method, trigger, date, holder, verifier. No data content.
- **Incident log.** One entry per suspected breach, from first report to closure (§B6).

All three are kept by the custodian in an access-controlled location outside this public repository, because they name storage locations and, for incidents, describe what was exposed. *Open decision for the PI:* where (for example a CU-managed private drive or a private repository). The logs themselves are kept permanently.

---

## A. Disposal procedure

### A1. Triggers

Start a disposal when any of these happens, whichever is first:

1. A copy reaches the delete-by date in the access log (90 days for unredacted DWR records; the license end for licensed exports; the approved limit for Sensitive records).
2. The purpose is done: the reconciliation finished, the coding round closed, the analysis was published.
3. A license entitlement ends or its terms change to forbid retention.
4. A request through the remedy pathway (`GOVERNANCE.md` §Remedy and escalation) is upheld, for example a journalist's request to remove a record.
5. A holder leaves the project or loses the entitlement that justified their access.
6. The project winds down (`CHARTER.md`).

The custodian checks the access log for upcoming delete-by dates at least monthly, and at each semester start and level climb when the retention schedule is reviewed.

### A2. Steps and timeline

| Step | Who | When |
| --- | --- | --- |
| 1. Open a disposal entry naming the access-log rows and the trigger. | Custodian | Within 2 business days of the trigger |
| 2. Notify each holder of what to delete and by when. | Custodian | Same day as step 1 |
| 3. Delete every copy by the method for its medium (A3), including caches, exports, scratch copies and backups. | Holder | Within 5 business days of notice, and never after the delete-by date |
| 4. Report completion and method to the custodian. | Holder | Same day as step 3 |
| 5. Verify independently (A4). | Verifier | Within 5 business days of step 4 |
| 6. Close the disposal entry; mark the access-log rows disposed. | Custodian | On verification |
| 7. If a license or partner requires it, send written confirmation of destruction. | Custodian | Within the license's deadline |

If a holder can't be reached or a copy can't be found, treat it as a suspected breach (§B) rather than a late disposal.

### A3. Methods by medium

| Medium | Method |
| --- | --- |
| Cloudflare R2 or other object storage | Delete the objects, any versions and any lifecycle copies; then revoke the access keys that were issued for them. |
| CU Research Computing storage | Delete the files; record when the last filesystem snapshot holding them expires, and close the entry only after that date. |
| Laptop or workstation | Restricted data may only be held on a disk with full-disk encryption. Delete the files and empty the trash. Remove them from any local backup, or keep them out of backups from the start. Include requests caches (`*.requests-cache.sqlite*`) and notebook outputs that hold responses. |
| A pipeline's working tree | Restricted data must never be there (`GOVERNANCE.md`). If found, treat as a suspected breach (§B). |
| Retired or lost device | Wipe by CU's device-disposal process; a lost device holding Restricted data is a breach (§B). |
| Paper | Cross-cut shred. |
| Public tier (git history, Dataverse, the public site) | Not disposal. Data that should not be public is a breach (§B). |

### A4. Verification

The verifier checks each location in the disposal entry independently, by listing the storage location or by the holder's screen share for a personal device, and records what they saw. For object storage, a listing of the prefix must come back empty and the revoked keys must fail. The disposal is not complete until the verifier signs the entry.

---

## B. Breach-response procedure

### B1. What counts

A breach is any access, disclosure, loss or publication of Restricted or Sensitive data, or of a credential protecting it, that the access log does not authorize. Examples specific to this project:

- a column that `GOVERNANCE.md` drops (an owner name, an address, an exact residential-well coordinate) appears in a commit, a CI artifact, a Dataverse deposit or the public site;
- a credential (`dwr_api.json`, an R2 key, a Dataverse token) is committed, printed in a CI log or shared;
- licensed-database text is redistributed, publicly or to someone without the entitlement;
- journalist records or full article text are exposed beyond the Sensitive tier;
- a device or storage location holding Restricted data is lost, stolen or reachable by someone not in the access log.

A near miss (caught in review before it left the controlled environment) is logged the same way at the lowest severity, so patterns show up.

### B2. Severity

| Level | Meaning | Examples |
| --- | --- | --- |
| **S1** | Sensitive data or personal information reached the public, or licensed content was redistributed publicly | Owner addresses in a published Dataverse version; journalist records on the public site |
| **S2** | Restricted data or a credential reached someone not authorized, but not the public at large, or a credential was exposed publicly | CDSS key in a public commit; licensed exports shared with an unentitled collaborator |
| **S3** | Near miss, or exposure confined to authorized people | Personal column staged but caught in PR review; unredacted file found in a pipeline's working tree, never committed |

### B3. Detection and reporting

Breaches are found through PR review, the offline tests that `GOVERNANCE.md` rule 6 requires, GitHub secret-scanning alerts, storage access logs, a vendor notice, or an outside report to the contact address in `GOVERNANCE.md` §Remedy and escalation. Whoever notices one reports it to the custodian **at once, and within 24 hours at most**, by the fastest channel they have. Report what was seen and where; don't copy the exposed data into the report, an issue, or a chat.

### B4. Response steps and timeline

Clock starts when the custodian (or deputy) receives the report.

| Step | Who | When |
| --- | --- | --- |
| 1. **Acknowledge** the report and open an incident-log entry. Assign a severity (can be revised). | Custodian | Within 1 business day |
| 2. **Contain** (B4a). Credentials are rotated first, before anything else. | Custodian with the holder | S1/S2: within 24 hours. S3: within 5 business days |
| 3. **Escalate** to University Counsel and CU's IT security office (S1, and any S2 involving personal information); to CU Libraries (any licensed content). | Custodian | Within 1 business day of acknowledgment |
| 4. **Assess:** what was exposed, to whom, for how long, how many people are affected, whether copies were made (download counts, access logs, forks). | Custodian with advisors | Within 5 business days |
| 5. **Notify** (§B5). | Custodian | Per §B5 |
| 6. **Remedy:** publish the corrected version, fix the cause (a test, a fetch column list, a `.gitignore` rule, a checklist item). | Data engineer | Within 15 business days |
| 7. **Review and close** (§B6). | Custodian | Within 20 business days of acknowledgment |

#### B4a. Containment by where the data went

- **A credential anywhere public:** revoke or rotate it at the issuer (DWR account for the CDSS key, Cloudflare for R2, Dataverse for its token, GitHub for CI secrets). Removing it from git does not un-leak it.
- **A pushed commit:** remove the data in a new commit at once. Because the repository is public, assume it was copied. Rewriting history needs the custodian's approval and a human to do it; then ask GitHub Support to purge cached views, and check forks. Agents never force-push.
- **A CI artifact or log:** delete the artifact (`DELETE /repos/{owner}/{repo}/actions/artifacts/{id}`) or the run's logs, and fix the step that produced it.
- **A published Dataverse version:** a DOI is permanent and published files can't simply be edited. Ask Harvard Dataverse support to deaccession the version (a tombstone keeps the DOI resolvable), then publish a corrected version.
- **Object storage made reachable:** make it private, rotate its keys, and pull its access logs before they expire.
- **A lost or stolen device:** report it to CU's IT security office, revoke every credential that device held, and record whether the disk was encrypted.
- **Licensed content shared:** ask the recipient to delete it and confirm in writing; CU Libraries decides what the vendor must be told.

### B5. Who is notified, and when

| Who | When | By whom |
| --- | --- | --- |
| Custodian (PI) | Immediately, every severity | Reporter |
| University Counsel and CU's IT security office | S1; S2 involving personal information. Within 1 business day of acknowledgment | Custodian |
| CU Libraries | Any incident involving licensed content. Within 1 business day | Custodian |
| Affected individuals | S1 involving personal information or journalist records, unless Counsel advises otherwise. Any legal deadline applies first; otherwise within 10 business days of containment. The notice says what was exposed, when, what was done, and how to reach the project | Custodian |
| CEJ partners | Any incident involving journalist records. Within 2 business days | Custodian |
| A data publisher (e.g. DWR) | If the exposure involved its staff, its systems or its credentials | Custodian |
| The public | S1: a short note in `decision-log.md` and on the dataset page once contained, with no personal data | Custodian |

*For Counsel to confirm before sign-off:* whether Colorado's breach-notification statutes apply to any data class here. As a CU project the governmental-entity statute (C.R.S. § 24-73-103) may govern; Colorado sets a 30-day notice deadline from the determination that a breach occurred and requires notice to the Attorney General when 500 or more Colorado residents are affected. The statutes' definition of "personal information" is narrower than this project's use of the term (names and addresses alone may not trigger them), but the project notifies affected people at S1 regardless. Escalating within 1 business day keeps any legal clock in Counsel's hands.

### B6. Log and review

Each incident-log entry records: report time and source, severity, what was exposed and where, containment steps with times, who was notified and when, the assessment, the remedy, and the cause. Within 20 business days the custodian closes the entry with a short review: what let it happen, what change prevents a repeat, and whether this document needs to change. Any procedure change goes through a PR with a `decision-log.md` entry. S1 and S2 incidents also get a person-free public summary in `decision-log.md`.

---

## Exercise and review

Before the corpus ingests its first article text or journalist record, run one tabletop exercise: walk a mock S1 (owner addresses found in a draft Dataverse deposit) and a mock S2 (CDSS key in a public commit) through §B and fix whatever doesn't work. After that, review this document yearly and at each level climb, with the retention schedule.

## Sign-off

| Item | Who | Status |
| --- | --- | --- |
| Approve this procedure and put it in force | Project manager (PI) | **Pending** |
| Name the verifier and the deputy | Project manager (PI) | **Pending** |
| Choose the location of the access, disposal and incident logs | Project manager (PI) | **Pending** |
| Review §B5 notification duties | CU Office of University Counsel | **Pending** |
| Confirm the IT security contact and device-disposal route | CU Boulder IT security office | **Pending** |
| Run the tabletop exercise | Custodian + verifier | **Pending** |
