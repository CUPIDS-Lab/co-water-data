"""Read the irrigated-lands layers of a CDSS geodatabase zip, attributes only.

GDAL's OpenFileGDB driver (bundled in the ``pyogrio`` wheel; no system GDAL) reads
the geodatabase straight from the zip through ``/vsizip/``. Geometry is never read:
the published tables carry no parcel shape or location. Only the configured columns
are read, and only from layers named ``<prefix>_Irrig_<year>``; the zips' other
layers (well points with ``WELL_NAME``, ditch points, model grids, soils, native
vegetation) are not opened.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pandas as pd
import pyogrio
import pyogrio.raw
from co_pipeline_core import personal_info

#: Parcel identifiers the rule-2 helper does not name but that also identify a parcel:
#: MASTER_ID links one parcel across years and to the ditch and well tables. Never read.
PARCEL_IDS = ("PARCEL_ID", "MASTER_ID")


def find_gdb(zip_path: Path) -> str:
    """The ``.gdb`` folder inside a zip (at the root or nested one folder down)."""
    with zipfile.ZipFile(zip_path) as zf:
        gdbs = sorted({n.split(".gdb/")[0] + ".gdb" for n in zf.namelist() if ".gdb/" in n})
    if len(gdbs) != 1:
        raise ValueError(f"{zip_path.name}: expected one .gdb, found {gdbs}")
    return gdbs[0]


def vsi_path(zip_path: Path) -> str:
    return f"/vsizip/{Path(zip_path).resolve()}/{find_gdb(zip_path)}"


def irrig_layers(zip_path: Path, pattern: str) -> list[tuple[str, int]]:
    """``(layer, year)`` for every irrigated-lands layer, sorted by year."""
    rx = re.compile(pattern)
    out = []
    for name, _geom in pyogrio.list_layers(vsi_path(zip_path)):
        m = rx.match(str(name))
        if m:
            out.append((str(name), int(m.group(1))))
    return sorted(out, key=lambda t: (t[1], t[0]))


def layer_fields(zip_path: Path) -> dict[str, list[str]]:
    """Every layer's field names (metadata only, no rows)."""
    path = vsi_path(zip_path)
    return {str(name): list(pyogrio.read_info(path, layer=name)["fields"])
            for name, _ in pyogrio.list_layers(path)}


def personal_fields(zip_path: Path) -> dict[str, list[str]]:
    """``{field: [layers]}`` for the fields rule 2 drops, plus the parcel ids: what the
    zip holds that this pipeline does not read (reported in the audit)."""
    found: dict[str, list[str]] = {}
    for layer, fields in layer_fields(zip_path).items():
        bad = personal_info.personal_columns(fields) + [f for f in fields if f in PARCEL_IDS]
        for f in dict.fromkeys(bad):
            found.setdefault(f, []).append(layer)
    return found


def read_layer(zip_path: Path, layer: str, columns: list[str]) -> pd.DataFrame:
    """The selected attribute columns of one layer (a column the layer lacks is blank)."""
    path = vsi_path(zip_path)
    have = set(pyogrio.read_info(path, layer=layer)["fields"])
    cols = [c for c in personal_info.check_fields(columns) if c in have]
    meta, _fids, _geom, data = pyogrio.raw.read(path, layer=layer, columns=cols,
                                                read_geometry=False)
    df = pd.DataFrame({f: pd.Series(v) for f, v in zip(meta["fields"], data, strict=True)})
    return df.reindex(columns=columns)


def read_archive(zip_path: Path, columns: list[str], pattern: str) -> pd.DataFrame:
    """Every irrigated-lands layer of one zip, stacked, with ``layer`` and ``layer_year``."""
    frames = []
    for layer, year in irrig_layers(zip_path, pattern):
        df = read_layer(zip_path, layer, columns)
        df.insert(0, "layer_year", year)
        df.insert(0, "layer", layer)
        frames.append(df)
    if not frames:
        raise ValueError(f"{Path(zip_path).name}: no layer matches {pattern}")
    return pd.concat(frames, ignore_index=True)
