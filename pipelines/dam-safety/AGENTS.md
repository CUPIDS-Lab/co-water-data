# AGENTS.md — dam-safety pipeline

The architecture brief. Read this before changing what is fetched, the output columns, or the snapshots.

## What this project is

Issue [#101](https://github.com/CUPIDS-Lab/co-water-data/issues/101) of the DWR data-liberation epic (#104): the State Engineer's dam-safety inventory from DWR REST v2 (`damsafety/damsafetydaminfojd`, `…njd`, `…lswtecd`) and dated, append-only snapshots of the Socrata-only Active Design Review (`m6vb-k9fw`), whose 45-day rolling window keeps no history.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                          # offline
uv run python -m dam_safety.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m dam_safety.pipeline --mode live --fresh  # 3 REST calls + data.colorado.gov + the NID CSV; writes today's snapshot
```

## Layout

| Path | Responsibility |
|---|---|
| `data/lookups/sources.yaml` | Endpoints and the exact `fields=` / `$select=` column lists |
| `src/dam_safety/config.py` | Paths, generic User-Agent, rate limit |
| `src/dam_safety/sources.py` | `Artifact` + `discover()`; every column list goes through `personal_info.check_fields` |
| `src/dam_safety/fetch.py` | REST download (403 / "Exceeded Daily Data Limit" = limit hit, 404 = error), Socrata paging via `co_pipeline_core.socrata`, sha256 manifest with `rowsUpdatedAt` |
| `src/dam_safety/parsers.py` | REST JSON → frame (rejects partial pages and unrequested fields); Socrata rows → frame (rejects unselected columns) |
| `src/dam_safety/schema.py` | Output columns, the Socrata → REST rename, types, keys, `validate()` |
| `src/dam_safety/clean.py` | `dams.csv`, `livestock_erosion_dams.csv`, `design_review.csv`, `provenance.csv`; reference names via `co_pipeline_core.reference` |
| `src/dam_safety/snapshots.py` | `design_review_<date>.csv`, exclusive-create, `history()` |
| `src/dam_safety/audit.py` | Risk flags, harmonization (NID, WDID vs district, reference codes), design review vs inventory, the NID cross-check section; informational |
| `src/dam_safety/nid.py` | USACE NID: streamed Colorado extract (person-free columns), matching, comparisons, summary (#146) |
| `src/dam_safety/pipeline.py` | CLI: retrieve → audit-raw → clean (+ snapshot) → audit → publish; exit 0/1/3 |
| `data/processed/snapshots/` | **Committed**, append-only. Never edit or delete one |

## Design decisions

- **REST is the source of record** for the inventories (#104). The design review exists only on data.colorado.gov, so it is read there through `co_pipeline_core.socrata` (explicit `$select`, `$order=:id`, `$limit`/`$offset` paging, no app token). Only `rowsUpdatedAt`, name and license are kept from the dataset metadata, never its attribution link (GOVERNANCE.md rule 5).
- **Personal columns are never requested** (#93): `primaryName`, `primaryContact`, `applicantName`, `inspector`, `assignedTo`, the livestock `title` (usually the applicant's name; added to the GOVERNANCE.md table and `personal_info.ALWAYS_DROP` with this pipeline), Socrata `primary_name` / `primary_contact`. `physicalStatus` matches the `physical*` prefix but is a dam's condition, so `personal_info.NOT_PERSONAL` exempts it. `damName` stays (non-well structure); dam coordinates stay at DWR's precision (no row is a well; `check_fields(..., mixed=True)`).
- **One dam table, two inventories.** Jurisdictional and non-jurisdictional dams share `damId` space (no overlap on 2026-12-09) and most columns, so they are stacked with `jurisdiction`; livestock and erosion-control filings have their own key (`receipt`) and columns, so they are a separate table.
- **`nidFederalId` = `CO` + `nidId`** (the USACE NID id format), checked against the NID on every live run (#146). `dam_safety.nid` streams the NID national CSV (public, no key, about 70 MB) through a plain `requests` session (no disk cache) and keeps only the Colorado rows and `nid.NID_COLUMNS`. It drops `Owner Names` (private owners' names) and `Designer Names` before writing `data/original/nid/nid_colorado.csv` (GOVERNANCE.md rule 1, for a source that can't select columns). The national file's sha256 and the NID's "Data Last Updated" go in the manifest. The audit matches on the NID's agency id (= `damId`) first, then, where several NID records share the NID ID `nidFederalId` (a dam and its associated structures), the one whose name agrees, then the Federal ID, then a unique NID ID, and writes `data/audit/nid_crosscheck.csv`. A failed NID download is logged and the cross-check is skipped. It doesn't fail the run.
- **Snapshots only for the design review.** The inventories are rebuilt monthly (artifacts + Dataverse drafts); only the 45-day window loses history, so only it is committed (`.github/scripts/persist-snapshots.sh` picks up any `data/processed/snapshots/*.csv`). Monthly is inside the window.
- **Audits are informational.** They describe the State's records (restrictions, missing EAPs, WDID/district disagreements); key and contract failures stop the table in `schema.validate` (exit 1).

## Survey notes (2026-12-09)

- `damsafetydaminfojd` 2,737 rows, `…njd` 1,893, `…lswtecd` 19,016: each fits one 50,000-row page. `ResultCount` is the rows on the page, not the total.
- When the anonymous limit is hit, DWR has answered **HTTP 200 with the JSON string `"Error: Exceeded Daily Data Limit"`**, not only 403; `fetch.check_rest_payload` treats both as the limit.
- `m6vb-k9fw`: 120 rows, Public Domain, attribution "DNR - Division of Water Resources". Socrata omits null cells; `more_information` is `{"url": ...}`; the northing column is spelled `umt_y`. Three dams have two projects; one dam has two projects of the same type received the same day.

## Test coverage

Offline, from trimmed real responses (2026-12-09; personal columns never present): `test_sources` (URL contract, no key), `test_parsers` (fields, partial pages, unrequested fields, Socrata nulls and URLs), `test_fetch` (the daily-limit body), `test_pipeline_integration` (demo end to end, harmonized ids, reference names, snapshot kept across `--fresh`), `test_snapshots` (append-only), `test_audit` (risk flags, WDID checks), `test_personal_info` (GOVERNANCE.md rule 6), `test_disclaimer` (#92), `test_nid` (the NID extract keeps Colorado and drops owner names, the matching order, dam-complex embankments matched to their associated structures, disagreements on trimmed real NID rows, the streamed fetch, the audit section; #146).

## Known limitations

- Design and inspection documents are not indexed (#145).
- The NID cross-check reports disagreements; it does not decide which source is right. The 242 DWR non-jurisdictional dams the NID lists as state-regulated need a DWR answer (#146).
- The Dataverse deposit is draft-only in CI; publishing a DOI is a human step.
