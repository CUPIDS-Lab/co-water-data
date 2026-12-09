"""The audit flags partial-coverage years and lists the fields left unread."""
import pandas as pd

from irrigated_lands import audit


def test_partial_years_are_flagged():
    p = pd.DataFrame({"region": ["div2"] * 5, "cal_year": [2015, 2015, 2016, 2016, 2016],
                      "water_district": [10, 11, 10, 10, 11],
                      "acres": [5000.0, 2000.0, 1000.0, 1500.0, 74.0]})
    cov = audit.coverage(p).set_index("cal_year")
    # district 11 in 2016 holds 74 acres: a stray, not a mapped district
    assert not cov.loc[2015, "partial"] and cov.loc[2016, "partial"]
    assert cov.loc[2016, "districts"] == 1


def test_summary_reports_unread_personal_fields(demo_frames):
    from irrigated_lands import config
    text = (config.AUDIT / "summary-latest.md").read_text()
    # the fixtures hold no well layer; the parcel ids are read, so not listed (#103)
    assert "## Personal information" in text and "`PARCEL_ID`" not in text
    assert "## Coverage" in text
