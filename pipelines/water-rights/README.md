# Colorado water rights (net amounts + decree transactions)

Who holds the river: a tidy, documented, reproducible copy of the **Colorado Division of Water Resources (DWR) water-rights tabulation**, liberated from the CDSS REST API into three related tables. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#95](https://github.com/CUPIDS-Lab/co-water-data/issues/95) under the DWR epic [#104](https://github.com/CUPIDS-Lab/co-water-data/issues/104). A thin domain package over the shared [`co_pipeline_core`](../_core/README.md).

| table | one row per | key | rows statewide (per #95) |
|---|---|---|---|
| `data/processed/net-amounts.csv` | net-amount right: the current decreed amount at a structure and priority | `right_id` (natural key `wdid` + `admin_number` + `order_number` + `unit`) | ~173,000 |
| `data/processed/transactions.csv` | decree transaction: one court action (adjudication, change, transfer, alternate point, abandonment, ...) | `transaction_id` (joins net amounts on `wdid` + `admin_number` + `order_number`) | ~311,000 |
| `data/processed/structures.csv` | structure (ditch, reservoir, well, ...), with DWR division and district names (#122) | `wdid` | |
| `data/processed/provenance.csv` | saved response page | `source` + `vintage` | |

This is **not a time series**, so it does not use the long `(source, site_id, datetime, variable)` shape of the sibling pipelines. Full column definitions: [`docs/data-dictionary.md`](docs/data-dictionary.md).

## The caveats to read first

- **Seniority is the admin number, not the appropriation date.** The smaller the `admin_number`, the more senior the right; compare only within one water division. A right adjudicated late is junior to everything adjudicated before it, whatever its appropriation date (the postponement doctrine). The arithmetic, with a worked example from this data, is in [`docs/data-dictionary.md`](docs/data-dictionary.md#priority-the-admin-number) and `water_rights.priority`; the background is [`docs/reference/colorado-water/01-foundations.md`](../../docs/reference/colorado-water/01-foundations.md) §8.
- **Units differ by row.** In net amounts, `unit` is `cfs` (a flow rate, direct-flow rights) or `af` (acre-feet, a volume, storage rights). Never sum across units. A right decreed both as a rate and a volume is two rows. In transactions, the rate (`rate_cfs`) and the volume (`volume_af`) are separate columns.
- **Absolute vs. conditional.** `net_absolute` has been put to beneficial use; `net_conditional` is a placeholder priority for a project still being built. "APEX" amounts are alternate-point/exchange amounts and duplicate water already counted at the original point; don't add them to the totals.
- **A decreed amount is a ceiling, not a diversion.** What a structure actually diverts is in DWR's diversion records (issue #97).
- **Personal information (#93).** Well names are dropped and well coordinates are rounded to 0.01° (about 1 km), per [GOVERNANCE.md](../../docs/governance/GOVERNANCE.md#personal-information-in-public-agency-records). Look a single right up on DWR's own site if you need its owner.

## How to run

```bash
cd pipelines/water-rights
uv sync --extra dev
uv run pytest -q                                            # 38 tests, offline
uv run python -m water_rights.pipeline --mode demo --fresh  # offline smoke test (fixtures)
uv run python -m water_rights.pipeline --mode live --fresh --water-districts 6   # one district (Boulder Creek)
uv run python -m water_rights.pipeline --mode live --fresh  # statewide, by division
```

The statewide pull pages through each of the seven water divisions for both endpoints (about 20 calls and about 485,000 rows). That fits the **anonymous** daily allowance (1,000 calls, 600,000 rows) only once a day, so set `CDSS_API_KEY` (environment, or a git-ignored `dwr_api.json` holding `{"CDSS_API_KEY": "..."}`) for repeated runs. The key is optional and is sent in the `Token` header, never in a URL. A 403 (daily limit used up) stops the run; `--no-fresh` resumes it the next day without re-fetching saved pages. Exit codes: 0 ok, 1 zero rows, 3 no raw files, 4 some partitions failed (outputs written but incomplete).

Each live run is a **dated snapshot**: the `vintage` column and the `data/original/<source>/<YYYY-MM-DD>/` directory are the retrieval date (UTC). The monthly CI refresh keeps each snapshot as a workflow artifact (and, once wired, a Dataverse version), so net-amount changes can be traced by diffing snapshots; decree history itself is the transactions table.

## How to load

```python
import pandas as pd
ids = {"wdid": str, "associated_wdid": str, "plan_wdid": str, "gnis_id": str, "priority_number": str}
net = pd.read_csv("data/processed/net-amounts.csv", dtype=ids)
st = pd.read_csv("data/processed/structures.csv", dtype=ids)
# the 10 most senior direct-flow rights in Division 1 (South Platte), with names
d1 = net[(net.division == 1) & (net.unit == "cfs")].nsmallest(10, ["admin_number", "order_number"])
d1.merge(st[["wdid", "structure_name", "structure_type", "water_source"]], on="wdid")
```

More recipes: [`docs/recipes.md`](docs/recipes.md).

## License

- **Code:** MIT.
- **Data:** DWR water-rights data are public "as-is" under the State of Colorado's Terms of Service (no named license, mandatory disclaimer below); the harmonized dataset is released CC-BY-4.0. The per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.

## Not in this build

- **CWCB instream-flow rights** (Socrata `kzsx-aqy6`, CWCB-owned): optional in #95, not pulled. Instream-flow rights already appear in the DWR tabulation as `Minimum Flow` structures.
- **Decoding `plan_type` codes `E`, `P` and `0`** (858 of 69,735 plan rows on 2026-12-09). No published legend gives their meaning, so they stay undecoded in `data/lookups/plan-types.csv` and `plan_type_decoded` is null on those rows (#143). `A` (augmenting) and `R` (replacing) are decoded from the State's CDSS HydroBase library; `adjudication_type` is decoded from DWR's Transactions data dictionary (`adjudication_type_decoded`).
