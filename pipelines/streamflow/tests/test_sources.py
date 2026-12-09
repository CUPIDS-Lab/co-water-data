"""Discover builds correct, parameterized URLs and honors the sites filter.

These are offline (no network): discover() only reads the seed and builds URLs.
They pin the source-specific request contract that the live probes confirmed
(USGS OGC parameter_code/statistic_id; DWR measType=Streamflow + min-measDate keys).
"""
from streamflow import config


def test_usgs_discover_builds_ogc_daily_url():
    """USGS retrieval uses the Water Data OGC API, not WaterServices (#74)."""
    src = config.get_sources()["usgs_nwis"]
    arts = list(src.discover(sites={"09095500"}))
    assert len(arts) == 1                                   # one site × one variable
    url = arts[0].url
    assert url.startswith("https://api.waterdata.usgs.gov/ogcapi/")
    assert "waterservices.usgs.gov" not in url
    assert "/collections/daily/items?" in url
    assert "monitoring_location_id=USGS-09095500" in url
    assert "parameter_code=00060" in url                    # discharge
    assert "statistic_id=00003" in url                      # daily mean
    assert "limit=50000" in url                             # server maximum
    assert "time=" not in url                               # full period of record
    assert "api_key" not in url.lower()                     # a key goes in a header
    assert arts[0].vintage == "ogcapi"
    assert arts[0].local_path.parent.name == "ogcapi"
    assert arts[0].local_path.name == "09095500_00060.json"
    assert arts[0].metadata["variable"] == "discharge_cfs"


def test_usgs_parser_follows_the_vintage():
    """New downloads use the OGC parser; raw files from the legacy API still parse."""
    import pytest
    from streamflow.sources import Artifact
    src = config.get_sources()["usgs_nwis"]

    def art(vintage):
        return Artifact("usgs_nwis", vintage, "u", config.ORIGINAL / "x.json", {})

    assert src.parser_module_for(art("ogcapi")) == "streamflow.parsers.usgs_waterdata"
    assert src.parser_module_for(art("current")) == "streamflow.parsers.usgs_nwis"
    with pytest.raises(ValueError, match="no usgs_nwis parser"):
        src.parser_module_for(art("v9"))


def test_dwr_discover_builds_surfacewater_url():
    src = config.get_sources()["dwr_cdss"]
    arts = list(src.discover(sites={"COLCAMCO"}))
    assert len(arts) == 1
    url = arts[0].url
    assert "surfacewater/surfacewatertsday/" in url
    assert "measType=Streamflow" in url                     # NOT DISCHRG
    assert "min-measDate=" in url and "max-measDate=" in url  # NOT startDate
    assert arts[0].metadata["site_id"] == "COLCAMCO"


def test_sites_filter_restricts_to_subset():
    src = config.get_sources()["usgs_nwis"]
    all_arts = list(src.discover())
    one = list(src.discover(sites={"09095500"}))
    assert len(all_arts) > len(one) == 1                    # seed has many gages


def test_dwr_url_never_carries_the_api_key(monkeypatch):
    """The key goes in the session's Token header; a URL is recorded as source_url."""
    monkeypatch.setattr(config, "CDSS_API_KEY", "k-123")
    for art in config.get_sources()["dwr_cdss"].discover(sites={"COLCAMCO"}):
        assert "apiKey" not in art.url and "k-123" not in art.url
