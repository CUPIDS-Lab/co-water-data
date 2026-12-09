"""What to download: one artifact per data.colorado.gov dataset.

``discover`` is cheap (builds URLs from ``sources.yaml``, no I/O). Every ``$select``
list passes through ``co_pipeline_core.personal_info.check_fields`` (inside
``co_pipeline_core.socrata.resource_url``), so a person's name can't be requested
by editing the YAML (GOVERNANCE.md rule 1, #93).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from co_pipeline_core import socrata

from water_supply_indices import config

SOCRATA = "socrata"


@dataclass
class Artifact:
    """One downloadable unit from upstream."""

    source: str
    name: str            # swsi_basin | swsi_huc | swsi_components | swsp_plans
    url: str
    local_path: Path
    license: str
    vintage: str = "current"
    metadata: dict = field(default_factory=dict)


def discover(tables: set[str] | None = None, cfg: dict | None = None) -> Iterator[Artifact]:
    """Yield every artifact (or only those named in ``tables``)."""
    cfg = cfg or config.load_sources_config()
    soc = cfg[SOCRATA]
    for name, spec in soc["datasets"].items():
        if tables and name not in tables:
            continue
        select = list(spec["select"])
        yield Artifact(
            source=SOCRATA, name=name,
            url=socrata.resource_url(spec["id"], select, domain=soc["domain"], mixed=True),
            local_path=config.SOCRATA_DIR / f"{spec['id']}.json", license=soc["license"],
            metadata={"select": select, "dataset_id": spec["id"], "domain": soc["domain"],
                      "title": spec["title"],
                      "page": socrata.dataset_page(spec["id"], soc["domain"])})
