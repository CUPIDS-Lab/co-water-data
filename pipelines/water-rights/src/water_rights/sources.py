"""Source registry: the two DWR water-rights endpoints.

``discover`` is online-shaped but does no I/O: it yields one :class:`Artifact`
per **(endpoint × partition)**, where a partition is a water division (the
statewide default) or a water district (a sampling run). The artifact's URL is
page 1; ``fetch`` walks ``pageIndex`` up to the response's ``PageCount`` and
saves each page as ``<partition>_pNNN.json`` beside it. ``ingest`` is offline:
it reads every saved page of the artifact and dispatches to the parser.

URLs never carry the API key (it goes in the ``Token`` header), because the URL
is recorded as ``source_url`` in ``provenance.csv``.
"""
from __future__ import annotations

import datetime as _dt
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from co_pipeline_core import reference

from water_rights import config


def today() -> str:
    """The snapshot date (UTC) used as the vintage of a live pull."""
    return _dt.datetime.now(_dt.UTC).date().isoformat()


@dataclass
class Artifact:
    """One partition of one endpoint (one or more pages on disk)."""

    source: str
    vintage: str
    url: str                 # page 1
    local_path: Path         # page 1; later pages are <stem>_pNNN.json siblings
    metadata: dict = field(default_factory=dict)

    @property
    def stem(self) -> str:
        return self.local_path.name.rsplit("_p", 1)[0]

    def page_path(self, page: int) -> Path:
        return self.local_path.with_name(f"{self.stem}_p{page:03d}.json")

    def page_url(self, page: int) -> str:
        return self.url if page == 1 else f"{self.url}&pageIndex={page}"

    def pages_on_disk(self) -> list[Path]:
        return sorted(self.local_path.parent.glob(f"{self.stem}_p[0-9][0-9][0-9].json"))


def partitions(divisions: list[int] | None = None,
               water_districts: list[int] | None = None) -> list[tuple[str, int]]:
    """``[("waterDistrict", 6), ...]`` if districts are given, else divisions (default:
    every division in the shared DWR reference table, #122)."""
    if water_districts:
        return [("waterDistrict", int(d)) for d in water_districts]
    divs = divisions or sorted(int(d) for d in reference.load("waterdivision")["division"])
    return [("division", int(d)) for d in divs]


def partition_stem(key: str, value: int) -> str:
    return f"division{value}" if key == "division" else f"district{value:02d}"


class Source:
    name: str            # registry slug; matches data/original/<name>/
    label: str
    license = "Public / 'as-is' (State of Colorado Terms of Service; disclaimer required, #92)"
    parser: str          # module under water_rights.parsers

    def _cfg(self) -> dict:
        return config.load_sources_config()[self.name]

    def fields(self) -> list[str]:
        """The ``fields=`` list, checked against the personal-information rule."""
        from water_rights import privacy

        return privacy.check_fields(self._cfg()["fields"])

    def url(self, key: str, value: int) -> str:
        common = config.load_sources_config()["common"]
        q = {"format": "json", key: value, "fields": ",".join(self.fields()),
             "pageSize": common.get("page_size", 50000)}
        return f"{common['base_url'].rstrip('/')}/{self._cfg()['endpoint']}?{urlencode(q, safe=',')}"

    def discover(self, *, divisions: list[int] | None = None,
                 water_districts: list[int] | None = None,
                 vintage: str | None = None) -> Iterator[Artifact]:
        vintage = vintage or today()
        for key, value in partitions(divisions, water_districts):
            stem = partition_stem(key, value)
            local = config.ORIGINAL / self.name / vintage / f"{stem}_p001.json"
            yield Artifact(self.name, vintage, self.url(key, value), local,
                           {"partition": stem})

    def ingest(self, artifact: Artifact) -> tuple[pd.DataFrame, pd.DataFrame]:
        import importlib

        mod = importlib.import_module(f"water_rights.parsers.{self.parser}")
        return mod.parse(artifact.pages_on_disk(), vintage=artifact.vintage)


class DwrNetAmount(Source):
    name = "dwr_netamount"
    label = "Colorado DWR water rights: net amounts (CDSS REST v2)"
    parser = "dwr_netamount"


class DwrTransaction(Source):
    name = "dwr_transaction"
    label = "Colorado DWR water rights: decree transactions (CDSS REST v2)"
    parser = "dwr_transaction"


SOURCES: dict[str, type[Source]] = {
    DwrNetAmount.name: DwrNetAmount,
    DwrTransaction.name: DwrTransaction,
}
