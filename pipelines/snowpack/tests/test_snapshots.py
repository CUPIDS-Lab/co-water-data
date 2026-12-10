"""Dated, append-only basin %-of-normal snapshots (issue #78).

A later refresh must add a new snapshot without touching earlier ones, even when
NRCS has revised the underlying values in between — that is the whole point: the
figure a story quoted on its publication date stays retrievable unchanged.
"""
import pandas as pd
import pytest

from snowpack import pipeline, snapshots


def _sites(tmp_path):
    p = tmp_path / "sites.csv"
    pd.DataFrame([
        {"source": "nrcs_snotel", "site_id": "680:CO:SNTL", "station_id": "680",
         "site_name": "Park Cone", "basin": "Gunnison", "network": "SNTL"},
        {"source": "nrcs_snotel", "site_id": "1100:CO:SNTL", "station_id": "1100",
         "site_name": "Example Ridge", "basin": "Arkansas", "network": "SNTL"},
    ]).to_csv(p, index=False)
    return p


def _medians(park_cone=11.0, example_ridge=20.0):
    """NRCS's medians for 2020-03-01, as ``medians.parse`` returns them."""
    return pd.DataFrame({"site_id": ["680:CO:SNTL", "1100:CO:SNTL"],
                         "date": pd.to_datetime(["2020-03-01", "2020-03-01"]),
                         "median_swe_in": [park_cone, example_ridge]})


def _processed(tmp_path, current_park_cone=16.5, name="snowpack.csv"):
    """Five earlier years + a current value for two stations, on 03-01."""
    rows = []

    def add(site, name_, date, v):
        rows.append({"source": "nrcs_snotel", "vintage": "current", "site_id": site,
                     "site_name": name_, "datetime": date, "variable": "swe_in", "value": v,
                     "unit": "in", "qa_flag": "V", "concept": "snowpack.swe_in"})
    for yr, a, b in [(2015, 10, 20), (2016, 12, 22), (2017, 8, 18), (2018, 14, 24),
                     (2019, 11, 20)]:
        add("680:CO:SNTL", "Park Cone", f"{yr}-03-01", a)
        add("1100:CO:SNTL", "Example Ridge", f"{yr}-03-01", b)
    add("680:CO:SNTL", "Park Cone", "2020-03-01", current_park_cone)
    add("1100:CO:SNTL", "Example Ridge", "2020-03-01", 10.0)
    csv = tmp_path / name
    pd.DataFrame(rows).to_csv(csv, index=False)
    return csv


def test_snapshot_rows_are_stamped(tmp_path):
    out = tmp_path / "snapshots"
    paths = snapshots.write_snapshot(run_id="r1", snapshot_date="2020-03-02",
                                     csv=_processed(tmp_path), sites_csv=_sites(tmp_path),
                                     out_dir=out, medians_frame=_medians())
    assert [p.name for p in paths] == ["basin_pct_normal_2020-03-02.csv",
                                       "station_swe_2020-03-02.csv"]
    basins = snapshots.read_snapshot("2020-03-02", out)
    assert list(basins.columns) == snapshots.BASIN_COLUMNS
    assert (basins["run_id"] == "r1").all()
    assert (basins["as_of_date"] == "2020-03-01").all()
    assert (basins["normals_period"] == "1991-2020").all()
    assert (basins["normal_basis"] == "nrcs_median").all()
    gunnison = basins.set_index("basin").loc["Gunnison"]
    assert gunnison["pct_of_normal"] == 150          # 16.5 / NRCS median 11
    stations = snapshots.read_snapshot("2020-03-02", out, level="station")
    assert list(stations.columns) == snapshots.STATION_COLUMNS
    park = stations.set_index("site_id").loc["680:CO:SNTL"]
    assert park["normal_swe_in"] == 11 and park["current_date"] == "2020-03-01"


def test_refresh_adds_snapshot_without_changing_earlier(tmp_path):
    out, sites = tmp_path / "snapshots", _sites(tmp_path)
    snapshots.write_snapshot(run_id="r1", snapshot_date="2020-03-02",
                             csv=_processed(tmp_path), sites_csv=sites, out_dir=out,
                             medians_frame=_medians())
    before = snapshots.checksums(out)

    # NRCS revises the provisional current value; the next refresh rebuilds processed.
    revised = _processed(tmp_path, current_park_cone=13.2, name="revised.csv")
    snapshots.write_snapshot(run_id="r2", snapshot_date="2020-03-09", csv=revised,
                             sites_csv=sites, out_dir=out, medians_frame=_medians())
    after = snapshots.checksums(out)

    assert set(after) - set(before) == {"basin_pct_normal_2020-03-09.csv",
                                        "station_swe_2020-03-09.csv"}
    assert {k: after[k] for k in before} == before     # earlier files byte-identical
    assert snapshots.list_snapshots(out) == ["2020-03-02", "2020-03-09"]
    old = snapshots.read_snapshot("2020-03-02", out).set_index("basin")
    new = snapshots.read_snapshot("2020-03-09", out).set_index("basin")
    assert old.loc["Gunnison", "pct_of_normal"] == 150   # as published
    assert new.loc["Gunnison", "pct_of_normal"] == 120   # as revised


def test_snapshot_never_overwrites(tmp_path):
    out, sites, csv = tmp_path / "snapshots", _sites(tmp_path), _processed(tmp_path)
    snapshots.write_snapshot(run_id="r1", snapshot_date="2020-03-02", csv=csv,
                             sites_csv=sites, out_dir=out, medians_frame=_medians())
    before = snapshots.checksums(out)
    with pytest.raises(snapshots.SnapshotExistsError):
        snapshots.write_snapshot(run_id="r2", snapshot_date="2020-03-02", csv=csv,
                                 sites_csv=sites, out_dir=out, medians_frame=_medians())
    assert snapshots.checksums(out) == before


def test_pipeline_snapshot_skips_existing_date(tmp_path, monkeypatch):
    out = tmp_path / "snapshots"
    out.mkdir()
    (out / "basin_pct_normal_2020-03-02.csv").write_text("kept\n")
    monkeypatch.setattr(snapshots.config, "SNAPSHOTS", out)
    monkeypatch.setattr(snapshots._dt, "datetime", _FixedDatetime)
    logs = []
    assert pipeline.snapshot(run_id="r9", log=logs.append) == []
    assert (out / "basin_pct_normal_2020-03-02.csv").read_text() == "kept\n"
    assert "append-only" in logs[-1]


def test_new_run_id_includes_github_run(monkeypatch):
    import datetime as dt
    t = dt.datetime(2026, 12, 1, 9, 0, 12, tzinfo=dt.UTC)
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    assert snapshots.new_run_id(t) == "20261201T090012Z"
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    assert snapshots.new_run_id(t) == "20261201T090012Z-gh123-2"


class _FixedDatetime(snapshots._dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2020, 3, 2, 9, 0, tzinfo=tz)
