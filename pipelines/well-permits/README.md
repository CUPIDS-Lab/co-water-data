# Colorado well permits (dated, person-free snapshot)

A dated archive snapshot of every **Colorado water-well permit and application** in the Colorado Division of Water Resources (DWR) database, about 650,000 rows, plus the **Colorado Ground Water Commission final permits** for designated-basin wells (about 7,050). It supports reporting on exurban well growth and on permitting in over-appropriated basins. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#99](https://github.com/CUPIDS-Lab/co-water-data/issues/99).

**No personal information.** Well permits are the highest personal-information risk in the DWR inventory: each record names an owner and a home address. This pipeline never fetches those columns. Every request names its columns (`fields=` on DWR REST, `$select=` on Socrata), so owner, contact, address and parcel columns never reach the raw cache, and well coordinates are rounded to 0.01° (about 1 km) before anything is published. The rule is [`GOVERNANCE.md` §Personal information in public agency records](../../docs/governance/GOVERNANCE.md); the code is `co_pipeline_core.personal_info`. One permit's owner can still be looked up on DWR's own site from its receipt number; this dataset does not rebuild that lookup in bulk.

| source | snapshot_date | receipt | permit | permitCurrentStatusDescr | permitCategoryDescr | division | county | latitude | longitude | coord_precision_deg | datePermitIssued |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dwr_wellpermit | 2026-12-09 | 0000023 | 1987001-AB | Well Abandoned | Unknown | 7 | LA PLATA | 37.26 | -107.88 | 0.01 | |

*(an illustrative row from the test fixture; run the pipeline for a snapshot)*

## What's in it

| File | Rows | One row per |
|---|---|---|
| `data/processed/well-permits.csv` | about 650,000 | permit or application *location record* (`receipt` + `locationType`; a permit can have an application location and a construction-report location) |
| `data/processed/final-permits.csv` | about 7,050 | Ground Water Commission final permit (`permit_no` + `permit_suf`) |
| `data/processed/permit-actions.csv` | about 1.3 million (estimated) | action on a permit: application received, permit issued, well constructed, pump installed, plugged, inspected (`receipt` + `actionName` + `actionDate`) |
| `data/processed/provenance.csv` | one per saved page | source URL (with its column list), retrieval time, SHA-256, license |

Columns and their meanings: [`docs/data-dictionary.md`](docs/data-dictionary.md). What the sources do and don't return: [`docs/survey-notes.md`](docs/survey-notes.md).

### Caveats to read first

- **A snapshot, not a series.** Each run is a dated picture of the permit database (`snapshot_date`). Status, dates and locations change as DWR processes records; compare snapshots, don't append them.
- **Coordinates are generalized.** `latitude` / `longitude` are rounded to 0.01° (`coord_precision_deg = 0.01`): fine for county, basin, aquifer and well-density work, too coarse for well-to-stream distances. The audit reports how many 0.01° cells hold exactly one well.
- **REST and the Socrata mirror differ by 2,351 rows** (2026-12-09). The mirror `wumm-7awb` carries 2,704 rows with no water division, which a REST query by division can't return, and REST carries 353 more rows within divisions (records added since the mirror's last refresh). REST is the source of record here. Each run re-checks the counts (`data/audit/count-reconciliation.md`).
- **Final permits have no coordinates.** The Socrata dataset locates them only by UTM, PLSS section and footage, which the rule drops; they keep county, division, district, township and range.
- **The action history leaves out owner changes.** DWR's "Change in Owner Name / Mailing Address" action records a change of owner, not anything about the well, so it is not fetched (225,876 rows statewide on 2026-12-09). Actions of permits with no water division are not reachable, because DWR requires an area filter on this endpoint ([#140](https://github.com/CUPIDS-Lab/co-water-data/issues/140)).

## How to run

```bash
cd pipelines/well-permits
uv sync --extra dev
uv run pytest -q                                   # 25 tests, offline
uv run python -m well_permits.pipeline --mode demo # offline: fixtures → clean → audit
uv run python -m well_permits.pipeline --mode live # cheap count check (the monthly CI job)
CDSS_API_KEY=... uv run python -m well_permits.pipeline --mode snapshot   # the full dated pull
```

The permit table is about 16 requests of up to 50,000 rows. The action history adds at least 1.4 million raw rows in roughly 150 requests (70 division × action-name windows, plus pages and any window splits); Division 1 alone is about 620,000 rows. Anonymous DWR access allows 600,000 rows a day, so set `CDSS_API_KEY` (sent in the `Token` header, never in a URL). Without a key, split the pull over several days: `--mode snapshot --sources dwr_wellpermit,gwc_final_permits --prefixes 0` on the first day, then `--no-fresh --vintage <first day>` runs for the remaining prefixes and for `--sources dwr_permitaction --divisions 2,3` and so on. `--divisions` limits only the action-history sweep. Errors are logged to `data/audit/fetch_errors.json` and the reconciliation flags a division that came back short.

The monthly CI refresh runs `--mode live`, which fetches no permit rows: it refreshes the REST-vs-Socrata count check so drift since the last snapshot is visible. A maintainer runs `--mode snapshot` deliberately and deposits it to Dataverse as a new dated version.

## How to load

```python
import pandas as pd
permits = pd.read_csv("data/processed/well-permits.csv", dtype={"receipt": str, "permit": str, "wdid": str},
                      parse_dates=["datePermitIssued", "dateWellCompleted"])
residential = permits[permits.permitCategoryDescr == "Residential"]
per_year = residential.groupby(residential.datePermitIssued.dt.year).receipt.nunique()
```

## Archive & DOI (Dataverse)

The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md). It keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`; CI validates it with `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`.

## License

- **Code:** MIT.
- **Data:** DWR well-permit data are public "as-is" under the State of Colorado's Terms of Service; the Ground Water Commission final permits are marked Public Domain on data.colorado.gov. The processed dataset is released CC-BY-4.0. Per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
