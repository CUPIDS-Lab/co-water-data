import json

import catalog_match
import pytest

from cejcorpus import config, dictionary

# The 39 known-good and known-bad URLs that tools/catalog/test_catalog.py also runs (#130).
MATCH_CASES = json.loads(
    (config.REPO_DIR / "tools" / "catalog" / "match_cases.json").read_text(encoding="utf-8"))


def test_canonicalize_host():
    assert dictionary.canonicalize_host("https://WWW.Example.GOV:443/path") == "example.gov"
    assert dictionary.canonicalize_host("waterdata.usgs.gov/monitoring") == "waterdata.usgs.gov"
    assert dictionary.canonicalize_host("") == ""


def test_from_catalog_rules(synthetic_catalog):
    d = dictionary.from_catalog(synthetic_catalog)
    rules = {(r.source_id, r.host, r.path) for r in d.rules}
    # a host unique to one source widens to the whole host
    assert ("src-alpha", "alpha-data.example", "") in rules
    assert ("src-alpha", "docs.alpha-data.example", "") in rules
    # an umbrella host keeps its path; a bare umbrella host is dropped for curation
    assert ("src-beta", "epa.gov", "/beta-tool") in rules
    assert d.needs_curation == [{"source_id": "src-beta", "value": "https://www.epa.gov/",
                                 "reason": "bare umbrella host epa.gov needs a subpath"}]
    # a host two catalog sources share keeps each source's path
    assert ("src-gamma", "shared.state.example", "/gamma") in rules
    assert ("src-delta", "shared.state.example", "/delta/data") in rules
    # explicit match_hosts are used verbatim
    assert ("src-eps", "eps.example", "/fires") in rules
    assert ("src-eps", "maps.eps.example", "") in rules
    assert d.keywords["src-eps"] == ["Epsilon fire map"]


def test_match_known_good_and_known_bad(synthetic_catalog):
    d = dictionary.from_catalog(synthetic_catalog)
    assert dictionary.match("https://alpha-data.example/station/1", d) == ["src-alpha"]
    assert dictionary.match("https://sub.docs.alpha-data.example/x", d) == ["src-alpha"]
    assert dictionary.match("https://www.epa.gov/beta-tool/report", d) == ["src-beta"]
    assert dictionary.match("https://www.epa.gov/beta-toolkit", d) == []      # prefix boundary
    assert dictionary.match("https://www.epa.gov/", d) == []
    assert dictionary.match("https://shared.state.example/delta/data/x", d) == ["src-delta"]
    assert dictionary.match("https://shared.state.example/other", d) == []
    assert dictionary.match("https://eps.example/about", d) == []
    assert dictionary.match("https://notalpha-data.example/", d) == []       # no suffix trick


def test_write_round_trips(tmp_path, synthetic_catalog):
    d = dictionary.from_catalog(synthetic_catalog)
    doc = json.loads(d.write(tmp_path / "source_dictionary.json").read_text())
    assert len(doc["rules"]) == len(d.rules) and "needs_curation" in doc


def test_real_catalog_builds_and_matches():
    catalog = dictionary.load_catalog(config.CATALOG_PATH)
    d = dictionary.from_catalog(catalog)
    assert {s["id"] for s in catalog["sources"]} >= {r.source_id for r in d.rules}
    assert dictionary.match("https://waterdata.usgs.gov/monitoring-location/09085000/", d) \
        == ["water-fed-usgs-nwis"]
    assert dictionary.match("https://echo.epa.gov/facilities/facility-search", d) \
        == ["pollution-fed-epa-echo"]
    assert dictionary.match("https://www.epa.gov/", d) == []
    assert all(r.host not in dictionary.UMBRELLA_HOSTS or r.path for r in d.rules)
    rows = dictionary.data_source_rows(catalog, d)
    assert len(rows) == len(catalog["sources"]) == catalog["source_count"]


@pytest.fixture(scope="module")
def real_dictionary():
    return dictionary.from_catalog(dictionary.load_catalog(config.CATALOG_PATH))


@pytest.mark.parametrize("url,expected", sorted(MATCH_CASES["known_good"].items()))
def test_shared_known_good_urls(real_dictionary, url, expected):
    assert dictionary.match(url, real_dictionary) == expected


@pytest.mark.parametrize("url", MATCH_CASES["known_bad"])
def test_shared_known_bad_urls(real_dictionary, url):
    assert dictionary.match(url, real_dictionary) == []


def test_same_sources_as_catalog_match(real_dictionary):
    # The corpus builds the same rules tools/catalog builds, so the two callers agree.
    catalog = dictionary.load_catalog(config.CATALOG_PATH)
    assert set(real_dictionary.rules) == set(catalog_match.build_rules(catalog))
    assert real_dictionary.needs_curation == []
    reference = catalog_match.Matcher(catalog)
    for url in [*MATCH_CASES["known_good"], *MATCH_CASES["known_bad"]]:
        assert dictionary.match(url, real_dictionary) == reference(url), url


def test_edge_rules_are_the_catalog_rules():
    # The edges where the corpus copy used to differ (#130). A path rule now matches its
    # exact host only, so the old subdomain match and the host-length-first ranking go.
    d = dictionary.SourceDictionary(rules=[
        dictionary.Rule.parse("narrow", "example.gov/data"),
        dictionary.Rule.parse("deep", "sub.example.gov"),
    ])
    assert dictionary.match("https://example.gov/data/x", d) == ["narrow"]
    assert dictionary.match("https://sub.example.gov/data/x", d) == ["deep"]
    assert dictionary.match("https://other.example.gov/data/x", d) == []
    assert dictionary.UMBRELLA_HOSTS is catalog_match.UMBRELLA_HOSTS
