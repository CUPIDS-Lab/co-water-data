"""The request contract: four data.colorado.gov datasets, named columns, no token."""
from urllib.parse import parse_qs, urlparse

from water_supply_indices import schema, sources


def test_discover_four_socrata_datasets():
    arts = {a.name: a for a in sources.discover()}
    assert set(arts) == set(schema.TABLES)
    assert {a.metadata["dataset_id"] for a in arts.values()} == {
        "gs59-iraj", "m9cg-gqek", "xbs6-xrne", "izbn-diak"}


def test_urls_select_columns_and_carry_no_token():
    for art in sources.discover():
        assert art.url.startswith(f"https://data.colorado.gov/resource/{art.metadata['dataset_id']}.json?")
        q = parse_qs(urlparse(art.url).query)
        assert q["$select"] == [",".join(art.metadata["select"])]
        assert q["$order"] == [":id"]
        assert "app_token" not in art.url.lower()
        assert art.metadata["page"] == f"https://data.colorado.gov/d/{art.metadata['dataset_id']}"
