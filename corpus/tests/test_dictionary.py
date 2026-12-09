import json

from cejcorpus import config, dictionary


def test_canonicalize_host():
    assert dictionary.canonicalize_host("https://WWW.Example.GOV:443/path") == "example.gov"
    assert dictionary.canonicalize_host("waterdata.usgs.gov/monitoring") == "waterdata.usgs.gov"
    assert dictionary.canonicalize_host("") == ""


def test_from_catalog_rules(synthetic_catalog):
    d = dictionary.from_catalog(synthetic_catalog)
    rules = {(r.source_id, r.host, r.path_prefix) for r in d.rules}
    # a host unique to one source widens to the whole host
    assert ("src-alpha", "alpha-data.example", "") in rules
    assert ("src-alpha", "docs.alpha-data.example", "") in rules
    # a shared parent host keeps its path; a bare shared host is dropped for curation
    assert ("src-beta", "epa.gov", "/beta-tool") in rules
    assert d.needs_curation == [{"source_id": "src-beta", "value": "https://www.epa.gov/",
                                 "reason": "bare shared host epa.gov needs a subpath"}]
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
    assert all(r.host not in dictionary.SHARED_HOSTS or r.path_prefix for r in d.rules)
    rows = dictionary.data_source_rows(catalog, d)
    assert len(rows) == len(catalog["sources"]) == 56
