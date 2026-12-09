---
name: data-intake
description: >-
  Read before acquiring, assessing, or first understanding any dataset in the Colorado Environmental Data Hub.
  Covers recording provenance and license on ingestion, verifying that the source is reachable and that you have
  the authority to use it, never editing raw data in place, and securing the subject-matter knowledge needed to
  read the data correctly. Trigger on "ingest," "import data," "new source," "where did this come from," "liberate,"
  or "can we use this."
---

# Data intake

Acquire, assess, and understand a dataset before it becomes a dependency. The work here is what makes everything downstream trustworthy, so do not rush it to get to analysis. On this project, an intake usually means either adding a source to the catalog or standing up a new `pipelines/<name>/` liberation.

Record provenance and license at the moment of ingestion, not later from memory. For every source, capture where it came from, how and when you obtained it, the chain of custody, and the license or terms that govern its reuse, and write those into the relevant `DATA-DICTIONARY.md` (per-field provenance) and `decision-log.md` (why this source). Every catalog source also carries a `verification_status`; do not silently rely on a `needs_followup` source. A dataset whose origin you cannot reconstruct is a liability, not an asset.

Verify availability and authority before you build on the data. Confirm the source is reachable and re-releasable so the pipeline can regenerate results later (the monthly CI refresh depends on this), and confirm you actually have the right to use, transform, and share it. Respect each source's terms of use, rate limits and `robots.txt` (the State of Colorado's terms travel with every DWR and data.colorado.gov dataset). If the right to use is unclear, resolve it before ingesting.

Never edit raw data in place. Treat each pipeline's raw cache (`data/original/`) and its committed seeds (`data/lookups/`) as immutable, and likewise every vintage of the curated source catalog (`docs/planning/colorado_environmental_data_sources*.json`; current `colorado_environmental_data_sources.2026-12-09.2.json`). Read them, write derived data to the pipeline's `data/processed/`, and make sure any derived output can be regenerated from the source APIs. A new catalog vintage is a **new file**, not an in-place edit. Editing the source destroys your ability to audit against it and to reproduce your own work.

Learn or recruit the knowledge needed to interpret the data. Numbers without context get misread, so identify the subject-matter expertise a dataset requires and either learn it or bring in the person who holds it before drawing conclusions — that is the subject-matter expert in `ROLES.md`, and for a water dataset's quirks (vertical datum, capacity baseline) it is the agency documentation the pipeline's concept catalog records. Stay in contact with the data owners, and record what you learn so the next reader does not have to rediscover it.

Public agency records can name private people (well owners, dam owners, State staff). Before ingesting a source that carries personal columns, take only what the stated purpose needs: request an explicit column list so names, addresses and precise well locations never reach `data/original/`, generalize well coordinates, and follow §Personal information in public agency records in `GOVERNANCE.md` and the `responsible-data-checklist.md`. Keep credentials and raw sensitive data out of the repository entirely.

Public agency records can name people too. DWR well permits, wells, structures, water rights and dam-safety records carry private owners' names, home addresses and precise well locations. Before ingesting one, read `GOVERNANCE.md` §Personal information in public agency records: request only person-free columns (`fields=` on DWR REST, `$select=` on Socrata) so personal columns are never cached, keep `structureName` only for non-well structures, round well coordinates to 0.01°, and keep any unredacted copy in the Restricted tier outside the repo. Don't copy personal links from a dataset's attribution metadata into the catalog.
