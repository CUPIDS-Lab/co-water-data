"""Gage heights reported under CDSS ELEV are published as gage_height_ft (#133).

Fixtures are trimmed real responses: Cheesman (CHERESCO), which reports stage
until 2012-09-11 and pool elevation from 2012-09-12; and DWR Horsetooth
(HORTOOCO), whose ~4,000 ft series drops to 4-1,014 ft for two weeks in 1999."""
import pandas as pd

from reservoir import schema, screen
from reservoir.parsers import dwr_cdss
from reservoir.sources import Artifact


def _dwr(fx, rid, param):
    art = Artifact("dwr_cdss", "current", "u", fx,
                   {"reservoir_id": rid, "reservoir_name": rid, "param": param})
    return dwr_cdss.parse(fx, art)


def _days(frame):
    return set(frame["datetime"].dt.strftime("%Y-%m-%d"))


def _cheesman(fixtures_dir):
    return _dwr(fixtures_dir / "dwr_cdss_cheresco_elev_stage_to_msl_sample.json",
                "CHERESCO", "ELEV")


def test_gage_height_is_a_canonical_variable():
    assert schema.VARIABLES["gage_height_ft"] == "ft"


def test_mixed_station_is_classified_per_period(fixtures_dir):
    """Stage through 2012-09-11 becomes gage_height_ft; elevation from
    2012-09-12 stays elevation_ft. No day carries both."""
    kept, _ = screen.screen(_cheesman(fixtures_dir))
    gage = kept[kept["variable"] == "gage_height_ft"]
    elev = kept[kept["variable"] == "elevation_ft"]
    assert gage["datetime"].max() < pd.Timestamp("2012-09-12") <= elev["datetime"].min()
    assert len(elev) == 28 and elev["value"].between(6_813, 6_814).all()
    assert gage["value"].between(166, 229).all()
    assert set(gage["unit"]) == {"ft"}
    assert set(gage["concept"]) == {"reservoir.gage_height_ft"}
    assert not _days(gage) & _days(elev)


def test_gage_height_jump_is_screened(fixtures_dir):
    """The last six stage days jump from ~167 ft to 350-748 ft before the switch
    to elevation: 350 ft is a spike off the rolling median, 748 ft is more than
    300 ft from the series' median stage as well."""
    kept, out = screen.screen(_cheesman(fixtures_dir))
    rules = dict(zip(out["datetime"].dt.strftime("%Y-%m-%d"), out["rule"]))
    assert rules == {**{f"2012-09-{d:02d}": "gage_height_spike" for d in range(6, 11)},
                     "2012-09-11": "gage_height_off_series"}
    assert (kept["variable"] == "gage_height_ft").sum() == 44 - 6


def test_short_low_run_in_an_elevation_series_stays_screened(fixtures_dir):
    """Two weeks of 4-1,014 ft inside a ~4,000 ft series is too short to be a
    stage period: screened as out of range, never published as a gage height."""
    df = _dwr(fixtures_dir / "dwr_cdss_hortooco_elev_short_low_run_sample.json",
              "HORTOOCO", "ELEV")
    kept, out = screen.screen(df)
    assert set(kept["variable"]) == {"elevation_ft"}
    assert kept["value"].dropna().between(3_900, 4_200).all() and len(kept) == 14
    low = out[out["value"] < screen.ELEVATION_RANGE_FT[0]]
    assert len(low) == 13 and set(low["rule"]) == {"elevation_out_of_range"}


def test_stuck_placeholder_run_is_not_a_gage_height():
    """A long run of one repeated value (DWR Horsetooth reads exactly 0 for 44
    days in 1997) is a placeholder, not a stage record."""
    days = pd.date_range("1997-06-03", periods=44, freq="D")
    df = pd.DataFrame({"source": "dwr_cdss", "reservoir_id": "HORTOOCO",
                       "datetime": days, "variable": "elevation_ft", "value": 0.0,
                       "unit": "ft", "concept": "reservoir.elevation_ft"})
    kept, out = screen.screen(df)
    assert kept.empty and set(out["rule"]) == {"elevation_out_of_range"}


def test_rise_elevations_are_never_reclassified(fixtures_dir):
    """Only CDSS mixes stage into ELEV; a low RISE elevation stays screened."""
    df = _cheesman(fixtures_dir).assign(source="reclamation_rise")
    kept, out = screen.screen(df)
    assert "gage_height_ft" not in set(kept["variable"])
    assert (out["rule"] == "elevation_out_of_range").sum() == 44
