"""Colorado DWR reference tables and boundaries (issue #94).

Liberates the code lists every other DWR dataset joins through: the 15 DWR REST
``referencetables/*`` (water divisions and districts, counties, designated basins,
groundwater management districts, station flags, telemetry parameters, diversion
record codes ...), the stream network (``analysisservices/watersourcerouteframework``:
which stream joins which, at what stream mile), and the attribute tables of the
four CDSS boundary shapefiles (divisions, districts, designated basins, groundwater
management districts), whose zips are archived byte-for-byte with checksums.

The output is committed as versioned lookups in ``data/lookups/`` and read by every
pipeline through ``co_pipeline_core.reference``.
"""
__version__ = "0.1.0"
