"""The Stage-A source dictionary, built from the 56-source catalog (nb-04).

``from_catalog`` turns each catalog source into host[/path] match rules: from
``match_hosts`` when the catalog carries it (issue #4), otherwise from the URLs under
``links.*``. Rules on umbrella hosts (``epa.gov``, ``usgs.gov``, ``colorado.gov``,
``*.arcgis.com``, ...) must carry a path prefix; a bare umbrella host would match every
page on it, so such rules are dropped and reported for curation (register M6).

The rule semantics (host canonicalization, what a rule matches, which rule wins, the
umbrella-host list) are not defined here. They come from ``catalog_match`` in
``tools/catalog/``, the single implementation the catalog validator and ``catalog-ci``
also test (#130); the corpus installs it as the ``co-catalog-tools`` path dependency.
This module only decides which rules to build from a catalog.

The catalog is read-only input. Hosts come only from the catalog; this module adds
none of its own.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from catalog_match import UMBRELLA_HOSTS, Rule, match_url, split_url

from . import stub

__all__ = [
    "UMBRELLA_HOSTS",
    "Rule",
    "SourceDictionary",
    "canonicalize_host",
    "curate_aliases",
    "data_source_rows",
    "from_catalog",
    "load_catalog",
    "match",
]


def canonicalize_host(url_or_host: str) -> str:
    """Lowercase the host, drop the scheme, userinfo, port, and a leading ``www.``."""
    return split_url(url_or_host)[0]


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


def _rule_for(source_id: str, url: str, explicit: bool) -> tuple[Rule | None, str | None]:
    # A match_hosts entry parses exactly as catalog_match.build_rules parses it; a
    # links.* URL is split into host and path first.
    rule = Rule.parse(source_id, url) if explicit else Rule.from_url(source_id, url)
    if not rule.host:
        return None, "no host"
    if rule.host in UMBRELLA_HOSTS and not rule.path:
        return None, f"bare umbrella host {rule.host} needs a subpath"
    return rule, None


def from_catalog(catalog: dict) -> SourceDictionary:
    """Build match rules and keyword aliases from the catalog JSON (``sources`` list).

    ``match_hosts`` entries are used verbatim. URLs derived from ``links.*`` match the
    whole host when only one catalog source uses that host; when the host is an
    umbrella host or several sources use it, the URL path is kept as a prefix so one agency's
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
            rule, problem = _rule_for(sid, url, explicit)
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
        if (not explicit and rule.host not in UMBRELLA_HOSTS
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
        rules.setdefault(r.source_id, []).append(r.text)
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
    """Source IDs whose most specific rule matches ``url`` (ties return all, sorted).

    ``catalog_match.match_url`` decides; see ``DATA-DICTIONARY.md`` § Matching rules.
    """
    return match_url(url, dictionary.rules)


# === STUB:MANUAL-CONFIG ===  register M6: keyword aliases + host/subpath disambiguation.

def curate_aliases(dictionary: SourceDictionary) -> SourceDictionary:
    """Add hand-curated prose aliases and subpath rules. Stub (M6)."""
    raise stub("M6", "keyword aliases and shared-host subpaths are curated by hand")
