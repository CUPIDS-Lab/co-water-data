"""Clean transforms: in-scope filtering, X/Y point order, unknown parameter codes."""
import pandas as pd

from dwr_telemetry import clean, seed


def test_daily_keeps_only_in_scope_pairs():
    raw = pd.DataFrame({"abbrev": ["RIODELCO", "RIODELCO", "X"],
                        "parameter": ["DISCHRG", "GAGE_HT ", "GAGE_HT"],
                        "measDate": ["2026-12-01T00:00:00"] * 3, "measValue": [1.0, 2.0, 3.0]})
    scoped = pd.DataFrame({"abbrev": ["RIODELCO"], "parameter": ["GAGE_HT"]})
    out = clean.daily_table(raw, scoped)
    assert list(out["parameter"]) == ["GAGE_HT"] and list(out["measDate"]) == ["2026-12-01"]


def test_xy_points_count_within_each_curve():
    raw = pd.DataFrame({"shiftCurveName": ["A", "A", "B", "A"], "X": [0, 1, 0, 2], "Y": [0] * 4})
    assert list(clean.xy_table(raw, "shiftCurveName")["point"]) == [1, 2, 1, 3]


def test_series_missing_from_the_seed_is_flagged_new():
    inv = pd.DataFrame({"abbrev": ["A", "B"], "parameter": ["GAGE_HT", "PRECIP"]})
    committed = pd.DataFrame({"abbrev": ["A"], "parameter": ["GAGE_HT"], "scope": ["in"],
                              "scope_basis": ["x"]})
    out = clean.series_table(inv, committed).set_index("abbrev")["scope"]
    assert out["A"] == "in" and out["B"] == "new"


def test_parameters_table_marks_codes_outside_telemetryparams():
    s = pd.DataFrame({"abbrev": ["A", "B", "B"], "parameter": ["GAGE_HT", "DO", seed.NO_PARAMETER],
                      "parameterUnit": ["ft", "mg/l", None], "scope": ["in", "in", "out:x"],
                      "stationType": ["Stream Gage"] * 3})
    p = clean.parameters_table(s).set_index("parameter")
    assert bool(p.loc["GAGE_HT", "in_reference"]) and not bool(p.loc["DO", "in_reference"])
    assert p.loc[seed.NO_PARAMETER, "series_in_scope"] == 0


def test_a_day_dwr_sends_twice_keeps_the_last_modified_row(capsys):
    raw = pd.DataFrame({"abbrev": ["A"] * 3, "parameter": ["GAGE_HT"] * 3,
                        "measDate": ["2026-05-26"] * 2 + ["2026-05-27"],
                        "measValue": [2.0, 1.0, 3.0],
                        "modified": ["2026-05-28T10:00:00-06:00", "2026-05-27T09:00:00-06:00",
                                     "2026-05-28T10:00:00-06:00"]})
    scoped = pd.DataFrame({"abbrev": ["A"], "parameter": ["GAGE_HT"]})
    out = clean.daily_table(raw, scoped)
    assert list(out["measValue"]) == [2.0, 3.0]
    assert "dropped 1 repeated row(s)" in capsys.readouterr().out
