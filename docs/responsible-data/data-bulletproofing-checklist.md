# Data bulletproofing checklist — Colorado Water Data Hub

> **Applied per dataset in the dated QA audits** in [`docs/audits/`](../audits/): [reservoir (2026-06-22)](../audits/qa/2026-06-22-qa-audit.md), [reservoir reconciliation (2026-12-09)](../audits/qa/2026-12-09-reservoir-reconciliation.md), [reservoir QA gates (2026-12-09)](../audits/qa/2026-12-09-reservoir-qa-gates.md), [snowpack QA gates (2026-12-09)](../audits/qa/2026-12-09-snowpack-qa-gates.md) and [streamflow / snowpack / climate-stations (2026-06-23)](../audits/qa/2026-06-23-pipelines-qa.md). This file is the standing checklist; each audit is its application to specific data.

Run this before any number leaves the building. Bulletproofing is the pre-publication QA that makes a dataset defensible: you reconcile the data against the source's own published totals, recompute the key figures a second way, and have someone else replicate the result. Surprising findings get double-checked *before* they get shipped, not after a correction. Keep a data notebook recording every procedure you run here (this complements `decision-log.md` and the pipeline).

**On this project** the canonical example is the reservoir pipeline's **reconciliation** against dated storage values Reclamation publishes outside the APIs we pull (`pipelines/reservoir-storage/data/lookups/reconcile_anchors.csv`) — that *is* this checklist applied. Use it as the model for every liberated dataset.

## Integrity

- [ ] Verified record counts against expected totals (e.g. the 118 major reservoirs + 20 RISE sites; the 16 catalog sources), and watched for silent software row limits that drop data without warning.
- [ ] Ran `GROUP BY` on key fields to catch inconsistent spelling, stray whitespace, and duplicate records hiding behind near-identical values — for this project that includes the same gage or station published by two agencies (a DWR and a USGS copy of one gage is not two gages).
- [ ] Validated that numeric ranges and dates are plausible — storage volumes within capacity, dates within the period the data should cover, no impossible values.
- [ ] Distinguished genuinely missing values from zeros and from sentinel codes so "no data" is never silently averaged in as a number (a real risk in long reservoir histories with gaps).

## Recomputation

- [ ] Recomputed each key figure with an alternate query or method and confirmed the two agree.
- [ ] Pulled a random sample of records and checked each one against the raw source by hand (against the agency's own page or service).
- [ ] Gut-checked surprising or convenient results — a number that is exactly what you hoped for gets more scrutiny, not less — and traced any anomaly back to its cause before reporting it.

## Independent review

- [ ] Had a colleague independently replicate the key results from the raw data, without copying your queries.
- [ ] Kept a data notebook documenting every procedure — sources, transformations, queries, and decisions — so the work can be reproduced and defended.

Some source records name private people (`GOVERNANCE.md` §Personal information in public agency records): do any verification that needs personal columns inside the Restricted tier, share only person-free samples for review, and confirm the release respects the access tiers and escalation rules in `GOVERNANCE.md` before anything is published. Complete the `responsible-data-checklist.md` as well.
