"""Match cited URLs to sources in the curated source catalog (Stage A, #4).

Standard library only. Rules come from each source's ``match_hosts``:

* a bare host (``waterdata.usgs.gov``) matches that host and its subdomains;
* ``host/path`` (``epa.gov/aqs``) matches that exact host and a path prefix,
  cut at a ``/`` boundary.

Hosts are compared lowercase with the scheme, port, userinfo and a leading
``www.`` removed. Paths are compared lowercase. The most specific rule wins: a
path rule beats a host rule, a longer path beats a shorter one, and a host
with more labels beats one with fewer. When several sources share the winning
rule, all of them are returned (the prose stage decides between them).

This module is the single implementation of these rules (#130). The corpus pipeline
(``corpus/``, ``cejcorpus.dictionary``) installs it as the ``co-catalog-tools`` path
dependency and imports it; it does not keep its own copy.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
PLANNING = REPO_ROOT / "docs" / "planning"
# colorado_environmental_data_sources.<YYYY-MM-DD>.json, or <YYYY-MM-DD>.<n>.json (n >= 2)
# for the n-th vintage compiled on the same day (#84). Compare (date, n), never names.
VINTAGE_RE = re.compile(r"^colorado_environmental_data_sources\.(\d{4}-\d{2}-\d{2})(?:\.([2-9]|[1-9]\d+))?\.json$")

# Hosts that many unrelated publishers share. A source may claim them only
# with a path ("epa.gov/aqs"), never as a bare host. The last group came from the
# corpus scaffold's former SHARED_HOSTS list (#130): platforms that serve many
# unrelated tenants or apps.
UMBRELLA_HOSTS = frozenset({
    "usgs.gov", "epa.gov", "usda.gov", "doi.gov", "energy.gov", "noaa.gov",
    "census.gov", "colorado.gov", "state.co.us", "colostate.edu", "colorado.edu",
    "arcgis.com", "hub.arcgis.com", "opendata.arcgis.com", "maps.arcgis.com",
    "experience.arcgis.com", "services.arcgis.com", "shinyapps.io", "github.com",
    "doi.org", "amazonaws.com", "s3.amazonaws.com", "sciencebase.gov",
    "nass.usda.gov", "nrcs.usda.gov", "fs.usda.gov", "blm.gov", "fema.gov",
    "usbr.gov", "weld.gov", "mesacounty.us", "larimer.gov", "bouldercounty.gov",
    "denvergov.org", "douglasco.gov", "garfieldcountyco.gov",
    "data.gov", "catalog.data.gov", "apps.usgs.gov", "storymaps.arcgis.com",
    "registry.opendata.aws",
})


def vintage_of(path: Path) -> str | None:
    """The vintage label in a catalog file name ("2026-12-09" or "2026-12-09.2"), else None."""
    m = VINTAGE_RE.match(Path(path).name)
    if not m:
        return None
    return m.group(1) + (f".{m.group(2)}" if m.group(2) else "")


def _vintage_key(label: str) -> tuple[str, int]:
    date, _, n = label.partition(".")
    return date, int(n or 1)


def latest_catalog_path(planning_dir: Path = PLANNING) -> Path:
    """Return the newest dated catalog vintage in ``docs/planning/``."""
    dated = sorted(
        (_vintage_key(label), p)
        for p in planning_dir.iterdir()
        if (label := vintage_of(p))
    )
    if not dated:
        raise FileNotFoundError(f"no dated catalog vintage in {planning_dir}")
    return dated[-1][1]


def load_catalog(path: Path | None = None) -> dict:
    return json.loads((path or latest_catalog_path()).read_text(encoding="utf-8"))


def canonical_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    host = host.rsplit("@", 1)[-1]          # drop userinfo
    host = host.split(":", 1)[0]            # drop port
    host = host.removeprefix("www.")
    return host


def split_url(url: str) -> tuple[str, str]:
    """Return (canonical host, lowercase path) for an http(s) URL or bare host/path."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    path = parts.path.lower() or "/"
    return canonical_host(parts.netloc), path


@dataclass(frozen=True)
class Rule:
    source_id: str
    host: str
    path: str  # "" for a host rule; otherwise a lowercase prefix without trailing "/"

    @classmethod
    def parse(cls, source_id: str, text: str) -> Rule:
        host, _, path = text.strip().partition("/")
        return cls(source_id, canonical_host(host), ("/" + path.lower()).rstrip("/") if path else "")

    @classmethod
    def from_url(cls, source_id: str, url: str) -> Rule:
        """A rule for ``url``'s host and path (a host rule when the path is empty or "/")."""
        host, path = split_url(url)
        return cls(source_id, host, path.rstrip("/"))

    @property
    def text(self) -> str:
        return self.host + self.path

    def matches(self, host: str, path: str) -> bool:
        if self.path:
            if host != self.host:
                return False
            return path == self.path or path.startswith(self.path + "/")
        return host == self.host or host.endswith("." + self.host)

    def specificity(self) -> tuple[int, int, int]:
        return (1 if self.path else 0, len(self.path), self.host.count(".") + 1)


def build_rules(catalog: dict) -> list[Rule]:
    return [Rule.parse(s["id"], h) for s in catalog["sources"] for h in s.get("match_hosts", [])]


def match_url(url: str, rules: list[Rule]) -> list[str]:
    """Return the source ids whose most specific rule matches ``url`` (sorted), or []."""
    host, path = split_url(url)
    if not host:
        return []
    hits = [r for r in rules if r.matches(host, path)]
    if not hits:
        return []
    best = max(r.specificity() for r in hits)
    return sorted({r.source_id for r in hits if r.specificity() == best})


class Matcher:
    def __init__(self, catalog: dict | None = None):
        self.catalog = catalog if catalog is not None else load_catalog()
        self.rules = build_rules(self.catalog)

    def __call__(self, url: str) -> list[str]:
        return match_url(url, self.rules)
