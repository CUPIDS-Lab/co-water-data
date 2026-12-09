"""Plausibility screen (#40): impossible values never reach data/processed.

Fixtures are trimmed real responses: Dillon's 70,235 ft elevation (DWR), a DWR
station that reports a gage height under ELEV (reclassified, #133), and a
negative Willow Creek release (RISE)."""
import json

import pandas as pd

from reservoir import clean, config, screen
from reservoir.parsers import dwr_cdss, reclamation_rise
from reservoir.sources import Artifact


def _dwr(fx, rid, param):
    art = Artifact("dwr_cdss", "current", "u", fx,
                   {"reservoir_id": rid, "reservoir_name": rid, "param": param})
    return dwr_cdss.parse(fx, art)


def _rise(fx, rid, variable):
    art = Artifact("reclamation_rise", "current", "u", fx,
                   {"reservoir_id": rid, "reservoir_name": rid, "variable": variable})
    return reclamation_rise.parse(fx, art)


def test_dillon_impossible_elevations_are_screened(fixtures_dir):
    df = _dwr(fixtures_dir / "dwr_cdss_dillon_elev_impossible_sample.json", "DILRESCO", "ELEV")
    kept, out = screen.screen(df)
    rules = dict(zip(out["datetime"].dt.strftime("%Y-%m-%d"), out["rule"]))
    assert rules == {
        "1996-07-18": "elevation_out_of_range",   # 14,326 ft
        "1996-07-19": "elevation_out_of_range",   # 70,235.71 ft
        "1999-10-13": "elevation_out_of_range",   # 14,908 ft
        "1999-10-14": "elevation_spike",          # 9,998 ft next to a ~9,016 ft pool
    }
    assert kept["value"].between(9_000, 9_100).all() and len(kept) == 3


def test_gage_height_reported_as_elev_is_reclassified(fixtures_dir):
    """A station whose ELEV is a stage (#133) is published as gage_height_ft."""
    df = _dwr(fixtures_dir / "dwr_cdss_gage_height_elev_sample.json", "BKIRESCO", "ELEV")
    kept, out = screen.screen(df)
    assert out.empty and len(kept) == len(df) == 39
    assert set(kept["variable"]) == {"gage_height_ft"}
    assert set(kept["concept"]) == {"reservoir.gage_height_ft"}


def test_negative_release_is_screened(fixtures_dir):
    df = _rise(fixtures_dir / "reclamation_rise_negative_release_sample.json",
               "willow-creek", "release_cfs")
    kept, out = screen.screen(df)
    assert len(out) == 3 and set(out["rule"]) == {"negative_release"}
    assert (kept["value"] >= 0).all() and len(kept) == 2


def test_zero_and_missing_values_pass(fixtures_dir):
    """Zeros (#39) and NAs are real states, not impossible values."""
    zeros = _rise(fixtures_dir / "reclamation_rise_release_zeros_sample.json",
                  "blue-mesa", "release_cfs")
    nulls = _rise(fixtures_dir / "reclamation_rise_storage_nulls_sample.json",
                  "blue-mesa", "storage_af")
    kept, out = screen.screen(pd.concat([zeros, nulls], ignore_index=True))
    assert out.empty and len(kept) == 8


def test_no_out_of_range_value_survives_to_processed(monkeypatch, tmp_path, fixtures_dir):
    """End to end through clean.run: the written CSV holds no value that fails a
    rule, and the screened rows are listed in data/audit."""
    orig, proc, aud = tmp_path / "original", tmp_path / "processed", tmp_path / "audit"
    for name, val in {"ORIGINAL": orig, "PROCESSED": proc, "AUDIT": aud,
                      "CANONICAL_CSV": proc / "reservoir-storage.csv",
                      "PROVENANCE_CSV": proc / "provenance.csv"}.items():
        monkeypatch.setattr(config, name, val)
    # Place the fixtures where discover() expects the raw responses.
    dwr_dir = orig / "dwr_cdss" / "current"
    rise_dir = orig / "reclamation_rise" / "current"
    dwr_dir.mkdir(parents=True)
    rise_dir.mkdir(parents=True)
    (dwr_dir / "DILRESCO_ELEV.json").write_text(
        (fixtures_dir / "dwr_cdss_dillon_elev_impossible_sample.json").read_text())
    (dwr_dir / "BKIRESCO_ELEV.json").write_text(
        (fixtures_dir / "dwr_cdss_gage_height_elev_sample.json").read_text())
    (rise_dir / "item_874.json").write_text(
        (fixtures_dir / "reclamation_rise_negative_release_sample.json").read_text())

    data, _ = clean.run(sources=["dwr_cdss", "reclamation_rise"])
    written = pd.read_csv(config.CANONICAL_CSV, parse_dates=["datetime"])
    # Dillon pool + Willow Creek releases + BKIRESCO stage (#133)
    assert len(written) == len(data) == 3 + 2 + 39
    _, still_bad = screen.screen(written)
    assert still_bad.empty
    elev = written[written["variable"] == "elevation_ft"]["value"]
    assert elev.between(*screen.ELEVATION_RANGE_FT).all()
    assert (written[written["variable"] == "release_cfs"]["value"] >= 0).all()

    summary = json.loads((aud / screen.SUMMARY_JSON).read_text())
    assert summary["by_rule"] == {"elevation_out_of_range": 3, "negative_release": 3,
                                  "elevation_spike": 1}
    assert len(pd.read_csv(aud / screen.SCREENED_CSV)) == summary["screened_rows"] == 7
    assert summary["gage_height_rows"] == 39
    assert summary["gage_height_by_reservoir"] == {"BKIRESCO": 39}
