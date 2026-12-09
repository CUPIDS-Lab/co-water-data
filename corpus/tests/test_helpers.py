"""Pure helpers that work before the ingest gate clears (synthetic inputs only)."""
from datetime import date

import pytest

from cejcorpus import archive, detect, dictionary, extract, frame, retrieve, schema

from .conftest import FIXTURES


def test_canonical_url():
    assert retrieve.canonical_url(
        "HTTP://www.Example.org:80/news/story/?b=2&utm_source=x&a=1#frag") \
        == "https://example.org/news/story?a=1&b=2"
    assert retrieve.canonical_url("https://example.org/") == "https://example.org"


def test_dedupe_hash_ignores_case_and_whitespace():
    a = extract.dedupe_hash("Headline", "2024-05-01T10:00", "Staff", "Body " * 100)
    b = extract.dedupe_hash("  headline ", "2024-05-01", "STAFF", "body  " * 100)
    assert a == b
    assert a != extract.dedupe_hash("Headline", "2024-05-02", "Staff", "Body " * 100)


def test_wayback_helpers():
    assert archive.wayback_timestamp(date(2024, 5, 1)) == "20240501000000"
    assert archive.wayback_timestamp("2024-05-01T10:11:12Z") == "20240501101112"
    assert archive.raw_memento_url("https://x.example/", "2024-05-01") \
        == "https://web.archive.org/web/20240501000000id_/https://x.example/"
    with pytest.raises(ValueError):
        archive.wayback_timestamp("May")


def test_register_outlets_from_a_synthetic_seed(db):
    seed = frame.load_outlet_seed(FIXTURES / "outlets_seed.csv")
    assert frame.register_outlets(db, seed, "run-1") == 2
    rows = {r["outlet_id"]: r["defunct"] for r in db.execute("SELECT * FROM outlets")}
    assert rows == {"example-gazette": 0, "example-desk": 1}


def test_outlet_seed_rejects_unknown_columns(tmp_path):
    p = tmp_path / "seed.csv"
    p.write_text("outlet_id,name,editor_home_address\no,O,x\n")
    with pytest.raises(KeyError, match="editor_home_address"):
        frame.load_outlet_seed(p)


def test_url_match_one_candidate_per_source(synthetic_catalog):
    d = dictionary.from_catalog(synthetic_catalog)
    links = ["https://alpha-data.example/a", "https://alpha-data.example/b",
             "https://www.epa.gov/beta-tool/", "https://unrelated.example/"]
    cands = detect.url_match("art-1", links, d)
    assert [(c["source_id"], c["cited_url"]) for c in cands] == [
        ("src-alpha", "https://alpha-data.example/a"),
        ("src-beta", "https://www.epa.gov/beta-tool/")]
    for c in cands:
        assert c["citation_type"] == "direct_link_data"
        assert c["attribution_strength"] == schema.ATTRIBUTION_STRENGTH["direct_link_data"]
        assert c["verification_status"] == "auto"
