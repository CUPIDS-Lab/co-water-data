"""What to download: one artifact per CDSS irrigated-lands zip.

``discover`` is cheap (builds URLs from ``sources.yaml``, no I/O). The attribute
column list passes through ``co_pipeline_core.personal_info.check_fields``, so a
person's name or a parcel identifier can't be read by editing the YAML (GOVERNANCE.md
rule 1, #93).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from co_pipeline_core import personal_info

from irrigated_lands import config

GIS = "gis"


@dataclass
class Artifact:
    """One downloadable zip from upstream."""

    source: str
    name: str            # div1 | div2 | div3 | republican | republican_shapefiles
    file: str
    url: str
    title: str
    extract: bool        # read the irrigated-lands layers (False: archive the checksum only)
    local_path: Path     # the person-free attribute extract (data/original/parcels/)
    license: str
    vintage: str = "current"
    metadata: dict = field(default_factory=dict)


def columns(cfg: dict | None = None) -> list[str]:
    """The attribute columns read from every irrigated-lands layer, checked for rule 2."""
    cfg = cfg or config.load_sources_config()
    return personal_info.check_fields(list(cfg[GIS]["columns"]))


def layer_pattern(cfg: dict | None = None) -> str:
    cfg = cfg or config.load_sources_config()
    return cfg[GIS]["layer_pattern"]


def discover(names: set[str] | None = None, cfg: dict | None = None) -> Iterator[Artifact]:
    """Yield every artifact (or only those named in ``names``)."""
    cfg = cfg or config.load_sources_config()
    gis = cfg[GIS]
    cols = columns(cfg)
    for name, spec in gis["archives"].items():
        if names and name not in names:
            continue
        yield Artifact(
            source=GIS, name=name, file=spec["file"],
            url=f"{gis['base_url'].rstrip('/')}/{spec['file']}", title=spec["title"],
            extract=bool(spec.get("extract", True)),
            local_path=config.PARCELS_DIR / f"{name}.csv", license=gis["license"],
            metadata={"columns": cols, "layer_pattern": gis["layer_pattern"]})
