"""Snow-course survey dates (#222): a value whose ``collectionDate`` is missing, more
than 45 days from its survey period, or shared with another survey of the same
station is dated from its period, never dropped. Fixtures are trimmed real AWDB
responses (2026-12-09):

- Ironton Park ``07M06`` 2017: the Feb 1 survey has no ``collectionDate``.
- Lake Irene ``05J10`` 1985-86: the WY1986 May 1 / May 15 / June 1 surveys are dated
  1985-09-01 / 1985-10-15 / 1985-11-01, and the Mar 1 survey 1986-05-01; the Feb 1
  survey (dated 1986-03-01) then collides with the repaired Mar 1 survey.
- Yampa View ``06J10`` 1958: the Feb 1 and Mar 1 surveys are both dated 1958-03-01.
- North Inlet Grand Lake ``05J09`` 2010: SWE has no ``collectionDate`` but snow depth
  of the same survey does.
"""
import pandas as pd

from snowpack import survey_dates
from snowpack.parsers import _awdb, nrcs_snowcourse
from snowpack.sources import Artifact


def _parse(fixtures_dir, name, site_id, site_name):
    fx = fixtures_dir / name
    art = Artifact("nrcs_snowcourse", "current", "u", fx,
                   {"site_id": site_id, "site_name": site_name, "date_field": "collectionDate"})
    return nrcs_snowcourse.parse(fx, art), _awdb.survey_date_report(fx, art, source="nrcs_snowcourse")


def _at(df, variable, day):
    row = df[(df["variable"] == variable) & (df["datetime"] == pd.Timestamp(day))]
    assert len(row) == 1, (variable, day, row)
    return row.iloc[0]


def test_period_date_convention():
    # monthPart "2" of month M = the first-of-month survey of M+1; "1" = mid-month of M
    assert survey_dates.period_date(1986, 4, "2") == pd.Timestamp("1986-05-01")
    assert survey_dates.period_date(1986, 5, "1") == pd.Timestamp("1986-05-15")
    assert survey_dates.period_date(2025, 12, "2") == pd.Timestamp("2026-01-01")
    assert survey_dates.period_date(2025, 12, None) is None


def test_missing_date_is_dated_from_period(fixtures_dir):
    df, report = _parse(fixtures_dir, "nrcs_snowcourse_ironton_park_2017.json",
                        "07M06:CO:SNOW", "Ironton Park")
    assert len(df) == 8  # nothing dropped: 4 surveys x SWE + depth
    swe = _at(df, "swe_in", "2017-02-01")
    assert swe["value"] == 13.8
    assert swe["qa_flag"] == "P dated_by_period:missing"
    assert pd.isna(swe["collection_date_reported"])  # nothing was reported
    assert {r["repair"] for r in report} == {survey_dates.FLAG_MISSING}
    assert len(report) == 2


def test_far_date_is_dated_from_period(fixtures_dir):
    df, _ = _parse(fixtures_dir, "nrcs_snowcourse_lake_irene_1986.json",
                   "05J10:CO:SNOW", "Lake Irene")
    assert not (df["datetime"] == pd.Timestamp("1985-09-01")).any()
    may1 = _at(df, "swe_in", "1986-05-01")
    assert may1["value"] == 41.0
    assert may1["qa_flag"] == "dated_by_period:far"
    assert may1["collection_date_reported"] == "1985-09-01"
    assert _at(df, "swe_in", "1986-05-15")["collection_date_reported"] == "1985-10-15"
    # a good 1985 survey is untouched
    ok = _at(df, "swe_in", "1985-03-26")
    assert ok["value"] == 17.8 and pd.isna(ok["qa_flag"]) and pd.isna(ok["collection_date_reported"])


def test_far_repair_that_lands_on_another_survey_moves_both(fixtures_dir):
    # Mar 1 survey (dated 1986-05-01) -> 1986-03-01, where the Feb 1 survey sat;
    # the Feb 1 survey moves to its own period date instead of being dropped.
    df, report = _parse(fixtures_dir, "nrcs_snowcourse_lake_irene_1986.json",
                        "05J10:CO:SNOW", "Lake Irene")
    assert len(df) == 24
    assert _at(df, "swe_in", "1986-03-01")["value"] == 30.7
    feb = _at(df, "swe_in", "1986-02-01")
    assert feb["value"] == 19.2
    assert feb["qa_flag"] == "dated_by_period:collision"
    assert feb["collection_date_reported"] == "1986-03-01"
    repairs = pd.DataFrame(report)
    assert (repairs["repair"].value_counts().to_dict()
            == {"dated_by_period:far": 8, "dated_by_period:collision": 2})


