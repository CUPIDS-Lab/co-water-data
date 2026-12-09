"""Validate a source-catalog vintage against the schema in docs/reference/DATA-DICTIONARY.md.

Usage:  python3 tools/catalog/validate_catalog.py [path/to/vintage.json]
With no path, checks the newest dated vintage in docs/planning/. Exits 1 on errors.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_match import UMBRELLA_HOSTS, Matcher, latest_catalog_path

THEMES = {"water", "fire", "wind", "minerals", "pollution", "land_use"}
TIERS = {"federal", "state", "local_regional"}
FLAG_STATUS = {"no", "partial", "yes"}
VERIFICATION = {"verified", "needs_followup"}
LICENSE_CLASS = {"public-domain", "cc0", "cc-by", "terms-of-use", "restricted", "verify"}
AUTH = {"none", "optional_key", "required_key", "account", "request_only"}
LINK_KEYS = {"landing_page", "documentation", "api", "download", "notes_url"}
REQUIRED = [
    "id", "name", "agency", "tier", "themes", "granularity", "temporal_coverage",
    "access_method", "formats", "license", "license_class", "update_cadence", "auth",
    "rate_limit", "links", "match_hosts", "match_keywords", "enclosure_flag",
    "erosion_flag", "verification_status", "verification_note",
]
OPTIONAL = {"terms_of_use", "auth_note", "limits_url"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RULE_RE = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}(/[^\s?#]*)?$")


def validate(catalog: dict) -> list[str]:
    errors: list[str] = []
    err = errors.append
    sources = catalog.get("sources", [])
    if catalog.get("source_count") != len(sources):
        err(f"source_count {catalog.get('source_count')} != len(sources) {len(sources)}")
    if not DATE_RE.match(str(catalog.get("compiled_date", ""))):
        err("compiled_date is not YYYY-MM-DD")
    if set(catalog.get("metadata_fields", [])) != set(REQUIRED) | OPTIONAL:
        err("metadata_fields does not list the schema's fields")
    ids = [s.get("id") for s in sources]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        err(f"duplicate id {dup}")

    for s in sources:
        sid = s.get("id", "?")
        for k in REQUIRED:
            if k not in s:
                err(f"{sid}: missing {k}")
        for k in set(s) - set(REQUIRED) - OPTIONAL:
            err(f"{sid}: undeclared field {k}")
        if s.get("tier") not in TIERS:
            err(f"{sid}: tier {s.get('tier')!r}")
        if not s.get("themes") or not set(s["themes"]) <= THEMES:
            err(f"{sid}: themes {s.get('themes')!r}")
        if s.get("license_class") not in LICENSE_CLASS:
            err(f"{sid}: license_class {s.get('license_class')!r}")
        if s.get("auth") not in AUTH:
            err(f"{sid}: auth {s.get('auth')!r}")
        if s.get("rate_limit") is not None and not isinstance(s["rate_limit"], str):
            err(f"{sid}: rate_limit must be a string or null")
        if "limits_url" in s and not str(s["limits_url"]).startswith("https://"):
            err(f"{sid}: limits_url must be https")
        if "terms_of_use" in s:
            t = s["terms_of_use"]
            if not str(t.get("url", "")).startswith("https://") or not DATE_RE.match(str(t.get("retrieved", ""))):
                err(f"{sid}: terms_of_use needs an https url and a YYYY-MM-DD retrieved date")
        if s.get("verification_status") not in VERIFICATION:
            err(f"{sid}: verification_status {s.get('verification_status')!r}")
        for flag in ("enclosure_flag", "erosion_flag"):
            if s.get(flag, {}).get("status") not in FLAG_STATUS:
                err(f"{sid}: {flag}.status {s.get(flag, {}).get('status')!r}")
        links = s.get("links", {})
        if "landing_page" not in links:
            err(f"{sid}: links.landing_page missing")
        for k, url in links.items():
            if k not in LINK_KEYS:
                err(f"{sid}: undeclared links.{k}")
            if not str(url).startswith("https://"):
                err(f"{sid}: links.{k} is not https: {url}")
        hosts = s.get("match_hosts", [])
        if not hosts:
            err(f"{sid}: match_hosts is empty")
        if len(set(hosts)) != len(hosts):
            err(f"{sid}: duplicate match_hosts")
        for h in hosts:
            if not RULE_RE.match(h) or h.startswith("www.") or h.endswith("/") or h != h.lower():
                err(f"{sid}: match_hosts entry not canonical: {h!r}")
            if "/" not in h and h in UMBRELLA_HOSTS:
                err(f"{sid}: bare umbrella host {h!r} needs a path")
        kws = s.get("match_keywords", [])
        if not kws or any(not isinstance(k, str) or not k.strip() for k in kws):
            err(f"{sid}: match_keywords must be a non-empty list of strings")

    # Every recorded link must resolve to a source in the catalog.
    match = Matcher(catalog)
    for s in sources:
        for k, url in s.get("links", {}).items():
            if not match(url):
                err(f"{s.get('id')}: links.{k} matches no source: {url}")
    return errors


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else latest_catalog_path()
    errors = validate(json.loads(path.read_text(encoding="utf-8")))
    for e in errors:
        print("ERROR", e)
    print(f"{path.name}: {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
