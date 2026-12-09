"""The request contract: what is fetched, from where, with which columns."""
from urllib.parse import parse_qs, urlparse

from dam_safety import sources


def test_discover_three_rest_tables_and_the_design_review():
    arts = {a.name: a for a in sources.discover()}
    assert set(arts) == {"jurisdictional", "non_jurisdictional", "livestock_erosion",
                         "design_review"}
    assert arts["design_review"].source == sources.SOCRATA


def test_urls_name_their_columns_and_carry_no_key():
    for art in sources.discover():
        assert "apikey" not in art.url.lower() and "app_token" not in art.url.lower()
        if art.source == sources.REST:
            assert art.url.startswith("https://dwr.state.co.us/Rest/GET/api/v2/damsafety/")
            assert "fields=" + ",".join(art.metadata["fields"]) in art.url
        else:
            q = parse_qs(urlparse(art.url).query)
            assert art.url.startswith("https://data.colorado.gov/resource/m6vb-k9fw.json")
            assert q["$select"] == [",".join(art.metadata["select"])]
