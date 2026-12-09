"""Colorado water-rights liberation pipeline.

Liberates the Colorado Division of Water Resources (DWR) water-rights tabulation
from the CDSS REST API into three tidy tables: one row per **net-amount right**
(the current decreed amount at each structure and priority), one row per **decree
transaction** (each court action that created, changed, transferred or abandoned
part of a right), and a **structure** dimension keyed by WDID. Implements issue
#95 of the Colorado Environmental Data Hub (epic #104).

A thin domain package over ``co_pipeline_core``. Unlike the sibling pipelines this
is not a time series, so it keeps its own table schemas and cleanup step; it uses
the core for configuration, provenance, retries, progress, raw profiling and the
State of Colorado disclaimer. Personal information is minimized at collection
(issue #93): see ``water_rights.privacy``.
"""
__version__ = "0.1.0"
