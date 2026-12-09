"""Colorado DWR structures and diversion records (issue #97).

Liberates who diverted how much, through which ditch, canal, pipeline or tunnel: the
DWR structures master list (``structures``), the water classes that say where the
water came from and what it was used for (``structures/divrec/waterclasses``), and the
annual, monthly and (optionally) daily diversion records (``divrecyear`` /
``divrecmonth`` / ``divrecday``), harmonized on ``wdid`` + ``waterClassNum``. The
default scope for the records is the committed conveyance seed: every structure DWR
classifies as a diversion station on its telemetry network (the conveyances #76
deferred out of streamflow), which also gets a telemetry-vs-records cross-check.
"""
__version__ = "0.1.0"
