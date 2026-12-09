"""The Stage-A source dictionary, built from the 56-source catalog (nb-04).

``from_catalog`` turns each catalog source into host[/path] match rules: from
``match_hosts`` when the catalog carries it (issue #4), otherwise from the URLs under
``links.*``. Rules on shared parent hosts (``epa.gov``, ``usgs.gov``, ``colorado.gov``,
``*.arcgis.com``, ...) must carry a path prefix; a bare shared host would match every
page on it, so such rules are dropped and reported for curation (register M6).

The catalog is read-only input. Hosts come only from the catalog; this module adds
none of its own.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from . import stub

# Parents shared by many unrelated agencies or tools: a rule here needs a subpath.
SHARED_HOSTS: frozenset[str] = frozenset({
    "epa.gov", "usgs.gov", "usda.gov", "colorado.gov", "state.co.us", "arcgis.com",
    "hub.arcgis.com", "opendata.arcgis.com", "maps.arcgis.com", "shinyapps.io",
    "github.com", "doi.org", "data.gov", "catalog.data.gov",
    # platform hosts that serve many unrelated tenants or apps
    "apps.usgs.gov", "experience.arcgis.com", "storymaps.arcgis.com",
    "registry.opendata.aws",
})


def canonicalize_host(url_or_host: str) -> str:
    """Lowercase the host, drop the scheme, port, and a leading ``www.``."""
    text = url_or_host.strip()
    host = urlsplit(text if "//" in text else f"//{text}").hostname or ""
    host = host.lower().rstrip(".")
    return host.removeprefix("www.")


def _path(url: str) -> str:
    text = url.strip()
    path = urlsplit(text if "//" in text else f"//{text}").path
    return path.rstrip("/").lower()


@dataclass(frozen=True)
class Rule:
    source_id: str
    host: str
    path_prefix: str = ""          # "" = whole host

    def matches(self, host: str, path: str) -> bool:
        host_ok = host == self.host or host.endswith("." + self.host)
        if not host_ok:
            return False
        if not self.path_prefix:
            return True
        return path == self.path_prefix or path.startswith(self.path_prefix + "/")

    @property
    def specificity(self) -> tuple[int, int]:
        return (len(self.host), len(self.path_prefix))


@dataclass
class SourceDictionary:
    rules: list[Rule] = field(default_factory=list)
    keywords: dict[str, list[str]] = field(default_factory=dict)   # source_id -> aliases
    needs_curation: list[dict] = field(default_factory=list)       # dropped rules (M6)

    @property
    def source_ids(self) -> set[str]:
        return {r.source_id for r in self.rules} | set(self.keywords)

    def to_json(self) -> str:
        return json.dumps({"rules": [asdict(r) for r in self.rules],
                           "keywords": self.keywords,
                           "needs_curation": self.needs_curation}, indent=2) + "\n"

    def write(self, path: Path | str) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")
        return path


def _rule_for(source_id: str, url: str) -> tuple[Rule | None, str | None]:
    host = canonicalize_host(url)
    if not host:
        return None, "no host"
    prefix = _path(url)
    if host in SHARED_HOSTS and not prefix:
        return None, f"bare shared host {host} needs a subpath"
    return Rule(source_id, host, prefix), None


def from_catalog(catalog: dict) -> SourceDictionary:
    """Build match rules and keyword aliases from the catalog JSON (``sources`` list).

    ``match_hosts`` entries are used verbatim. URLs derived from ``links.*`` match the
    whole host when only one catalog source uses that host; when the host is a shared
    parent or several sources use it, the URL path is kept as a prefix so one agency's
    page does not credit another agency's dataset.
    """
    out = SourceDictionary()
    pending: list[tuple[Rule, bool]] = []       # (rule, explicit match_hosts entry?)
    for src in catalog.get("sources", []):
        sid = src["id"]
        explicit = bool(src.get("match_hosts"))
        if explicit:
            candidates = list(src["match_hosts"])
        else:
            candidates = [u for u in (src.get("links") or {}).values()
                          if isinstance(u, str) and u.startswith(("http://", "https://"))]
        for url in candidates:
            rule, problem = _rule_for(sid, url)
            if problem:
                out.needs_curation.append({"source_id": sid, "value": url, "reason": problem})
                continue
            pending.append((rule, explicit))
        out.keywords[sid] = list(src.get("match_keywords") or [])

    sources_per_host: dict[str, set[str]] = {}
    for rule, _ in pending:
        sources_per_host.setdefault(rule.host, set()).add(rule.source_id)
    seen: set[Rule] = set()
    for rule, explicit in pending:
        if (not explicit and rule.host not in SHARED_HOSTS
                and len(sources_per_host[rule.host]) == 1):
            rule = Rule(rule.source_id, rule.host, "")       # host unique to this source
        if rule not in seen:
            seen.add(rule)
            out.rules.append(rule)
    return out


def load_catalog(path: Path | str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def data_source_rows(catalog: dict, source_dictionary: SourceDictionary) -> list[dict]:
    """Rows for the ``data_sources`` table: the catalog plus its compiled match rules."""
    rules: dict[str, list[str]] = {}
    for r in source_dictionary.rules:
        rules.setdefault(r.source_id, []).append(r.host + r.path_prefix)
    rows = []
    for src in catalog.get("sources", []):
        links = src.get("links") or {}
        rows.append({
            "source_id": src["id"],
            "name": src["name"],
            "theme": json.dumps(src.get("themes") or []),
            "provenance_tier": src.get("tier"),
            "agency": src.get("agency"),
            "landing_url": links.get("landing_page"),
            "doc_url": links.get("documentation"),
            "match_hosts": json.dumps(rules.get(src["id"], [])),
            "match_keywords": json.dumps(source_dictionary.keywords.get(src["id"], [])),
        })
    return rows


def match(url: str, dictionary: SourceDictionary) -> list[str]:
    """Source IDs whose most specific rule matches ``url`` (ties return all, sorted)."""
    host, path = canonicalize_host(url), _path(url)
    hits = [r for r in dictionary.rules if r.matches(host, path)]
    if not hits:
        return []
    best = max(r.specificity for r in hits)
    return sorted({r.source_id for r in hits if r.specificity == best})


# === STUB:MANUAL-CONFIG ===  register M6: keyword aliases + host/subpath disambiguation.

def curate_aliases(dictionary: SourceDictionary) -> SourceDictionary:
    """Add hand-curated prose aliases and subpath rules. Stub (M6)."""
    raise stub("M6", "keyword aliases and shared-host subpaths are curated by hand")
