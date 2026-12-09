"""The request contract: what is fetched, from where, with which fields."""
from dwr_reference import schema, sources


def test_discover_everything():
    arts = list(sources.discover())
    rest = [a for a in arts if a.source == sources.REST]
    gis = [a for a in arts if a.source == sources.GIS]
    assert len(rest) == 16 and len(gis) == 4
    assert {a.name for a in rest} == set(schema.REST_KEYS)
    assert {a.name for a in gis} == set(schema.BOUNDARY_TABLES)


def test_rest_urls_name_their_fields_and_carry_no_key():
    for art in sources.discover():
        assert "apikey" not in art.url.lower()
        if art.source == sources.REST:
            assert art.url.startswith("https://dwr.state.co.us/Rest/GET/api/v2/")
            assert "fields=" + ",".join(art.metadata["fields"]) in art.url
            assert set(schema.REST_KEYS[art.name]) <= set(art.metadata["fields"])


def test_gis_urls_use_the_direct_file_path():
    urls = {a.name: a.url for a in sources.discover({"water_districts"})}
    assert urls == {"water_districts": "https://dnrftp.state.co.us/CDSS/GIS/Water_Districts.zip"}
