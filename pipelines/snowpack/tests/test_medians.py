"""NRCS's published medians as the normal for basin % of normal (issue #223).

The fixture ``nrcs_median_sample.json`` is a real AWDB response
(``centralTendencyType=MEDIAN``, WTEQ, 2020-01-29 to 2020-02-04) trimmed to three
SNOTEL stations: Park Cone (680, NRCS publishes a median), Trapper Lake (827) and
Elkhead Divide (1252, started 2016), for which NRCS publishes none. All offline.
"""
import json
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from snowpack import audit, config, medians, pipeline, snapshots


@pytest.fixture
def median_frame(fixtures_dir):
    return medians.parse(fixtures_dir / "nrcs_median_sample.json")


def _sites(tmp_path):
    p = tmp_path / "sites.csv"
    pd.DataFrame([
        {"source": "nrcs_snotel", "site_id": "680:CO:SNTL", "station_id": "680",
         "site_name": "Park Cone", "basin": "Gunnison", "network": "SNTL"},
        {"source": "nrcs_snotel", "site_id": "827:CO:SNTL", "station_id": "827",
         "site_name": "Trapper Lake", "basin": "White", "network": "SNTL"},
        {"source": "nrcs_snotel", "site_id": "1252:CO:SNTL", "station_id": "1252",
         "site_name": "Elkhead Divide", "basin": "Yampa-Green", "network": "SNTL"},
    ]).to_csv(p, index=False)
    return p


def _processed(tmp_path, values):
    """``values``: (site_id, site_name, date, swe) tuples → a snowpack.csv."""
    rows = [{"source": "nrcs_snotel", "vintage": "current", "site_id": s, "site_name": n,
             "datetime": d, "variable": "swe_in", "value": v, "unit": "in",
             "qa_flag": "V", "concept": "snowpack.swe_in"} for s, n, d, v in values]
    csv = tmp_path / "snowpack.csv"
    pd.DataFrame(rows).to_csv(csv, index=False)
    return csv


def test_parse_keeps_only_values_with_an_nrcs_median(median_frame):
    assert list(median_frame.columns) == medians.COLUMNS
    assert set(median_frame["site_id"]) == {"680:CO:SNTL"}      # 827 and 1252: no median
    park = median_frame.set_index("date")["median_swe_in"]
    assert len(park) == 7
    assert park[pd.Timestamp("2020-02-04")] == 6.1
    assert park[pd.Timestamp("2020-01-31")] == 6.0


def test_one_request_url_contract():
    art = medians.artifact("2026-12-08", ["827:CO:SNTL", "680:CO:SNTL", "680:CO:SNTL"])
    q = {k: v[0] for k, v in parse_qs(urlparse(art.url).query).items()}
    assert q["stationTriplets"] == "680:CO:SNTL,827:CO:SNTL"    # all stations, one request
    assert q["elements"] == "WTEQ"
    assert q["duration"] == "DAILY"
    assert q["centralTendencyType"] == "MEDIAN"
    assert (q["beginDate"], q["endDate"]) == ("2026-12-02", "2026-12-08")  # 7-day window
    assert not any("key" in k.lower() or "token" in k.lower() for k in q)  # AWDB needs none
    assert art.local_path == medians.raw_path("2026-12-08")
    assert art.local_path.name == "WTEQ_median_2026-12-08.json"


def test_basin_uses_nrcs_median_and_leaves_out_stations_without_one(tmp_path, median_frame):
    # Elkhead Divide has five earlier Feb-04 values in the pipeline's own record: the old
    # method would have recomputed a median from them. NRCS publishes none, so it is out.
    earlier = [("1252:CO:SNTL", "Elkhead Divide", f"{y}-02-04", 10.0) for y in range(2017, 2020)]
    csv = _processed(tmp_path, earlier + [
        ("680:CO:SNTL", "Park Cone", "2020-02-04", 6.9),
        ("827:CO:SNTL", "Trapper Lake", "2020-02-04", 4.5),
        ("1252:CO:SNTL", "Elkhead Divide", "2020-02-04", 13.9),
    ])
    out = audit.basin_percent_normal(csv=csv, sites_csv=_sites(tmp_path),
                                     medians_frame=median_frame).set_index("basin")
    assert list(out.index) == ["Gunnison", "STATEWIDE"]         # White, Yampa-Green: no median
    assert out.loc["Gunnison", "normal_swe_in"] == 6.1           # NRCS's median, not recomputed
    assert out.loc["Gunnison", "pct_of_normal"] == 113           # 100 × 6.9 / 6.1
    assert out.loc["STATEWIDE", "stations"] == 1
    assert out.loc["STATEWIDE", "pct_of_normal"] == 113
    excluded = out.attrs["excluded"]
    assert list(excluded.columns) == audit.EXCLUDED_COLUMNS
    assert set(excluded["site_id"]) == {"827:CO:SNTL", "1252:CO:SNTL"}
    assert set(excluded["reason"]) == {"no NRCS median"}
    assert "Elkhead Divide" in audit.excluded_markdown(excluded)


