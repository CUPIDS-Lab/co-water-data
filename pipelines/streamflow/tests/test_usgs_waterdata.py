"""Parser test for the USGS Water Data OGC API (vintage ``ogcapi``, #74).

The fixture is a real (trimmed) ``daily`` response for Colorado River near Cameo
(09095500), 2024-06-01..03 — the same three days as the legacy WaterServices
fixture, so the two vintages can be checked against each other.
"""
from pathlib import Path

import pytest

from streamflow.parsers import usgs_nwis, usgs_waterdata
from streamflow.sources import Artifact

META = {"site_id": "09095500", "site_name": "COLORADO RIVER NEAR CAMEO, CO.",
        "variable": "discharge_cfs", "param_cd": "00060"}


def _artifact(path: Path, vintage: str = "ogcapi") -> Artifact:
    return Artifact(source="usgs_nwis", vintage=vintage, url="https://example/test",
                    local_path=path, metadata=META)


def test_parses_canonical_schema(fixtures_dir):
    fx = fixtures_dir / "usgs_waterdata_sample.json"
    df = usgs_waterdata.parse(fx, _artifact(fx))
    assert len(df) == 3
    assert df["source"].unique().tolist() == ["usgs_nwis"]       # same record, new API
    assert df["vintage"].unique().tolist() == ["ogcapi"]
    assert df["unit"].unique().tolist() == ["cfs"]               # "ft^3/s" -> canonical
    assert df["concept"].unique().tolist() == ["streamflow.discharge_cfs"]
    assert df["site_name"].unique().tolist() == [META["site_name"]]  # from the seed


def test_known_value(fixtures_dir):
    fx = fixtures_dir / "usgs_waterdata_sample.json"
    latest = usgs_waterdata.parse(fx, _artifact(fx)).sort_values("datetime").iloc[-1]
    assert latest["value"] == 12400.0                 # 2024-06-03 daily mean, cfs
    assert latest["site_id"] == "09095500"            # "USGS-" prefix stripped
    assert str(latest["datetime"].date()) == "2024-06-03"
    assert latest["qa_flag"] == "A"                   # Approved


def test_matches_legacy_vintage(fixtures_dir):
    """Same gage and days through both APIs: identical values and flags."""
    new = usgs_waterdata.parse(fixtures_dir / "usgs_waterdata_sample.json",
                               _artifact(fixtures_dir / "usgs_waterdata_sample.json"))
    old = usgs_nwis.parse(fixtures_dir / "usgs_nwis_sample.json",
                          _artifact(fixtures_dir / "usgs_nwis_sample.json", "current"))
    cols = ["site_id", "datetime", "variable", "value", "unit", "qa_flag"]
    assert new[cols].reset_index(drop=True).equals(old[cols].reset_index(drop=True))


def test_no_data_site_is_empty_not_error(tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text('{"type": "FeatureCollection", "features": []}')
    assert usgs_waterdata.parse(empty, _artifact(empty)).empty


@pytest.mark.parametrize("approval,qualifier,expected", [
    ("Approved", None, "A"),
    ("Provisional", None, "P"),
    ("Approved", ["ESTIMATED"], "A e"),               # NWIS code for estimated
    ("Provisional", ["ESTIMATED", "ICE"], "P e Ice"),
    ("Provisional", ["SEASONAL"], "P Ssn"),           # legacy NWIS codes, so flags
    ("Approved", ["REVISED"], "A R"),                 # compare across vintages
    ("Provisional", ["DRY", "ZEROFLOW"], "P DRY ZFL"),
    ("Approved", ["OTHERAGENCY"], "A OTHERAGENCY"),   # new information, kept verbatim
    (None, None, None),
])
def test_qa_flag_keeps_legacy_codes(approval, qualifier, expected):
    assert usgs_waterdata.qa_flag(approval, qualifier) == expected


def test_unexpected_unit_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"features": [{"properties": {"time": "2024-06-01", "value": "1",'
                   ' "unit_of_measure": "m^3/s", "parameter_code": "00060",'
                   ' "monitoring_location_id": "USGS-09095500"}}]}')
    with pytest.raises(ValueError, match="unexpected unit"):
        usgs_waterdata.parse(bad, _artifact(bad))
