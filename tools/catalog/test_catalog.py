"""Tests for the catalog matcher and validator. Run: python3 -m unittest discover -s tools/catalog"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_match import (
    Matcher,
    Rule,
    latest_catalog_path,
    load_catalog,
    split_url,
)
from validate_catalog import validate

CATALOG = load_catalog()
MATCH = Matcher(CATALOG)
WTK = "wind-fed-nrel-wtk"

KNOWN_GOOD = {
    "https://waterdata.usgs.gov/monitoring-location/09085000/": ["water-fed-usgs-nwis"],
    "https://waterservices.usgs.gov/nwis/dv/?sites=09085000": ["water-fed-usgs-nwis"],
    "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items": ["water-fed-usgs-nwis"],
    "https://www.nlr.gov/grid/wind-toolkit": [WTK],
    "https://www.nrel.gov/grid/wind-toolkit.html": [WTK],
    "https://developer.nrel.gov/api/wind-toolkit/v2/wind/wtk-download.csv": [WTK],
    "https://www.nrel.gov/news/press/2024/some-story.html": [WTK],
    "https://www.nlr.gov/news/some-story": [WTK],
    "https://midcdmz.nlr.gov/apps/sitehome.pl?site=NWTC": ["wind-local-met-towers"],
    "https://midcdmz.nrel.gov/apps/sitehome.pl?site=NWTC": ["wind-local-met-towers"],
    "https://www.epa.gov/aqs": ["pollution-fed-epa-aqs-airnow"],
    "https://aqs.epa.gov/data/api/dailyData/byState": ["pollution-fed-epa-aqs-airnow"],
    "https://www.airnow.gov/?city=Denver": ["pollution-fed-epa-aqs-airnow"],
    "https://www.epa.gov/superfund/search-superfund-sites-where-you-live": ["pollution-fed-epa-superfund-sems"],
    "https://echo.epa.gov/facilities/facility-search": ["pollution-fed-epa-echo"],
    "https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/telemetrytimeseriesday": ["water-state-cdss-dwr"],
    "https://dwr.state.co.us/Rest/GET/api/v2/climatedata/climatestationtsday": ["wind-state-coagmet-cdss"],
    "https://cdss.colorado.gov/": ["water-state-cdss-dwr"],
    "https://cogcc.state.co.us/data.html": ["minerals-state-ecmc-cogis"],
    "https://ecmc.colorado.gov/data-maps/cogis-database": ["minerals-state-ecmc-cogis"],
    "https://data-nifc.opendata.arcgis.com/datasets/wfigs-interagency-fire-perimeters": ["fire-fed-nifc-wfigs"],
    "http://WWW.MTBS.GOV:443/direct-download": ["fire-fed-mtbs"],
    "https://cdphe.colorado.gov/enviroscreen": ["pollution-state-enviroscreen"],
    "https://www.eia.gov/electricity/data/browser/": ["wind-fed-eia"],
    "https://www.eia.gov/coal/data.php": ["minerals-fed-eia-coal-og"],
    "https://ndismaps.nrel.colostate.edu/index.html?app=HuntingAtlas": ["landuse-state-cpw"],
    "https://data.usbr.gov/rise/api/location/515": ["water-fed-reclamation-rise"],
    "https://www.larimer.gov/it/gis/digital-data": ["landuse-local-larimer-county"],
    "https://www.waterqualitydata.us/": ["water-fed-epa-wqp"],
}

KNOWN_BAD = [
    "https://www.epa.gov/",                    # umbrella host, no path rule
    "https://www.epa.gov/aqsfoo",              # path prefix must stop at a "/" boundary
    "https://www.usgs.gov/news",
    "https://colorado.gov/",
    "https://nrel.gov.example.com/grid",       # suffix spoof
    "https://evilnlr.gov/",                    # no dot boundary
    "https://www.nytimes.com/2025/12/01/climate/nrel-rename.html",
    "https://www.colostate.edu/",
    "mailto:someone",
    "",
]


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

    def test_path_rule_beats_host_rule(self):
        rules = [Rule.parse("broad", "example.gov"), Rule.parse("narrow", "example.gov/data")]
        from catalog_match import match_url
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