def test_lagging_station_uses_the_median_for_its_own_date(tmp_path, median_frame):
    # AWDB attaches a median only to a day with a value, so a station whose latest value
    # is from earlier in the window is compared with NRCS's median for that day.
    csv = _processed(tmp_path, [("680:CO:SNTL", "Park Cone", "2020-01-31", 6.7),
                                ("1252:CO:SNTL", "Elkhead Divide", "2020-02-04", 13.9)])
    stn, target, basis = audit.station_percent_normal(csv=csv, sites_csv=_sites(tmp_path),
                                                      medians_frame=median_frame)
    assert target == pd.Timestamp("2020-02-04") and basis == "nrcs_median"
    park = stn.set_index("site_id").loc["680:CO:SNTL"]
    assert park["current_date"] == "2020-01-31"
    assert park["normal_swe_in"] == 6.0 and park["pct_of_normal"] == 112


def test_fetch_is_one_cached_request_with_manifest_and_provenance(tmp_path, monkeypatch,
                                                                  fixtures_dir):
    monkeypatch.setattr(config, "ORIGINAL", tmp_path / "original")
    monkeypatch.setattr(config, "MANIFEST", tmp_path / "original" / "manifest.json")
    monkeypatch.setattr(config, "PROVENANCE_CSV", tmp_path / "provenance.csv")
    monkeypatch.setattr(medians._fetch.time, "sleep", lambda s: None)
    pd.DataFrame([{"source": "nrcs_snotel", "vintage": "current", "source_url": "u",
                   "sha256": "x"}]).to_csv(config.PROVENANCE_CSV, index=False)
    body = (fixtures_dir / "nrcs_median_sample.json").read_bytes()

    class Resp:
        status_code, content, from_cache = 200, body, False

        def raise_for_status(self):
            pass

    calls = []

    class Sess:
        def get(self, url, timeout=None):
            calls.append(url)
            return Resp()

    trip = ["680:CO:SNTL", "827:CO:SNTL", "1252:CO:SNTL"]
    path = medians.fetch("2020-02-04", trip, sess=Sess())
    assert len(calls) == 1 and "centralTendencyType=MEDIAN" in calls[0]
    assert path == medians.raw_path("2020-02-04") and path.read_bytes() == body
    manifest = json.loads(config.MANIFEST.read_text())
    assert "nrcs_median/current/WTEQ_median_2020-02-04.json" in manifest
    prov = pd.read_csv(config.PROVENANCE_CSV).set_index("source")
    assert set(prov.index) == {"nrcs_snotel", "nrcs_median"}    # existing rows kept
    row = prov.loc["nrcs_median"]
    assert row["source_url"] == calls[0]
    assert row["sha256"] == manifest["nrcs_median/current/WTEQ_median_2020-02-04.json"]
    assert "3 stations requested, 1 with a median" in row["extraction_notes"]

    medians.fetch("2020-02-04", trip, sess=Sess())               # already saved: no request
    assert len(calls) == 1
    assert len(pd.read_csv(config.PROVENANCE_CSV)) == 2          # row replaced, not added


def test_no_snapshot_without_nrcs_medians(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ORIGINAL", tmp_path / "original")
    csv = _processed(tmp_path, [("680:CO:SNTL", "Park Cone", "2020-02-04", 6.9)])
    out = tmp_path / "snapshots"
    with pytest.raises(medians.MediansUnavailable):
        snapshots.write_snapshot(run_id="r1", snapshot_date="2020-02-05", csv=csv,
                                 sites_csv=_sites(tmp_path), out_dir=out)
    assert not out.exists() or not list(out.iterdir())


def test_demo_mode_runs_offline_with_fixture_medians(tmp_path, monkeypatch):
    data = tmp_path / "data"
    for name, path in {"ORIGINAL": data / "original", "PROCESSED": data / "processed",
                       "AUDIT": data / "audit", "SNAPSHOTS": data / "processed" / "snapshots",
                       "CANONICAL_CSV": data / "processed" / "snowpack.csv",
                       "PROVENANCE_CSV": data / "processed" / "provenance.csv",
                       "MANIFEST": data / "original" / "manifest.json"}.items():
        monkeypatch.setattr(config, name, path)
    monkeypatch.setattr(pipeline.audit, "variables_report", lambda: None)  # writes docs/
    logs = []
    assert pipeline.run(mode="demo", take_snapshot=True, run_id="demo", log=logs.append) == 0
    basins = snapshots.read_snapshot(snapshots.list_snapshots()[0]).set_index("basin")
    assert basins.loc["Gunnison", "pct_of_normal"] == 113        # Park Cone 6.9 / NRCS 6.1
    assert (basins["normal_basis"] == "nrcs_median").all()
    assert any("statewide SWE: 113% of NRCS median" in line for line in logs)
