"""URL contract: fields= always, never a key, partition by division or district."""
from urllib.parse import parse_qs, urlparse

from water_rights import config, sources


def test_statewide_default_is_seven_divisions():
    assert sources.partitions() == [("division", d) for d in range(1, 8)]
    assert sources.partitions(water_districts=[6]) == [("waterDistrict", 6)]


def test_urls_select_fields_and_carry_no_key(tmp_data):
    for src in config.get_sources().values():
        art = next(src.discover(water_districts=[6], vintage="2026-12-09"))
        q = parse_qs(urlparse(art.url).query)
        assert q["fields"][0].split(",") == src.fields()
        assert q["waterDistrict"] == ["6"] and q["format"] == ["json"]
        assert not {"apiKey", "Token", "ApiKey"} & set(q)
        assert art.local_path.name == "district06_p001.json"
        assert art.local_path.parent.name == "2026-12-09"


def test_page_paths_and_urls(tmp_data):
    art = next(config.get_sources()["dwr_netamount"].discover(divisions=[1], vintage="2026-12-09"))
    assert art.page_path(2).name == "division1_p002.json"
    assert art.page_url(1) == art.url and art.page_url(3).endswith("&pageIndex=3")
