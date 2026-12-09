# Charter — Colorado Environmental Data Hub

This charter settles the questions a collaboration must agree on before the work hardens around unstated assumptions. Different institutions define the same things differently and bring incompatible expectations; writing the agreement down up front is cheaper than discovering the disagreement halfway through. Keep it short and revisit it when the collaboration changes. It pairs with `GOVERNANCE.md` (access, retention, remedy) and `ROLES.md` (who does the work).

## Purpose

Colorado's environmental data lives in dozens of federal, state, and local systems, and in 2025–2026 a meaningful slice of it is **eroding** (datasets removed or decommissioned) or **enclosing** (paywalled, login-gated, vendor-mediated). The Colorado Environmental Data Hub is scoped to **Colorado water supply, weather, and water governance**. It liberates priority datasets from those three areas (reservoir storage first) into tidy, documented, citable form, and keeps a curated, independently verifiable **catalog of Colorado environmental data sources** that records where the data lives and how at-risk it is. It is worth doing now because the erosion is happening now. Success looks like datasets that anyone can rebuild from the agencies' own services and check row by row, and a catalog whose every source is independently verifiable.

## Design partners vs. beneficiaries

- **Design partners (who builds it):** the **CUPIDS Lab** undergraduate research team (CU Boulder — data engineering, software, pipelines), with Brian Keegan (PI) holding the methodology and the subject-matter review.
- **Beneficiaries (who it's for):** people who use Colorado water and weather data — reporters, researchers, students, water managers, and the Colorado public — and future maintainers who can re-verify every source and rebuild every table.
- **Standpoint:** when "make the data public" and "protect the person in the data" pull apart, the project centers **the private individuals named in public agency records** (well owners, dam owners, State staff): their names, addresses and precise well locations are dropped or generalized at collection (`GOVERNANCE.md`, §Personal information in public agency records). The catalog's categories also distribute attention: flagging a source for `erosion`/`enclosure` is itself a normative act that directs scrutiny toward data under threat.

## Shared definitions and joint indicators

Agree on the terms and the measures before collecting or joining data, because the same word registers as incompatible data when each partner uses its own institutional logic. The definitions this collaboration commits to (field-level rules live in each pipeline's data dictionary and in `docs/reference/DATA-DICTIONARY.md`):

- **Data source** — an entry in the source catalog: an authoritative Colorado environmental dataset with provenance tier (federal/state/local), theme, and `enclosure`/`erosion` flags.
- **Liberated dataset** — one pipeline's tidy output, rebuilt from the agency's public service, with a `run_id` and source URL on every row.
- **Station or structure** — identified by the agency's own ID (a WDID, a USGS site number, an NRCS station triplet), published as the agency publishes it.
- **Joint indicators** everyone reports against: catalog coverage and verification status; per-pipeline freshness (date of the last successful refresh) and audit results; cross-agency reconciliation rates where two agencies measure the same thing.

## What the data can plausibly support

Set expectations deliberately, because expectations of data are usually high while data quality is usually low. This data supports **description and comparison far more readily than prediction**: it can show how much water was measured, stored, diverted or called for, where, and how that changed over time, and can compare basins, stations and agencies. It cannot forecast supply, and administrative records (calls, decrees, permits) describe how water was administered, not the physical state of a stream. Each pipeline's README states its own caveats.

## Collaborative interpretation

Joint, contextualized interpretation is a standing practice, not a courtesy: someone who knows how the source agency collects and administers the data keeps the data team from misreading a pattern (for example, a gap in a gage record that reflects a station outage, not a dry stream). Findings are reviewed with the subject-matter expert in `ROLES.md` **before** they are published or acted on; a result produced without that review is provisional. Cadence is set in `collaboration-protocol.md`.

## What survives the pilot

The default trajectory of these projects is quiet erosion when the grant, semester, or pilot ends, so the maintenance commitment is explicit:

- **Custodians after the pilot:** **CUPIDS Lab** (Brian Keegan, PI) is the standing custodian; the catalog and pipelines are designed to be re-runnable by a future maintainer who was not here for the build.
- **Where it lives / migration plan:** source of record is the GitHub repo (`CUPIDS-Lab/co-water-data`); liberated datasets are archived to **Harvard Dataverse** for citable DOIs. If the host changes, the git history + the Dataverse deposits are the portable core; everything else regenerates from them.
- **Maintenance commitment:** liberation pipelines run on a **monthly CI refresh** (full rebuild, self-healing). Retention duties are cross-referenced to `GOVERNANCE.md`.
