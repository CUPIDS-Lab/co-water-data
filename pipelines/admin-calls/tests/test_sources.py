"""The request URL contract."""
from urllib.parse import parse_qs, urlparse

from admin_calls import config, sources


def test_urls_name_their_fields_and_never_carry_the_key(monkeypatch):
    monkeypatch.setattr(config, "CDSS_API_KEY", "not-a-real-key")
    for slug, src in config.get_sources().items():
        art = next(src.discover())
        q = parse_qs(urlparse(art.url).query)
        assert q["format"] == ["json"]
        assert q["fields"][0].split(",") == config.load_sources_config()["fields"]
        assert "not-a-real-key" not in art.url and "apiKey" not in art.url
        assert art.local_path.name == f"{slug}.json"


def test_endpoints_and_merge_order():
    assert list(sources.SOURCES) == ["dwr_calls_historical", "dwr_calls_active"]
    urls = [next(s.discover()).url for s in config.get_sources().values()]
    assert "/administrativecalls/historical/?" in urls[0]
    assert "/administrativecalls/active/?" in urls[1]
