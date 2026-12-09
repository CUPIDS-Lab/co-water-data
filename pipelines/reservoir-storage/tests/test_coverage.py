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
    gaps = audit.coverage_gaps()
    reasons = {m["reservoir_id"]: m["reason"] for m in gaps["missing"]}
    assert reasons == {"TWIRESCO": "fetch_error", "4103652A": "no_data"}
    assert gaps["expected"] == 4 and gaps["present"] == 2
    assert "403" in next(m["detail"] for m in gaps["missing"] if m["reservoir_id"] == "TWIRESCO")
    assert json.loads((config.AUDIT / "coverage_gaps.json").read_text()) == gaps
