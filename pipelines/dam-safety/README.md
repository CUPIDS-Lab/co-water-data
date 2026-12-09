# Colorado dam safety (issue #101)

The State Engineer's dam-safety records, liberated from the Colorado Division of Water Resources (DWR) REST API v2 and data.colorado.gov into tidy CSVs: every jurisdictional and non-jurisdictional dam on file, every livestock water tank and erosion-control dam filed since 1941, and **dated snapshots of the Active Design Review list**, a rolling 45-day window that keeps no history of its own. Use it for stories about high-hazard dams under storage restrictions, dams without an emergency action plan (EAP), and the repair and construction projects the State is reviewing.

Part of the DWR data-liberation epic (#104). A thin domain package (`src/dam_safety/`) on the shared `co_pipeline_core` (`pipelines/_core/`). **No API key:** a full run is three anonymous DWR REST calls (about 23,600 rows) and two data.colorado.gov requests.

## What's in it

| File (`data/processed/`) | Rows (2026-12-09) | One row per | Source |
| --- | --: | --- | --- |
| `dams.csv` | 4,630 | dam (`damId`) | REST `damsafety/damsafetydaminfojd` (2,737 jurisdictional) + `damsafetydaminfonjd` (1,893 non-jurisdictional), stacked with a `jurisdiction` column |
| `livestock_erosion_dams.csv` | 19,016 | filing (`receipt`) | REST `damsafety/damsafetydaminfolswtecd` (16,418 livestock water tanks, 2,593 erosion-control dams, 1941 on) |
| `design_review.csv` | 120 | design-review project (no unique id) | data.colorado.gov [`m6vb-k9fw`](https://data.colorado.gov/d/m6vb-k9fw), DWR Dam Safety Active Design Review |
| `snapshots/design_review_<date>.csv` | 120 on 2026-12-09 | project, as seen on that date | the same list, **committed and append-only** |
| `provenance.csv` | 4 | source | URL, retrieval time, sha256, license; the Socrata `rowsUpdatedAt` |

Every row carries `run_id`. Column names are DWR's own REST spellings, so the tables join to any DWR response and to the shared reference lookups (`co_pipeline_core.reference`, #94), which supply `divisionName` and `waterDistrictName`. See [`docs/data-dictionary.md`](docs/data-dictionary.md).

**Harmonized identifiers.** `damId` (DWR's six-digit dam id, text) is the key of `dams.csv` and joins the design review to the inventory (all 120 projects matched on 2026-12-09). `nidFederalId` is the U.S. Army Corps of Engineers National Inventory of Dams id: `CO` plus DWR's five-digit `nidId` (2,165 of 2,737 jurisdictional dams have one). Each live run checks it against the NID itself (#146; see below). `wdid` is the dam's Water District Identifier, which joins to DWR structures and diversion records.

**What the 2026-12-09 run found** (`data/audit/summary-latest.md`, informational): 2,229 active jurisdictional dams (473 high hazard, 256 significant); 105 under a storage restriction, 32 of them high hazard; 8 high- or significant-hazard dams without an EAP on file. 150 dams carry a WDID from a different water district than the dam's own (mostly district 2 reservoirs with district 7 WDIDs: a reservoir's WDID belongs to the district of its decreed source); two WDIDs are malformed (`060325`, `440135` list 4- and 6-digit WDIDs); three dams and eight livestock filings name no water district.

**Cross-checked against the National Inventory of Dams** (#146; `data/audit/nid_crosscheck.csv`, informational). Each live run streams the U.S. Army Corps of Engineers NID national CSV (`nid.sec.usace.army.mil/api/nation/csv`, public, no key) and keeps only the Colorado rows and person-free columns. The NID lists private owners' names, which are never saved. On 2026-12-09:
- **1,936 DWR dams matched an NID record**: 1,694 jurisdictional and 242 that DWR classes as *non*-jurisdictional but the NID lists as state-regulated. 1,805 matched on DWR's `damId`, which the NID carries as its agency id; 119 matched on `nidFederalId`; and 12 embankments of dam complexes (Horsetooth, Carter Lake, Marys Lake and others), which DWR files under the main dam's id, matched the one NID record under that id whose name agrees. No DWR `nidFederalId` pointed to a different dam than the one the `damId` match found.
- **471 `nidFederalId`s are not in the NID.** 210 belong to breached, abandoned or never-built dams. Of the 261 active ones, 8 are high or significant hazard, including the new Chimney Hollow dams.
- **49 Colorado NID records match no DWR dam.** They are mostly federal (Forest Service 16, Reclamation 12, mine tailings 6), and 15 of them are dikes or other associated structures the NID lists separately.
- **Disagreements among the matched pairs:** hazard class 41 (19 High in DWR / Significant in the NID); EAP status 20; dam height 70 and normal storage 110 (beyond 5%); location over 1 km 19; name 9.

These figures came from the 2026-12-09 data.colorado.gov mirrors of DWR's inventories, because the DWR REST quota was used up that day. The data dictionary has the details.

## Design reviews are snapshotted, not lost

The Active Design Review lists projects under review plus those approved or rejected in the last 45 days, then drops them. A live run writes `data/processed/snapshots/design_review_<YYYY-MM-DD>.csv` (exclusive-create; never rewritten), and the monthly refresh's `persist-snapshots` job commits it. Monthly runs (at most 31 days apart) sit inside the 45-day window, so consecutive snapshots overlap and no decided project falls between them. `dam_safety.snapshots.history()` stacks them. The first snapshot is 2026-12-09.

The design review is a list of projects (dam, project type, design firm, received/approved/rejected dates, status), not documents. The plans and reports themselves sit in DWR's document system (Laserfiche WebLink), linked from each dam's `moreInformation` page; indexing them (URLs, checksums, retrieval dates; not the PDFs) is follow-up #145.

## Personal information

Following `docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93), the pipeline never requests the owner and contact columns (`primaryName`, `primaryContact`, `applicantName`; Socrata `primary_name`, `primary_contact`), the State staff columns (`inspector`, `assignedTo`) or the livestock-tank `title`, which is usually the applicant's name (`DALE ASHCRAFT`, `HAROLD WINTER`); this PR added `title` to the GOVERNANCE.md table and to `co_pipeline_core.personal_info`. Every column list goes through `personal_info.check_fields`, and a response carrying an unrequested column fails to parse. A reader can still look up one dam's owner on DWR's own dam page (`moreInformation`).

Kept: `damName` (the dam's official name, the same rule as `structureName` for reservoirs: keep for non-well structures), `designFirm` (the engineering firm of record, acting professionally) and each dam's coordinates as DWR publishes them (no row is a well, so the 0.01° rule does not apply).

## How to run

```bash
uv sync --extra dev
uv run pytest -q                                          # offline (26 tests)
uv run python -m dam_safety.pipeline --mode demo --fresh  # offline smoke run (fixtures)
uv run python -m dam_safety.pipeline --mode live --fresh  # live pull + dated snapshot
```

Exit codes: 0 ok · 1 a table is missing or failed to parse · 3 retrieval produced no raw files. `--no-snapshot` skips the snapshot; `--snapshot` writes one in demo mode.

## License

Code: MIT. Data: DWR REST data is published under the State of Colorado Terms of Service (as-is, no named license; the disclaimer below is required). The data.colorado.gov design-review dataset is marked Public Domain. Attribute both to the Colorado Division of Water Resources.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
