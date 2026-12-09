# AGENTS.md — well-permits pipeline

Read this before touching the pipeline. It implements issue [#99](https://github.com/CUPIDS-Lab/co-water-data/issues/99): a **dated archive snapshot** of Colorado well permits with **personal fields removed**. It is a thin domain package over `co_pipeline_core` (`../_core/`).

## The rule that shapes everything: no personal information

Well permits are the highest personal-information risk in the DWR inventory: about 650,000 mostly residential wells, each with an owner's name, a home address and coordinates. `docs/governance/GOVERNANCE.md` §Personal information in public agency records (#93) sets the rule; `co_pipeline_core.personal_info` (#115) is its code. Here:

1. **Never fetch personal columns.** Every request names its columns: `fields=` on DWR REST (`sources.WELLPERMIT_FIELDS`), `$select=` on Socrata (`sources.FINAL_PERMIT_SELECT`). Both lists are wrapped in `personal_info.check_fields`, so importing `sources` fails if someone adds `contactName`, `physicalAddress`, `parcelName`, `utmX`, `section`, `claimant`, a Socrata alias like `address` or `location`, and so on. The parsers also run `drop_personal` as a safety net. Never fetch a page without `fields=`, even to "just look": the requests cache and `data/original/` would keep it.
2. **Round coordinates to 0.01°** in `clean.build_permits` (`generalize_coords`); `coord_precision_deg` is always 0.01. Well permits are not a public monitoring network, so no row is exempt.
3. **Report the residual risk.** The audit prints the number of 0.01° cells holding exactly one well; a reviewer reads it before a Dataverse release (`dataverse/DEPOSIT.md`).
4. **Free text is not fetched** (`comment` on final permits, `actionComment` in the action history): it has not been reviewed for names. The action history is fetched with `sources.ACTION_FIELDS` only (`receipt`, `permit`, `actionName`, `actionDate`), and owner-change actions are skipped.
5. Licensed contractors acting professionally (`driller`, `drillerLic`, `pumpInstaller`, `pumpLic`) are kept, per the GOVERNANCE.md table, even though `driller` often names the licensee in parentheses.

`tests/test_personal_info.py` (copied from `_core/templates/`) enforces 1 and 2 offline.

## Quickstart

```bash
uv sync --extra dev
uv run pytest -q                                      # offline
uv run python -m well_permits.pipeline --mode demo    # offline: fixtures → clean → audit → publish
uv run python -m well_permits.pipeline --mode live    # monthly CI: count check only, no permit rows
CDSS_API_KEY=... uv run python -m well_permits.pipeline --mode snapshot   # the full dated pull
```

## Modes, and why the monthly refresh doesn't re-pull

#99 asks for a dated snapshot, not a monthly refresh. The CI matrix runs every pipeline's `--mode live` monthly, so `live` here is deliberately cheap: seven one-row REST calls and one aggregate Socrata query that refresh the count reconciliation. `snapshot` is the full pull, run by a maintainer and deposited to Dataverse as a new version. `data/original/<source>/<snapshot_date>/` keeps each snapshot's raw pages separate.

## Layout

| Path | Responsibility |
|---|---|
| `src/well_permits/sources.py` | The person-free column lists; URL builders (REST by receipt prefix or division; Socrata); `discover` |
| `src/well_permits/fetch.py` | The only writer to `data/original/`: page walking, 404 = no records, 403 retried, errors logged to `data/audit/fetch_errors.json`; `fetch_counts` |
| `src/well_permits/parsers/dwr_rest.py`, `parsers/socrata.py`, `parsers/dwr_action.py` | Saved page → typed frame with exactly the fetch columns (the action parser adds the partition's `division`) |
| `src/well_permits/clean.py` | Concatenate, collapse duplicate rows, round coordinates, stamp `source` / `snapshot_date` / `run_id`, add the DWR division / district names (`with_reference_names`, from `co_pipeline_core.reference`, #122), validate, write the CSVs and `provenance.csv` |
| `src/well_permits/schema.py` | Published column lists and pandera contracts |
| `src/well_permits/audit.py` | Count reconciliation (REST vs Socrata `wumm-7awb`), snapshot summary with the personal-information checks |
| `src/well_permits/pipeline.py` | CLI: `demo` / `live` / `snapshot` |
| `data/lookups/sources.yaml` | Endpoints, page size, receipt prefixes, divisions |
| `docs/survey-notes.md` | What the APIs return (checked 2026-12-09) |
| `docs/data-dictionary.md` | Every published column |
| `dataverse/` | Deposit kit; `DEPOSIT.md` has the pre-publication review |

## Design decisions

- **REST is the source of record** (it can select columns, and it is where DWR edits land). Socrata `wumm-7awb` is used only for an aggregate count.
- **Partition by receipt prefix, not division.** About 2,700 records have no water division; a `division=` query can't return them. `receipt=0*` … `9*`, `A*` … `Z*` covers every receipt; an unused prefix costs one 404. `0*` is about 345,000 rows (7 pages), `9*` about 156,000.
- **Duplicate rows collapse.** DWR returns one row per contact; without the contact columns they are identical, so `clean` drops exact duplicates (twice: before and after rounding). The remaining key is `receipt` + `locationType`; the audit counts any rows that still share it.
- **Final permits have no coordinates.** Their location is only UTM / PLSS section / footage / a `location` point, all dropped by the rule.
- **Receipt padding is stripped** (`"0000023 "` → `0000023`).
- **The action history is swept by window (#140).** `wellpermitactionhistory` answers only a query with an area, one `actionName` and `min-`/`max-actionDate`. `sources.action_windows` starts one window per division × action name (action names from the shared `permitactionname` reference table, #94), from 1850-01-01 to the day after the snapshot. `fetch.fetch_actions` fetches each window's pages. If DWR answers HTTP 500 or doesn't answer within `request_timeout`, the window is deleted and its two halves are queued, down to 31 days. A 403 that survives the retries stops the sweep (`--no-fresh` resumes). Page files are named `div<d>_<action-slug>_<start>-<end>_pNNN.json`, so provenance can rebuild each URL. Only `receipt`, `permit`, `actionName` and `actionDate` are requested. The endpoint repeats every permit column, including contacts, and `actionComment` is unreviewed free text.
- **Owner-change actions are not fetched.** "Change in Owner Name / Mailing Address" (`exclude_actions` in `sources.yaml`) dates a change of owner. It says nothing about the well and would publish a household's sale date by permit.
- **Actions dedupe like permits.** DWR repeats an action once per contact (Division 6 "Permit Issued": 14,860 raw rows, 13,693 distinct). `actionDate` is published as the local calendar date DWR wrote. The audit checks every action's `receipt` against `well-permits.csv`.

## Limits

- Anonymous DWR access allows 1,000 calls and 600,000 rows a day per IP, shared with every other process on that IP; a full snapshot is about 680,000 raw rows. Set `CDSS_API_KEY` (sent in the `Token` header by the shared session, never in a URL), or split: `--prefixes 0` one day, then `--no-fresh --vintage <first day> --prefixes 123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ` the next.
- A 403 after retries is logged, not fatal; the count reconciliation then flags the divisions that came back short. Don't deposit a snapshot that has a short division.
- A 50,000-row page is tens of MB of JSON; `REQUEST_TIMEOUT` is 300 s.

## References

- DWR REST help: https://dwr.state.co.us/Rest/GET/Help/Api/GET-api-v2-wellpermits-wellpermit
- Socrata mirrors: https://data.colorado.gov/d/wumm-7awb (permits), https://data.colorado.gov/d/4rcf-bncv (final permits)
- `docs/governance/GOVERNANCE.md` §Personal information in public agency records; `pipelines/_core/README.md`
