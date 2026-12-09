"""Tests for the catalog matcher and validator. Run: python3 -m unittest discover -s tools/catalog"""
from __future__ import annotations

import copy
import json
import sys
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
)
from validate_catalog import validate

CATALOG = load_catalog()
MATCH = Matcher(CATALOG)
WTK = "wind-fed-nrel-wtk"

# The URL cases live in match_cases.json so that cejcorpus.dictionary (corpus/) runs
# the same ones against the same matcher (#130).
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
        self.assertEqual(MATCH("https://www.eia.gov/todayinenergy/"),
                         ["minerals-fed-eia-coal-og", "wind-fed-eia"])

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
        self.assertRegex(latest_catalog_path().name, r"\.\d{4}-\d{2}-\d{2}\.json$")

    def test_nrel_and_nlr_both_map_to_one_source(self):  # #75
        wtk = next(s for s in CATALOG["sources"] if s["id"] == WTK)
        self.assertIn("nrel.gov", wtk["match_hosts"])
        self.assertIn("nlr.gov", wtk["match_hosts"])
        self.assertEqual(MATCH("https://nrel.gov/"), MATCH("https://nlr.gov/"))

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

    def test_flags_bad_enums_and_missing_fields(self):
        errors = self.mutate(lambda s: s.update(license_class="open", auth="maybe") or s.pop("rate_limit"))
        self.assertTrue(any("license_class" in e for e in errors), errors)
        self.assertTrue(any("auth" in e for e in errors), errors)
        self.assertTrue(any("missing rate_limit" in e for e in errors), errors)

    def test_flags_source_count_mismatch(self):
        cat = copy.deepcopy(CATALOG)
        cat["source_count"] += 1
        self.assertTrue(any("source_count" in e for e in validate(cat)))


if __name__ == "__main__":
    unittest.main()
