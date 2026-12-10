# Colorado groundwater levels (DWR monitoring wells, level history, geophysical logs)

Colorado Division of Water Resources (DWR) groundwater data, person-free: about **23,000 water-level wells** with their period of record and latest level, the **water-level measurements** themselves, about **6,100 wells with geophysical logs**, and the **aquifer tops and bases picked** from those logs. It supports reporting on Denver Basin decline, the San Luis Valley, and the Ogallala / Republican basin. Part of the [Colorado Water Data Hub](../../README.md); implements issue [#98](https://github.com/CUPIDS-Lab/co-water-data/issues/98).

**Personal information.** `wellName` is often the owner's surname and `contact` names people, so neither is ever requested; nor are the columns that restore a precise location (section, quarters, footage from section lines, the Bureau of Reclamation `locationNumber`). Every request names its columns with `fields=`. Well coordinates are rounded to 0.01° (about 1 km) **except for wells on DWR's published water-level monitoring networks** (`publicationName` set, about 1,800 wells), which keep full precision under the monitoring-network exception in [`GOVERNANCE.md` §Personal information in public agency records](../../docs/governance/GOVERNANCE.md). The code is `co_pipeline_core.personal_info`.

| wellId | division | county | aquifers | publicationName | monitoring_network | latitude | longitude | coord_precision_deg | porStart | porEnd | porCount |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 7 | ARCHULETA | FRUITLAND-PICTURED CLIFFS | WEST SLOPE | True | 37.161107 | -107.315298 | | 1983-05-26 | 2026-09-08 | 43 |
| 5864 | 7 | LA PLATA | | | False | 37.02 | -107.87 | 0.01 | 1973-08-01 | 1985-09-24 | 14 |

*(two rows from the test fixture: a monitoring-network well at full precision, and a rounded well)*

## What's in it

| File | One row per | Key |
|---|---|---|
| `data/processed/wells.csv` | water-level well | `wellId` |
| `data/processed/water-levels.csv` | measurement | `wellId` + `measurementDate` |
| `data/processed/geophysical-log-wells.csv` | well with a geophysical log | `wellId` |
| `data/processed/geophysical-log-picks.csv` | aquifer picked in a log | `wellId` + `aquifer` |
| `data/processed/usgs-crosswalk.csv` | USGS site id carried by a well | `usgsSiteId` |
| `data/processed/provenance.csv` | saved response page | request URL (with its column list), SHA-256 |

Join keys to other datasets: `receipt` / `permit` → [well permits](../well-permits/), `wdid` → DWR structures and [water rights](../water-rights/), `usgsSiteId` → USGS groundwater sites through `usgs-crosswalk.csv` (#155). Columns: [`docs/data-dictionary.md`](docs/data-dictionary.md). What the API does and doesn't allow: [`docs/survey-notes.md`](docs/survey-notes.md).

### Caveats to read first

- **The monthly run carries two years of measurements, not the full record.** DWR lets `wellmeasurements` be filtered only by `wellId` or by a `modified` date within the last two years. The monthly refresh (`--mode live`) takes every well plus the measurements modified in the last 720 days; the full history is one request per well (`--mode history`, about 23,000 requests, `CDSS_API_KEY` needed). `porStart` / `porEnd` / `porCount` on `wells.csv` always describe the full record: 1,028,604 measurements on 2026-12-09, 580,880 of them (56%) at the 1,813 monitoring-network wells, so `--network-only` fetches over half the record in 8% of the per-well requests. The first history pull started on 2026-12-10 with `--network-only` and stopped after 1,166 of 1,813 network wells on DWR's keyed daily *call* limit (`403 "Exceeded Call Limit"`, after about 2,020 keyed calls that day); it resumes with `--no-fresh --vintage 2026-12-10`. At about 2,000 calls a day the full history (about 29,000 calls) needs about 15 keyed days (#155). After three throttled requests in a row the fetch stops asking and lists the skipped wells in `fetch_errors.json`. One monthly run on 2026-12-09 took 16 minutes for 23,000 wells, 6,116 log wells, 52,150 measurements and 294 picks (one 30-day window answered HTTP 500 and was logged; the run exited 2).
- **USGS measurements have one copy here.** Most levels are USGS's, re-served by DWR (`dataSource = USGS`). `water-levels.csv` is their only published copy in the Hub. `usgs-crosswalk.csv` describes USGS's own record for each well's USGS site (site type, aquifer, depth, first and last USGS measurement) without repeating the values. In a random sample of 200 USGS-measured wells, DWR's record held as many measurement days as USGS's at 184 wells (2,855 against 2,852 in all). The audit counts the 526 wells whose USGS record runs past DWR's.
- **`usgsSiteId` locates a well.** A 15-digit USGS site number encodes the site's latitude and longitude to the second, so it places a rounded well to about 50 m. It is published as-is on every well, rounded ones included: it is an authoritative public ID with no name attached, and `GOVERNANCE.md` publishes such IDs to keep joins easy (maintainer decision, [#186](https://github.com/CUPIDS-Lab/co-water-data/issues/186)). For a well with this ID, the 0.01° rounding does not hide its location.
- **Data sources differ.** Most wells are measured by USGS; others by DWR, Colorado State University, municipalities and districts, and some `dataSource` values are report citations (`USGS 2004a`, `CSU 2005`). Compare like with like.
- **Depth vs. elevation.** `depthWaterBelowLandSurface` (feet below ground; negative = above ground, a flowing well) and `elevationOfWater` (feet above sea level) are both published; `delta` is DWR's change from the previous measurement.
- **Rounded wells.** Wells outside the monitoring networks are rounded to 0.01°: fine for basin and aquifer work, too coarse for well-to-stream distances. The audit reports how many 0.01° cells hold a single rounded well.

## How to run

```bash
cd pipelines/groundwater
uv sync --extra dev
uv run pytest -q                                      # 29 tests, offline
uv run python -m groundwater.pipeline --mode demo     # offline: fixtures → clean → audit
uv run python -m groundwater.pipeline --mode live     # wells + last two years of changes (~65 DWR + ~210 USGS calls)
CDSS_API_KEY=... uv run python -m groundwater.pipeline --mode history                 # full record
uv run python -m groundwater.pipeline --mode history --network-only                   # ~1,800 network wells
uv run python -m groundwater.pipeline --mode history --no-fresh --vintage 2026-12-09  # resume
uv run python -m groundwater.pipeline --mode live --levels-base history/water-levels.csv  # monthly window merged onto a history vintage
```

The key is sent in the `Token` header, never in a URL. The USGS cross-walk needs no key; an optional `USGS_API_KEY` goes only to USGS, in the `X-Api-Key` header. Errors are logged to `data/audit/fetch_errors.json` and the run continues.

## How to load

```python
import pandas as pd
wells = pd.read_csv("data/processed/wells.csv")
levels = pd.read_csv("data/processed/water-levels.csv", parse_dates=["measurementDate"])
denver = wells[wells.aquifers.str.contains("ARAPAHOE|DENVER|LARAMIE", na=False)]
series = levels[levels.wellId.isin(denver.wellId)].pivot_table(
    index="measurementDate", columns="wellId", values="depthWaterBelowLandSurface")
```

## Archive & DOI (Dataverse)

The deposit kit is in [`dataverse/`](dataverse/DEPOSIT.md). It keeps one dataset (one DOI) and adds a new **draft** version per deposit (the first deposit, `--create`, makes the dataset; #200), and publishes only with `--publish`; CI validates it with `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish`.

## License

- **Code:** MIT.
- **Data:** DWR groundwater data are public "as-is" under the State of Colorado's Terms of Service; the processed dataset is released CC-BY-4.0. Per-source license is recorded in `provenance.csv`.

## State of Colorado data disclaimer

This dataset redistributes data published by the State of Colorado (Colorado Division of Water Resources / CDSS). The State's [Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) (retrieved 2026-12-09) require anything that incorporates, uses or redistributes the data to carry this disclaimer, verbatim:

> The data presented here may have been modified, processed, or incorporated into other data, products, or analyses, and may differ from the original source data obtained from the State of Colorado. The State of Colorado has not verified the appropriateness or accuracy of the data's use for this purpose.
>
> THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
>
> The source data is subject to change as corrections, modifications, and updates are made. Use of the data is at one's own risk.
