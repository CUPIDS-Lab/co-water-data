"""Tests for the catalog matcher and validator. Run: python3 -m unittest discover -s tools/catalog"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_match import (
    Matcher,
    Rule,
    latest_catalog_path,
    load_catalog,
    match_url,
    split_url,
    vintage_of,
)
from validate_catalog import validate

CATALOG = load_catalog()
MATCH = Matcher(CATALOG)
MET_TOWERS = "wind-local-met-towers"

# The URL cases live in match_cases.json (#130).
CASES = json.loads((Path(__file__).resolve().parent / "match_cases.json").read_text(encoding="utf-8"))
KNOWN_GOOD: dict[str, list[str]] = CASES["known_good"]
KNOWN_BAD: list[str] = CASES["known_bad"]


class TestMatcher(unittest.TestCase):
    def test_known_good(self):
        for url, expected in KNOWN_GOOD.items():
            with self.subTest(url=url):
                self.assertEqual(MATCH(url), expected)

    def test_known_bad(self):
        for url in KNOWN_BAD:
            with self.subTest(url=url):
                self.assertEqual(MATCH(url), [])

    def test_shared_host_returns_every_tied_source(self):
        rules = [Rule.parse("b-source", "example.gov"), Rule.parse("a-source", "example.gov")]
        self.assertEqual(match_url("https://www.example.gov/x", rules), ["a-source", "b-source"])

    def test_canonicalization(self):
        self.assertEqual(split_url("HTTPS://User@WWW.Example.GOV:8443/A/b"), ("example.gov", "/a/b"))
        self.assertEqual(split_url("example.gov"), ("example.gov", "/"))
        rule = Rule.parse("x", "Example.gov/Data/")
        self.assertEqual((rule.host, rule.path), ("example.gov", "/data"))
        self.assertEqual(Rule.from_url("x", "https://WWW.Example.gov/Data/"), rule)
        self.assertEqual(Rule.from_url("x", "https://www.example.gov/").path, "")

    def test_path_rule_beats_host_rule(self):
        rules = [Rule.parse("broad", "example.gov"), Rule.parse("narrow", "example.gov/data")]
        self.assertEqual(match_url("https://example.gov/data/x", rules), ["narrow"])
        self.assertEqual(match_url("https://example.gov/other", rules), ["broad"])
        self.assertEqual(match_url("https://sub.example.gov/data", rules), ["broad"])


class TestCatalog(unittest.TestCase):
    def test_current_vintage_is_valid(self):
        self.assertEqual(validate(CATALOG), [])

    def test_latest_vintage_is_dated_file(self):
        self.assertRegex(latest_catalog_path().name, r"\.\d{4}-\d{2}-\d{2}(\.\d+)?\.json$")

    def test_same_day_vintages_sort_by_sequence(self):  # #84
        stem = "colorado_environmental_data_sources."
        self.assertEqual(vintage_of(Path(stem + "2026-12-09.2.json")), "2026-12-09.2")
        self.assertIsNone(vintage_of(Path(stem + "2026-12-09.1.json")))   # the first has no suffix
        self.assertIsNone(vintage_of(Path(stem[:-1] + ".json")))         # the undated 2026-06-17 file
        with tempfile.TemporaryDirectory() as d:
            for label in ("2026-12-09", "2026-12-09.2", "2026-12-09.10", "2026-06-17.3"):
                (Path(d) / f"{stem}{label}.json").write_text("{}")
            self.assertEqual(latest_catalog_path(Path(d)).name, stem + "2026-12-09.10.json")

    def test_at_risk_federal_sources_carry_archive_snapshots(self):  # #84
        by_id = {s["id"]: s for s in CATALOG["sources"]}
        for sid in ("water-fed-noaa-ncei",):   # the EPA records left with the 2026-12-09.4 scope
            with self.subTest(source=sid):
                snaps = by_id[sid].get("archive_snapshots", [])
                self.assertTrue(snaps)
                self.assertEqual(by_id[sid]["erosion_flag"].get("reviewed"), CATALOG["compiled_date"])
        # NOAA NCEI's captures moved from the container field to its own record (#159).
        self.assertEqual(CATALOG.get("uncatalogued_archive_snapshots", []), [])

    def test_nrel_and_nlr_both_map_to_one_source(self):  # #75
        # The WIND Toolkit left with the 2026-12-09.4 scope; MIDC keeps both hosts.
        self.assertEqual(MATCH("https://midcdmz.nrel.gov/apps/sitehome.pl?site=NWTC"), [MET_TOWERS])
        self.assertEqual(MATCH("https://midcdmz.nlr.gov/apps/sitehome.pl?site=NWTC"), [MET_TOWERS])

    def test_only_water_and_weather_themes(self):  # 2026-12-09.4 scope
        self.assertEqual(CATALOG["themes"], ["water", "weather"])
        for s in CATALOG["sources"]:
            with self.subTest(source=s["id"]):
                self.assertLessEqual(set(s["themes"]), {"water", "weather"})

    def test_landing_pages_match_their_own_source(self):
        # Composite cross-reference records point at another record's landing page.
        composite = {"wind-state-coagmet-cdss"}
        for s in CATALOG["sources"]:
            if s["id"] in composite:
                continue
            with self.subTest(source=s["id"]):
                self.assertIn(s["id"], MATCH(s["links"]["landing_page"]))

    def test_dwr_records_state_terms(self):  # #92
        dwr = next(s for s in CATALOG["sources"] if s["id"] == "water-state-cdss-dwr")
        self.assertEqual(dwr["terms_of_use"]["url"], "https://dwr.state.co.us/Tools/TermsOfUse.htm")
        self.assertEqual(dwr["terms_of_use"]["retrieved"], "2026-12-09")


class TestValidator(unittest.TestCase):
    def mutate(self, fn):
        cat = copy.deepcopy(CATALOG)
        fn(cat["sources"][0])
        return validate(cat)

    def test_flags_bare_umbrella_host(self):
        errors = self.mutate(lambda s: s["match_hosts"].append("epa.gov"))
        self.assertTrue(any("umbrella" in e for e in errors), errors)

    def test_flags_non_canonical_host(self):
        errors = self.mutate(lambda s: s["match_hosts"].append("https://www.Example.gov/"))
        self.assertTrue(any("not canonical" in e for e in errors), errors)

    def test_flags_http_link(self):
        errors = self.mutate(lambda s: s["links"].update(download="http://example.gov/"))
        self.assertTrue(any("not https" in e for e in errors), errors)

    def test_flags_theme_outside_the_vintage_themes(self):
        errors = self.mutate(lambda s: s.__setitem__("themes", ["fire"]))
        self.assertTrue(any("not in the vintage's themes" in e for e in errors))

    def test_flags_bad_enums_and_missing_fields(self):
        errors = self.mutate(lambda s: s.update(license_class="open", auth="maybe") or s.pop("rate_limit"))
        self.assertTrue(any("license_class" in e for e in errors), errors)
        self.assertTrue(any("auth" in e for e in errors), errors)
        self.assertTrue(any("missing rate_limit" in e for e in errors), errors)

    def test_flags_bad_archive_snapshot(self):
        good = {"url": "https://www.epa.gov/ghgreporting",
                "archive_url": "https://web.archive.org/web/20250115195109/https://www.epa.gov/ghgreporting",
                "captured": "2025-01-15T19:51:09Z", "role": "baseline",
                "method": "existing_capture", "checked": "2026-12-09"}
        self.assertEqual(self.mutate(lambda s: s.update(archive_snapshots=[good])), [])
        bad = dict(good, captured="2025-01-16T00:00:00Z", role="backup")
        errors = self.mutate(lambda s: s.update(archive_snapshots=[bad]))
        self.assertTrue(any("does not match archive_url timestamp" in e for e in errors), errors)
        self.assertTrue(any("role" in e for e in errors), errors)

    def test_flags_source_count_mismatch(self):
        cat = copy.deepcopy(CATALOG)
        cat["source_count"] += 1
        self.assertTrue(any("source_count" in e for e in validate(cat)))


if __name__ == "__main__":
    unittest.main()
