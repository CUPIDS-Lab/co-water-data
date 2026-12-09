"""Source registry: the two DWR administrative-calls endpoints.

- ``dwr_calls_historical`` — ``administrativecalls/historical``: every call DWR has
  recorded since 1950, including the ones still in effect (``dateTimeReleased``
  blank). The source of record for the processed call table.
- ``dwr_calls_active`` — ``administrativecalls/active``: the calls in effect right
  now. DWR overwrites this list in place, which is why ``admin_calls.archive`` keeps
  a dated snapshot of it every day.

The ``discover`` / ``ingest`` split (BoulderPublicData convention): ``discover``
builds the request URL (no I/O); ``fetch.py`` downloads it to ``data/original/``;
``ingest`` reads the saved response offline and hands it to the parser.

Every request names its columns with ``fields=`` (#93), and never carries the API
key: the key travels in the session's ``Token`` header (see ``fetch.session``), so
the URL recorded as ``source_url`` in ``provenance.csv`` is safe to publish.
"""
from __future__ import annotations

from abc import ABC
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from co_pipeline_core import personal_info

from admin_calls import config

LICENSE = ("Public / 'as-is' (State of Colorado Terms of Service; no warranty; "
           "verbatim disclaimer required)")


@dataclass
class Artifact:
    """One downloadable unit from upstream (here: one API response)."""

    source: str
    vintage: str
    url: str
    local_path: Path
    metadata: dict = field(default_factory=dict)


def build_url(endpoint: str, *, page_size: int | None = None, page_index: int | None = None,
              cfg: dict | None = None) -> str:
    """The full request URL for an administrative-calls endpoint (no API key)."""
    cfg = cfg or config.load_sources_config()
    q: dict = {"format": "json"}
    if page_size:
        q["pageSize"] = page_size
    if page_index and page_index > 1:
        q["pageIndex"] = page_index
    # GOVERNANCE.md rule 1: name the columns; check_fields raises on a personal one.
    # Mixed: calling structures are mostly ditches, occasionally wells (#93).
    q["fields"] = ",".join(personal_info.check_fields(cfg["fields"], mixed=True))
    return f"{cfg['base_url'].rstrip('/')}/{endpoint}?{urlencode(q, safe=',')}"


class Source(ABC):
    name: str            # registry slug; matches data/original/<name>/
    label: str           # human-readable
    license: str = LICENSE

    def discover(self) -> Iterator[Artifact]:
        """Yield the single artifact (page 1) for this endpoint. Further pages, if
        any, are followed by ``fetch.fetch_artifact`` and saved beside it."""
        cfg = config.load_sources_config()
        url = build_url(cfg[self.name]["endpoint"], page_size=cfg[self.name].get("page_size"),
                        cfg=cfg)
        local = config.ORIGINAL / self.name / "current" / f"{self.name}.json"
        yield Artifact(self.name, "current", url, local, {"endpoint": cfg[self.name]["endpoint"]})

    def ingest(self, artifact: Artifact) -> pd.DataFrame:
        from admin_calls.parsers import dwr_calls
        return dwr_calls.parse(artifact.local_path, artifact)


class DwrCallsHistorical(Source):
    name = "dwr_calls_historical"
    label = "Colorado DWR administrative calls — call history (REST v2)"


class DwrCallsActive(Source):
    name = "dwr_calls_active"
    label = "Colorado DWR administrative calls — active list (REST v2)"


# The registry. ``config.get_sources()`` instantiates these. Order matters for the
# merge in ``clean.run``: history first, then the active list.
SOURCES: dict[str, type[Source]] = {
    DwrCallsHistorical.name: DwrCallsHistorical,
    DwrCallsActive.name: DwrCallsActive,
}
