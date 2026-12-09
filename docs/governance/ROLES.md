# Roles — Colorado Environmental Data Hub

This file names who does what on the Colorado Environmental Data Hub so that responsibility is legible and nothing important is owned by nobody. A data collaboration runs on five core roles embedded in a wider community and supported by auxiliary specialists; a small project may have one person wearing several hats, which is fine as long as the hats are named. Keep this current as people join and leave, and read it alongside `.github/CODEOWNERS`, which maps these roles to the repository paths they review.

> **Reality today (2026):** the Hub is effectively a single-maintainer project — **Brian Keegan (@brianckeegan)** holds most core roles — about to onboard a **CUPIDS Lab undergraduate research team**. That transition is *why* the project climbed to L3; the GAP-CHECK at the bottom names the hats that are doubled-up until the team lands.

## The five core roles

The core roles are **data engineer, software developer, subject-matter expert, mediator, and project manager**. Each is a responsibility, not necessarily a separate person — but each must be claimed by someone for the work to hold together.

## The thinker/doer split

These teams are small, interdisciplinary, and low-turnover, and the work divides into framing and building. Subject-matter experts are the **thinkers**: they frame the questions, define the terms, and interpret the results, because they hold the context that prevents misreadings. On this project that context is **Colorado water**: how the agencies measure and administer water supply, weather and water rights, and what their codes and flags mean. The data engineer and software developer are the **doers**: they build the liberation pipelines and the catalog tooling. Design for tight, high-bandwidth, often synchronous feedback between the two rather than for crowd scale — the value comes from the loop being short, not from the team being large.

## The mediator function

Someone has to translate between the technical view and the subject-matter view, and that person is the **mediator**. This is where collaborations succeed or stall: an unmediated team produces technically correct work that answers the wrong question, or domain-correct intentions that never become working code. On the Hub the mediator sits between the water-domain questions and the data team that builds the pipelines; the PI currently holds this hat. Name the mediator explicitly below even when it is a hat someone else also wears, because a function nobody owns is a function that quietly fails.

## Roles table

| Role | Who | Responsibilities |
| --- | --- | --- |
| Data engineer | Brian Keegan (@brianckeegan); **undergraduate team on onboarding** | Acquires and models data; owns the `pipelines/<name>/` liberation pipelines, schema, identifiers, and quality checks; keeps derived data reproducible from raw (the immutable source catalog). |
| Software developer | Brian Keegan (@brianckeegan); **undergraduate team on onboarding** | Builds and maintains the tested `src/<pkg>/` packages and the shared `co_pipeline_core`, the notebooks-over-package pattern, CI, the catalog tools, and the Dataverse deposit tooling. |
| Subject-matter expert | Brian Keegan (@brianckeegan) | Frames the questions; owns the meaning of the terms in `DATA-DICTIONARY.md` and the pipelines' data dictionaries; interprets findings and reviews them before publication (`CHARTER.md`, "Collaborative interpretation"). |
| Mediator | Brian Keegan (@brianckeegan) | Translates between the water-domain questions and the data team's implementation; keeps the feedback loop tight; surfaces mismatches (e.g. an agency definition that the pipeline cannot operationalize) early. |
| Project manager | Brian Keegan (@brianckeegan), PI | Coordinates the work and cadence; owns `CHARTER.md` and `GOVERNANCE.md`; keeps the issue queue, milestones and Project board current; tracks decisions and what survives the pilot. |
| Community — publishers | CUPIDS Lab | Release and steward the catalog and the liberated datasets for the beneficiaries. |
| Community — consumers | Reporters, researchers, students, water managers, the Colorado public | Use the data and outputs; their needs shape scope. |
| Community — communicators | CUPIDS Lab | Make the project and its findings findable and understandable (README, `docs/`, the planned Dataverse deposits). |
| Auxiliary — infrastructure | GitHub Actions; Harvard Dataverse | CI, the monthly refresh, hosting of the code and the citable deposits. |
| Auxiliary — statistics | Brian Keegan (methodology owner) | Audit and reconciliation design, impossible-value screens, guards against overreading the data. |
| Auxiliary — legal | CU Office of University Counsel (to be consulted as needed) | Source terms of use and privacy questions raised through the remedy path in `GOVERNANCE.md`. |

## GAP-CHECK — unfilled roles

If any core role above is unfilled, name it here rather than papering over it with an empty cell, and make filling it the first priority before the project takes on work that role guards. An unowned core role — especially the mediator — is the most likely point of failure, so treat closing these gaps as blocking, not aspirational.

- **Data engineer / software developer — doubled up on the PI.** Open because the undergraduate research team is not yet onboarded; interim coverage is Brian Keegan. Plan: distribute the `pipelines/<name>/` build and catalog-hardening work (the two `good-first-issue` tasks) to students as they clear onboarding. **This is the gap L3 was scaffolded to close.**
- **Subject-matter expert and mediator — held by the project manager.** Open because the same person frames the questions, builds much of the code, and reviews the findings, so a mismatch the PI doesn't personally see has no second catcher. Interim coverage: Brian Keegan, plus the independent replication required before each Dataverse deposit (#36). Plan: revisit once the team has ≥2 people who can hold the domain↔technical translation.
