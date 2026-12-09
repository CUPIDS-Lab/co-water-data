"""Colorado administrative calls liberation pipeline.

Liberates the Colorado Division of Water Resources' **administrative calls** — the
record of when a senior water right "placed a call" and junior rights upstream were
curtailed — from the DWR REST API into tidy, documented CSVs. Two products:

- the **call history** (``administrativecalls/historical``): every call since
  1950, one row per call, keyed on ``call_number``;
- the **daily archive of active calls** (``administrativecalls/active``): DWR
  overwrites the active list in place, so a dated, append-only snapshot taken each
  day is the only record of what was in effect on a given day.

Implements issue #96 of the Colorado Environmental Data Hub. A thin domain package
over the shared ``co_pipeline_core`` library.
"""
__version__ = "0.1.0"
