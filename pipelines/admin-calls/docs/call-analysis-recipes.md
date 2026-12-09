# Call-analysis recipes

Worked recipes for the questions stories ask of the call data. The helpers live in
`src/admin_calls/analysis.py` and are tested in `tests/test_analysis.py`.

```python
import pandas as pd
from admin_calls import analysis

calls = pd.read_csv("data/processed/admin-calls.csv",
                    dtype={"location_wdid": str, "priority_wdid": str,
                           "bounding_wdid": str, "priority_number": str})
```

## 1. How many days a year was the call on, per stream?

```python
days = analysis.call_days_per_year(calls, by=("division", "water_source"), as_of="2026-12-08")
days[days.water_source == "BIG THOMPSON RIVER"].tail()
```

A call is "on" for each local calendar day from `set_date` up to, but not including,
`released_date`; a call set and released on the same day counts one day; a call still in
effect counts through `as_of`. Overlapping calls on the same stream are merged first, so a
day is counted once however many calls were on. Only `CALL` records count by default
(`call_types=None` counts every type). A call spanning New Year is split across the two
years.

## 2. How many days a year was one water right out of priority?

A right is out of priority on a day when a call by a **more senior** right (a smaller
`priority_admin_number`) is on in its reach.

```python
# A right on the Cache la Poudre with admin number 20000.00000 (appropriated 1904-10-04)
analysis.days_out_of_priority(calls, water_source="CACHE LA POUDRE RIVER",
                              admin_number=20000.0, as_of="2026-12-08")
```

Caveats before publishing a number:

- **Reach.** A call curtails juniors **upstream** of the calling structure (`location_wdid`)
  and, when `bounding_wdid` is set, below the bounding structure. This recipe counts every
  call on the named stream, so it overcounts for a right downstream of the caller.
- **Tributaries and main stems.** A call on the main stem also reaches rights on its
  tributaries, which carry a different `water_source`; a call on a tributary does not reach
  the main stem. Add the main-stem calls for a tributary right.
- **Futile calls and authorizations.** A `FUTILE CALL` or an `AUTHORIZED DIVERSION` can let a
  junior keep diverting; they are excluded here.
- **The authoritative answer** for one structure is DWR's
  `analysisservices/callanalysisbywdid` (per WDID, per date range), which applies the stream
  network. Use this recipe to find the story; confirm the number there.

## 3. Which right was calling on a given day?

```python
day = "2024-08-15"
on = calls[(calls.set_date <= day) & (calls.released_date.isna() | (calls.released_date > day))]
on[on.call_type == "CALL"][["division", "water_source", "location_structure_name",
                            "priority_structure_name", "priority_admin_number", "priority_date"]]
```

For a day on or after 2026-12-08, read the archived snapshot instead: it is what DWR's
active list showed that day, before any later edit.

```python
from admin_calls import archive
snap = archive.load_archive()
snap[snap.snapshot_date == "2026-12-08"]
```

## 4. Decode an admin number

```python
from admin_calls.schema import admin_number_dates
admin_number_dates(26302.23953)   # ('1922-01-05', '1915-08-01'): adjudication, appropriation
```
