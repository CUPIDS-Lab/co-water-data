"""Coverage gate (#41): an expected reservoir missing from the CSV is reported
with the reason, so a throttled (silently dropped) reservoir is never mistaken
for one that has no data."""
import json
import shutil

import pandas as pd

from reservoir import audit, config

# Real 403 record from the 2026-12-09 pull (CDSS daily limit reached).
_URL = ("https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/telemetrytimeseriesday/"
        "?format=json&abbrev=TWIRESCO&parameter=STORAGE&pageSize=50000"
        "&startDate=01%2F01%2F1900&endDate=12%2F09%2F2026")
_403 = {"source": "dwr_cdss", "url": _URL, "file": "TWIRESCO_STORAGE.json",
        "error": f"HTTPError: 403 Client Error: Forbidden for url: {_URL}",
        "at": "2026-12-09T06:23:04.644518Z"}

SEED = """source,reservoir_id,reservoir_name,basin,rise_item_ids,latitude,longitude,elevation_ft,county,start_date,end_date,notes
dwr_cdss,DILRESCO,DILLON RESERVOIR,36,,,,,,1984-06-01,2026-06-23,
dwr_cdss,TWIRESCO,TWIN LAKES RESERVOIR,11,,,,,,1990-01-01,2026-06-23,
dwr_cdss,4103652A,GARNET MESA RESERVOIR,41,,,,,,2022-01-01,2026-06-20,
dwr_cdss,OLDRESCO,DECOMMISSIONED,1,,,,,,1990-01-01,2021-03-01,
reclamation_rise,blue-mesa,Blue Mesa Reservoir,Gunnison,"{""storage_af"": 76}",,,,,,,
"""


def _setup(monkeypatch, tmp_path):
    lookups, aud, proc = tmp_path / "lookups", tmp_path / "audit", tmp_path / "processed"
    for d in (lookups, aud, proc):
        d.mkdir()
    (lookups / "reservoirs.csv").write_text(SEED)
    shutil.copy(config.SOURCES_YAML, lookups / "sources.yaml")
    for name, val in {"LOOKUPS": lookups, "AUDIT": aud, "PROCESSED": proc,
                      "ORIGINAL": tmp_path / "original",
                      "CANONICAL_CSV": proc / "reservoir-storage.csv"}.items():
        monkeypatch.setattr(config, name, val)
    pd.DataFrame({"source": ["dwr_cdss", "reclamation_rise"],
                  "reservoir_id": ["DILRESCO", "blue-mesa"],
                  "value": [204746.0, 309743.05]}).to_csv(config.CANONICAL_CSV, index=False)
    (aud / "fetch_errors.json").write_text(json.dumps([_403]))
    (aud / "fetch_nodata.json").write_text(json.dumps([
        {"source": "dwr_cdss", "url": "u", "file": f"4103652A_{p}.json"} for p in ("STORAGE", "ELEV")]))


def test_expected_set_skips_stale_stations(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    exp = audit.expected_reservoirs()
    assert set(exp["reservoir_id"]) == {"DILRESCO", "TWIRESCO", "4103652A", "blue-mesa"}


def test_gaps_separate_throttle_from_no_data(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(audit, "KNOWN_EMPTY", {})   # the gate without the #201 list
    gaps = audit.coverage_gaps()
    reasons = {m["reservoir_id"]: m["reason"] for m in gaps["missing"]}
    assert reasons == {"TWIRESCO": "fetch_error", "4103652A": "no_data"}
    assert gaps["expected"] == 4 and gaps["present"] == 2
    assert "403" in next(m["detail"] for m in gaps["missing"] if m["reservoir_id"] == "TWIRESCO")
    assert json.loads((config.AUDIT / "coverage_gaps.json").read_text()) == gaps


# ── known-empty stations (#201) ─────────────────────────────────────────────


def _all_present_but_garnet(extra=None):
    """Every seed station present except Garnet Mesa, and no fetch errors."""
    vals = {"DILRESCO": 204746.0, "TWIRESCO": 120000.0, **(extra or {})}
    pd.DataFrame({"source": ["dwr_cdss"] * len(vals) + ["reclamation_rise"],
                  "reservoir_id": [*vals, "blue-mesa"],
                  "value": [*vals.values(), 309743.05]}).to_csv(config.CANONICAL_CSV,
                                                                index=False)
    (config.AUDIT / "fetch_errors.json").write_text("[]")


def test_known_empty_station_does_not_fail_the_gate(monkeypatch, tmp_path):
    """Garnet Mesa returns only nulls: listed every run, never counted missing."""
    _setup(monkeypatch, tmp_path)
    _all_present_but_garnet()
    gaps = audit.coverage_gaps()
    assert gaps["missing"] == [] and gaps["missing_by_reason"] == {}
    assert gaps["expected"] == 4 and gaps["present"] == 3
    (ke,) = gaps["known_empty"]
    assert ke["reservoir_id"] == "4103652A" and not ke["has_data"]
    assert ke["found"] == "no_data" and ke["since"] == "2026-12-09" and ke["reason"]
    assert gaps["known_empty_with_data"] == []
    md = audit.coverage_markdown(gaps)
    assert "4103652A" in md and "now has values" not in md


def test_any_other_missing_station_still_fails_the_gate(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    gaps = audit.coverage_gaps()
    assert [(m["reservoir_id"], m["reason"]) for m in gaps["missing"]] == [
        ("TWIRESCO", "fetch_error")]
    assert gaps["missing_by_reason"] == {"fetch_error": 1}
    assert "TWIRESCO" in audit.coverage_markdown(gaps)


def test_known_empty_station_with_values_is_flagged(monkeypatch, tmp_path):
    """If DWR starts reporting Garnet Mesa, the audit says so loudly, without failing."""
    _setup(monkeypatch, tmp_path)
    _all_present_but_garnet(extra={"4103652A": 812.0})
    gaps = audit.coverage_gaps()
    assert gaps["missing"] == [] and gaps["present"] == 4
    assert [k["reservoir_id"] for k in gaps["known_empty_with_data"]] == ["4103652A"]
    assert gaps["known_empty"][0]["has_data"] and "found" not in gaps["known_empty"][0]
    md = audit.coverage_markdown(gaps)
    assert "now has values" in md and "**has data**" in md


def test_known_empty_stations_stay_in_the_seed():
    """The list marks seed stations; it never replaces them (#201)."""
    seed = pd.read_csv(config.LOOKUPS / "reservoirs.csv", dtype=str)
    keys = set(zip(seed["source"], seed["reservoir_id"]))
    for key, info in audit.KNOWN_EMPTY.items():
        assert key in keys
        assert info["reason"] and info["since"] and info["decision"]
