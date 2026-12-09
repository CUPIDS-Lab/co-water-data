"""GHCN-Daily cross-check and the QA-flag dictionary (issue #81).

Fixtures are trimmed real responses: NCEI Access Data Service JSON for a SNOTEL
(Apishapa, USS0005M07S) and a CoCoRaHS station (US1COCH0031), and the flag
sections of the GHCN-Daily readme.txt.
"""
import csv
import json

import pandas as pd

from climate_stations import audit, config, ghcn, qaflags


def test_ghcn_id_mapping():
    assert ghcn.ghcn_id("NOAA", "USW00023065") == "USW00023065"
    assert ghcn.ghcn_id("CoCoRaHS", "US1COCH0031") == "US1COCH0031"
    assert ghcn.ghcn_id("NRCS", "05M07S") == "USS0005M07S"      # SNOTEL legacy code
    assert ghcn.ghcn_id("NRCS", "05L05") is None                # snow course: not in GHCN
    assert ghcn.ghcn_id("CoAgMet", "CTR01") is None
    url = ghcn.daily_url("USS0005M07S", "2025-01-01", "2025-01-31")
    assert "dataset=daily-summaries" in url and "includeAttributes=true" in url
    assert "units=standard" in url and "WESD" in url


def test_parse_snotel_and_flags(fixtures_dir):
    payload = json.loads((fixtures_dir / "ghcn_daily_snotel_sample.json").read_text())
    df = ghcn.parse(payload, "10419")
    swe = df[(df.variable == "swe_in") & (df.datetime == "2025-01-03")].iloc[0]
    assert swe["ghcn_value"] == 1.3 and swe["ghcn_flag"] == "C:T"   # SFLAG T = SNOTEL
    assert set(df["variable"]) >= {"precip_in", "swe_in", "temp_max_f", "snow_depth_in"}

    cocorahs = json.loads((fixtures_dir / "ghcn_daily_cocorahs_sample.json").read_text())
    flags = set(ghcn.parse(cocorahs, "4473").query("variable == 'precip_in'")["ghcn_flag"])
    assert flags == {"A:T C:N", "B:L C:N"}                          # positions kept


def test_reconcile_ghcn_finds_one_day_offset(tmp_path, fixtures_dir):
    payload = json.loads((fixtures_dir / "ghcn_daily_snotel_sample.json").read_text())
    g = ghcn.parse(payload, "10419")
    swe = g[g.variable == "swe_in"].set_index("datetime")["ghcn_value"]
    prcp = g[g.variable == "precip_in"].set_index("datetime")["ghcn_value"]
    rows = []
    for d, v in swe.items():   # CDSS SWE carries the GHCN/AWDB value one day later
        nxt = (pd.Timestamp(d) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        rows.append({"site_id": "10419", "datetime": nxt, "variable": "swe_in", "value": v,
                     "qa_flag": None})
    for d, v in prcp.items():  # precip is carried on the same date
        rows.append({"site_id": "10419", "datetime": d, "variable": "precip_in", "value": v,
                     "qa_flag": "C:T"})
    csv_path = tmp_path / "cs.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    stations = tmp_path / "stations.csv"
    pd.DataFrame([{"site_id": "10419", "network": "NRCS", "site_id_network": "05M07S"}]
                 ).to_csv(stations, index=False)

    res = audit.reconcile_ghcn(g, csv=csv_path, stations_csv=stations, write=False)
    res = res.set_index("variable")
    assert res.loc["precip_in", "agree_rate"] == 1.0
    assert res.loc["precip_in", "flag_agree_rate"] == 1.0
    assert res.loc["swe_in", "agree_rate_cdss_minus_1d"] == 1.0     # the shift is detected
    assert res.loc["swe_in", "ghcn_id"] == "USS0005M07S"


def test_qa_flag_dictionary_regenerates_and_decodes(fixtures_dir):
    readme = (fixtures_dir / "ghcnd_readme_flags.txt").read_text()
    built = qaflags.build_rows(readme)
    with open(config.LOOKUPS / "qa_flags.csv", newline="", encoding="utf-8") as fh:
        committed = list(csv.DictReader(fh))
    assert built == committed                                     # regenerable, not hand-edited
    roles = {(r["field"], r["code"]) for r in built if r["provider"] == "NOAA"}
    assert ("flagA", "T") in roles and ("flagB", "L") in roles and ("flagC", "N") in roles
    assert {r["provider"] for r in built} == {"NOAA", "CoAgMet", "NCWCD", "NRCS"}

    d = qaflags.load(config.LOOKUPS / "qa_flags.csv")
    a, c, t = qaflags.decode("A:T C:N D:0700", d)
    assert a["meaning"].startswith("trace of precipitation")
    assert c["meaning"].startswith("Community Collaborative Rain")
    assert t["role"].startswith("observation time")
    assert qaflags.decode("C:T", d)[0]["meaning"].startswith("SNOwpack TELemtry")  # T differs by position