def test_two_surveys_on_one_date_both_kept(fixtures_dir):
    df, report = _parse(fixtures_dir, "nrcs_snowcourse_yampa_view_1958.json",
                        "06J10:CO:SNOW", "Yampa View")
    assert len(df) == 8  # before #222 one of the two surveys was dropped
    feb, mar = _at(df, "swe_in", "1958-02-01"), _at(df, "swe_in", "1958-03-01")
    assert (feb["value"], mar["value"]) == (10.9, 12.4)
    assert feb["qa_flag"] == "dated_by_period:collision"
    assert feb["collection_date_reported"] == "1958-03-01"
    # the Mar 1 survey was already on its period date: kept as reported, not flagged
    assert pd.isna(mar["qa_flag"]) and pd.isna(mar["collection_date_reported"])
    assert len(report) == 2 and all(r["datetime"] == "1958-02-01" for r in report)


def test_date_missing_on_one_element_uses_the_survey_date(fixtures_dir):
    df, report = _parse(fixtures_dir, "nrcs_snowcourse_north_inlet_2010.json",
                        "05J09:CO:SNOW", "North Inlet Grand Lake")
    # SWE and depth of one survey stay on one day (the depth's collectionDate)
    for day, swe in (("2010-01-28", 1.8), ("2010-02-28", 3.7), ("2010-03-27", 3.4)):
        assert _at(df, "swe_in", day)["value"] == swe
        assert len(df[df["datetime"] == pd.Timestamp(day)]) == 2
    assert df["collection_date_reported"].isna().all() and report == []


def test_report_and_summary(fixtures_dir, tmp_path):
    _, report = _parse(fixtures_dir, "nrcs_snowcourse_lake_irene_1986.json",
                       "05J10:CO:SNOW", "Lake Irene")
    summary = survey_dates.write_report(pd.DataFrame(report), tmp_path)
    csv = pd.read_csv(tmp_path / survey_dates.REPORT_CSV)
    assert list(csv.columns) == survey_dates.REPORT_COLUMNS
    assert len(csv) == summary["values"] == 10
    assert summary["surveys_by_repair"] == {"dated_by_period:far": 4,
                                            "dated_by_period:collision": 1}
    md = survey_dates.summary_markdown(tmp_path)
    assert "survey_date_repairs.csv" in md and "| `dated_by_period:far` | 8 | 4 |" in md


def test_unaffected_course_has_no_repairs(fixtures_dir):
    df, report = _parse(fixtures_dir, "nrcs_snowcourse_sample.json", "06L02:CO:SNOW", "Park Cone")
    assert report == [] and df["collection_date_reported"].isna().all()
    assert (df["qa_flag"] == "P").all()


def test_clean_writes_the_repairs_csv(fixtures_dir, tmp_path, monkeypatch):
    import shutil

    from snowpack import clean, config
    for name, path in (("ORIGINAL", tmp_path / "original"), ("PROCESSED", tmp_path / "processed"),
                       ("AUDIT", tmp_path / "audit"),
                       ("CANONICAL_CSV", tmp_path / "processed" / "snowpack.csv"),
                       ("PROVENANCE_CSV", tmp_path / "processed" / "provenance.csv")):
        monkeypatch.setattr(config, name, path)
    raw = tmp_path / "original" / "nrcs_snowcourse" / "current" / "05J10_CO_SNOW.json"
    raw.parent.mkdir(parents=True)
    shutil.copy(fixtures_dir / "nrcs_snowcourse_lake_irene_1986.json", raw)
    data, _ = clean.run(sources=["nrcs_snowcourse"], sites={"05J10:CO:SNOW"})
    assert len(data) == 24
    repairs = pd.read_csv(tmp_path / "audit" / survey_dates.REPORT_CSV)
    assert len(repairs) == 10 and set(repairs["site_id"]) == {"05J10:CO:SNOW"}
    published = pd.read_csv(tmp_path / "processed" / "snowpack.csv")
    assert published["collection_date_reported"].notna().sum() == 10
