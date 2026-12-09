"""What to download: one artifact per DWR REST table and one per Socrata dataset.

``discover`` is cheap (builds URLs from ``sources.yaml``, no I/O). Every column list
passes through ``co_pipeline_core.personal_info.check_fields`` here, so a person's
name can't be requested by editing the YAML (GOVERNANCE.md rule 1, #93). Dams are
not wells, so the precise-location columns are allowed (``mixed=True``).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from co_pipeline_core import personal_info, socrata

from dam_safety import config

REST, SOCRATA = "dwr_rest", "socrata"


@dataclass
class Artifact:
    """One downloadable unit from upstream."""

    source: str          # dwr_rest | socrata
    name: str            # jurisdictional | non_jurisdictional | livestock_erosion | design_review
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
    """Yield every artifact (or only those named in ``tables``)."""
    cfg = cfg or config.load_sources_config()
    rest, soc = cfg[REST], cfg[SOCRATA]
    for name, spec in rest["tables"].items():
        if tables and name not in tables:
            continue
        fields = personal_info.check_fields(spec["fields"], mixed=True)
        yield Artifact(
            source=REST, name=name,
            url=rest_url(rest["base_url"], spec["path"], fields, rest["page_size"]),
            local_path=config.REST_DIR / f"{name}.json", license=rest["license"],
            metadata={"fields": fields, "endpoint": spec["path"]})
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
