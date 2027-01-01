"""A live run that still misses stations after retries exits 4 and says which (#232)."""
import json

import requests

from snowpack import config, fetch, pipeline


def test_awdb_500_is_retried():
    assert 500 in fetch.RETRY_CODES


def test_fetch_all_records_the_station_of_a_failed_fetch(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ORIGINAL", tmp_path / "original")
    monkeypatch.setattr(config, "MANIFEST", tmp_path / "original" / "manifest.json")
    monkeypatch.setattr(config, "AUDIT", tmp_path / "audit")

    def boom(sess, art, *, force=False):
        raise requests.HTTPError("500 Server Error")

    monkeypatch.setattr(fetch, "fetch_artifact", boom)
    fetch.fetch_all(sources=["nrcs_snotel"], sites={"680:CO:SNTL"}, progress=False,
                    retry_pauses=())
    errors = json.loads((tmp_path / "audit" / "fetch_errors.json").read_text())
    assert len(errors) == 1
    assert errors[0]["site_id"] == "680:CO:SNTL"
    assert errors[0]["site_name"]


def test_station_fetch_errors_ignore_the_median_request(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "AUDIT", tmp_path)
    (tmp_path / "fetch_errors.json").write_text(json.dumps([
        {"source": "nrcs_snotel", "site_id": "387:CO:SNTL", "url": "u1", "error": "HTTPError: 500"},
        {"source": "nrcs_median", "url": "u2", "error": "HTTPError: 500"},
    ]))
    errors = pipeline.station_fetch_errors()
    assert [e["site_id"] for e in errors] == ["387:CO:SNTL"]
    md = pipeline.missing_stations_markdown(errors)
    assert "387:CO:SNTL" in md and "exit 4" in md


def test_live_run_missing_a_station_exits_partial(monkeypatch):
    """Run the real pipeline on the offline demo seed, but as if live retrieval had
    left one station unfetched: outputs are written, no snapshot, exit 4."""
    real_retrieve = pipeline.retrieve

    def fake_retrieve(*, mode, fresh, sources, sites):
        n = real_retrieve(mode="demo", fresh=fresh, sources=sources, sites=sites)
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "fetch_errors.json").write_text(json.dumps([
            {"source": "nrcs_snotel", "site_id": "387:CO:SNTL", "site_name": "Test",
             "url": "u", "error": "HTTPError: 500"}]))
        return n

    monkeypatch.setattr(pipeline, "retrieve", fake_retrieve)
    monkeypatch.setattr(pipeline, "fetch_medians", lambda data, log=print: None)
    snaps = []
    monkeypatch.setattr(pipeline, "snapshot", lambda **kw: snaps.append(kw))
    lines = []
    rc = pipeline.run(mode="live", fresh=True, take_snapshot=True, log=lines.append)
    assert rc == pipeline.EX_PARTIAL == 4
    assert not snaps
    assert any("387:CO:SNTL" in str(line) for line in lines)
    summary = (config.AUDIT / "summary-latest.md").read_text()
    assert "Stations not fetched" in summary


def test_fetch_all_stops_asking_nrcs_when_refused_then_tries_again(monkeypatch, tmp_path):
    """NRCS answered 403 partway through the 2027-01-01 monthly run."""
    monkeypatch.setattr(config, "ORIGINAL", tmp_path / "original")
    monkeypatch.setattr(config, "MANIFEST", tmp_path / "original" / "manifest.json")
    monkeypatch.setattr(config, "AUDIT", tmp_path / "audit")
    refusing, asked, slept = [True], [], []

    def flaky(sess, art, *, force=False):
        asked.append(art.metadata["site_id"])
        if refusing[0]:
            resp = requests.Response()
            resp.status_code = 403
            raise requests.HTTPError("403 Client Error", response=resp)
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        art.local_path.write_text("[]")
        return art.local_path

    def pause(seconds):
        slept.append(seconds)
        refusing[0] = False

    monkeypatch.setattr(fetch, "fetch_artifact", flaky)
    monkeypatch.setattr(fetch._corefetch.time, "sleep", pause)
    sites = {"680:CO:SNTL", "827:CO:SNTL", "1252:CO:SNTL", "1161:CO:SNTL", "938:CO:SNTL"}
    got = fetch.fetch_all(sources=["nrcs_snotel"], sites=sites, progress=False,
                          retry_pauses=(30,))
    assert len(got) == 5 and slept == [30]
    assert len(asked) == 3 + 5                     # two stations were not asked while refused
    assert json.loads((tmp_path / "audit" / "fetch_errors.json").read_text()) == []
