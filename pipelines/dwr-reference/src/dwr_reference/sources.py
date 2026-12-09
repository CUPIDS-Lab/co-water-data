"""What to download: one artifact per REST table and one per boundary layer.

``discover`` is cheap (builds URLs from ``sources.yaml``, no I/O). ``fetch.py``
downloads; ``parsers.py`` reads the saved files offline.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from co_pipeline_core import personal_info

from dwr_reference import config

REST, GIS = "dwr_rest", "dwr_gis"


@dataclass
class Artifact:
    """One downloadable unit from upstream."""

    source: str          # dwr_rest | dwr_gis
    name: str            # table name (REST) or layer name (GIS)
    url: str
    local_path: Path
    license: str
    vintage: str = "current"
    metadata: dict = field(default_factory=dict)


def rest_url(base_url: str, path: str, fields: list[str], page_size: int) -> str:
    """The REST request for one table: JSON, the named fields only, one page."""
    q = {"format": "json", "fields": ",".join(fields), "pageSize": page_size}
    return f"{base_url.rstrip('/')}/{path.strip('/')}/?{urlencode(q, safe=',')}"


def discover(tables: set[str] | None = None, cfg: dict | None = None) -> Iterator[Artifact]:
    """Yield every artifact (or only those named in ``tables``: REST table or GIS layer names)."""
    cfg = cfg or config.load_sources_config()
    rest, gis = cfg[REST], cfg[GIS]
    for name, spec in rest["tables"].items():
        if tables and name not in tables:
            continue
        yield Artifact(
            source=REST, name=name,
            # GOVERNANCE.md rule 1/2 (#93): refuse to request a person-identifying column
            url=rest_url(rest["base_url"], spec["path"],
                         personal_info.check_fields(spec["fields"]), rest["page_size"]),
            local_path=config.REST_DIR / f"{name}.json", license=rest["license"],
            metadata={"fields": list(spec["fields"]), "endpoint": spec["path"]})
    for layer, spec in gis["layers"].items():
        if tables and layer not in tables:
            continue
        yield Artifact(
            source=GIS, name=layer, url=f"{gis['base_url'].rstrip('/')}/{spec['file']}",
            local_path=config.GIS_DIR / spec["file"], license=gis["license"],
            metadata={"title": spec["title"],
                      "source_last_updated": spec.get("source_last_updated", "")})
