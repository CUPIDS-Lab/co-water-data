"""Colorado DWR telemetry: every station parameter beyond discharge and storage (issue #100).

Liberates the daily values of every active DWR telemetry series (gage height,
precipitation, air and water temperature, water level, conductivity, pH, dissolved
oxygen, turbidity, the extra discharge channels, discharge at diversion structures …)
that no other Hub pipeline already publishes, from
``telemetrystations/telemetrytimeseriesday``, scoped by a committed series seed built
from ``telemetrystationdatatypes``; plus one-time archive snapshots of the field
discharge measurements, rating tables and shift curves that show how DWR computes
flow from stage.
"""
__version__ = "0.1.0"
