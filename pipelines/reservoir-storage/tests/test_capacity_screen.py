"""Storage screens against each reservoir's capacity and its own elevation (#134).

Fixtures are trimmed real responses: Dillon's 3.6-20.3 million acre-ft storage
readings (DWR), Bear Creek's 391,113 acre-ft day and its flat 41,932 acre-ft run
(DWR), BKIRESCO storage on gage-height days (DWR), and Horsetooth's zero storage
beside a 5,000.00 ft placeholder elevation (RISE)."""
import csv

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


def _days(frame):
    return dict(zip(frame["datetime"].dt.strftime("%Y-%m-%d"), frame["rule"]))


SEED_CAPS = screen.load_capacities(config.CAPACITIES_CSV)
DILLON_BAD = ["1996-07-18", "1996-07-19", "1999-10-13", "1999-10-14"]


def test_dillon_storage_above_capacity_is_screened(fixtures_dir):
    df = _dwr(fixtures_dir / "dwr_cdss_dillon_storage_impossible_sample.json",
              "DILRESCO", "STORAGE")
    kept, out = screen.screen(df, SEED_CAPS)
    assert _days(out) == {d: "storage_above_capacity" for d in DILLON_BAD}
    assert kept["value"].between(250_000, 252_000).all() and len(kept) == 3


def test_storage_on_screened_elevation_day_is_screened_without_capacities(fixtures_dir):
    """The cheap rule alone catches all four Dillon days: each one's elevation is
    out of range above 12,500 ft or a spike."""
    df = pd.concat([
        _dwr(fixtures_dir / "dwr_cdss_dillon_elev_impossible_sample.json", "DILRESCO", "ELEV"),
        _dwr(fixtures_dir / "dwr_cdss_dillon_storage_impossible_sample.json",
             "DILRESCO", "STORAGE"),
    ], ignore_index=True)
    _, out = screen.screen(df)
    storage = out[out["variable"] == "storage_af"]
    assert _days(storage) == {d: "storage_from_screened_elevation" for d in DILLON_BAD}


def test_gage_height_days_keep_their_storage(fixtures_dir):
    """A stage reported under ELEV is a gage height (#133), not a bad reading:
    it is published as gage_height_ft and the same day's storage is published."""
    df = pd.concat([
        _dwr(fixtures_dir / "dwr_cdss_gage_height_elev_sample.json", "BKIRESCO", "ELEV"),
        _dwr(fixtures_dir / "dwr_cdss_gage_height_storage_sample.json", "BKIRESCO", "STORAGE"),
    ], ignore_index=True)
    kept, out = screen.screen(df, SEED_CAPS)
    assert out.empty
    assert (kept["variable"] == "storage_af").sum() == 5
    assert (kept["variable"] == "gage_height_ft").sum() == 39


def test_horsetooth_placeholder_zero_storage_is_screened(fixtures_dir):
    df = pd.concat([
        _rise(fixtures_dir / "reclamation_rise_horsetooth_placeholder_elev_sample.json",
              "horsetooth", "elevation_ft"),
        _rise(fixtures_dir / "reclamation_rise_horsetooth_zero_storage_sample.json",
              "horsetooth", "storage_af"),
    ], ignore_index=True)
    kept, out = screen.screen(df, SEED_CAPS)
    zero_days = {"1987-03-03", "1987-03-04", "1987-03-05"}
    assert _days(out[out["variable"] == "storage_af"]) == dict.fromkeys(
        zero_days, "storage_from_screened_elevation")
    assert _days(out[out["variable"] == "elevation_ft"]) == dict.fromkeys(
        zero_days, "elevation_spike")
    assert (kept.loc[kept["variable"] == "storage_af", "value"] > 128_000).all()


def test_bear_creek_capacity_and_flat_run(fixtures_dir):
    """391,113 acre-ft is above Bear Creek's 75,000 acre-ft capacity and is
    removed; the flat 41,932 acre-ft run is within the flood pool, so it stays
    published and is listed for review."""
    df = _dwr(fixtures_dir / "dwr_cdss_bear_creek_storage_sample.json", "BCRRESCO", "STORAGE")
    kept, out = screen.screen(df, SEED_CAPS)
    assert _days(out) == {"1996-10-15": "storage_above_capacity"}
    runs = screen.flat_storage_runs(kept, screen.load_normal_storage(config.CAPACITIES_CSV))
    assert runs[["start", "end", "days", "storage_af"]].to_dict(orient="records") == [
        {"start": "2005-04-15", "end": "2005-05-12", "days": 28, "storage_af": 41_932.0}]


def test_capacity_margin_and_missing_capacity(fixtures_dir):
    """A value within the margin passes; a reservoir without a capacity is not
    checked by the capacity rule."""
    df = _dwr(fixtures_dir / "dwr_cdss_bear_creek_storage_sample.json", "BCRRESCO", "STORAGE")
    within = {("dwr_cdss", "BCRRESCO"): 391_112.815 / (1 + screen.CAPACITY_TOLERANCE)}
    _, out = screen.screen(df, within)
    assert out.empty
    _, out = screen.screen(df, {("dwr_cdss", "OTHER"): 1.0})
    assert out.empty


def test_capacity_seed_covers_every_reservoir():
    """The seed has one row per reservoir in reservoirs.csv, and each capacity
    names its basis."""
    with (config.LOOKUPS / "reservoirs.csv").open(newline="") as fh:
        seed = {(r["source"], r["reservoir_id"]) for r in csv.DictReader(fh)}
    with config.CAPACITIES_CSV.open(newline="") as fh:
        caps = list(csv.DictReader(fh))
    assert {(r["source"], r["reservoir_id"]) for r in caps} == seed
    for r in caps:
        assert bool(r["capacity_af"]) == bool(r["capacity_basis"])
    assert SEED_CAPS[("dwr_cdss", "DILRESCO")] == 305_000
    assert len(SEED_CAPS) >= 120


def test_capacity_screen_runs_in_clean(monkeypatch, tmp_path, fixtures_dir):
    """End to end through clean.run: Dillon's impossible storage never reaches
    the CSV, and the flat-run report is written."""
    orig, proc, aud = tmp_path / "original", tmp_path / "processed", tmp_path / "audit"
    for name, val in {"ORIGINAL": orig, "PROCESSED": proc, "AUDIT": aud,
                      "CANONICAL_CSV": proc / "reservoir-storage.csv",
                      "PROVENANCE_CSV": proc / "provenance.csv"}.items():
        monkeypatch.setattr(config, name, val)
    dwr_dir = orig / "dwr_cdss" / "current"
    dwr_dir.mkdir(parents=True)
    (dwr_dir / "DILRESCO_STORAGE.json").write_text(
        (fixtures_dir / "dwr_cdss_dillon_storage_impossible_sample.json").read_text())
    (dwr_dir / "BCRRESCO_STORAGE.json").write_text(
        (fixtures_dir / "dwr_cdss_bear_creek_storage_sample.json").read_text())

    clean.run(sources=["dwr_cdss"])
    written = pd.read_csv(config.CANONICAL_CSV, parse_dates=["datetime"])
    dil = written[written["reservoir_id"] == "DILRESCO"]["value"]
    assert len(dil) == 3 and dil.max() < 305_000
    assert written.loc[written["reservoir_id"] == "BCRRESCO", "value"].max() < 75_000
    runs = pd.read_csv(aud / screen.FLAT_RUNS_CSV)
    assert runs["reservoir_id"].tolist() == ["BCRRESCO"]
    assert "Flat-lined storage runs" in screen.summary_markdown(aud)
