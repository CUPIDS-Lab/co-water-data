"""The daily archive is append-only: one file per day, never edited."""
import datetime as dt
import hashlib
from pathlib import Path

import pandas as pd
import pytest

from admin_calls import archive, audit, schema

UTC = dt.UTC
ROOT = Path(__file__).resolve().parents[1]


def test_snapshot_rows_carry_date_run_and_response_hash(fixtures_dir, active_payload):
    raw = (fixtures_dir / "dwr_calls_active_sample.json").read_bytes()
    df = archive.build_snapshot(active_payload, raw=raw, date="2026-12-08", run="r1",
                                retrieved_at="ignored")
    assert list(df.columns) == schema.ARCHIVE_COLUMNS
    assert len(df) == 6 and df["is_active"].all()
    assert set(df["response_sha256"]) == {hashlib.sha256(raw).hexdigest()}
    assert set(df["retrieved_at"]) == {active_payload["ResultDateTime"]}   # DWR's own clock


def test_snapshot_date_is_the_mountain_time_day():
    late_evening_mt = dt.datetime(2026, 12, 9, 6, 20, tzinfo=UTC)   # 23:20 MST on the 8th
    assert archive.snapshot_date(late_evening_mt) == "2026-12-08"
    summer_noon = dt.datetime(2027, 7, 15, 18, 37, tzinfo=UTC)
    assert archive.snapshot_date(summer_noon) == "2027-07-15"


def test_an_archived_day_is_never_overwritten(tmp_path, active_payload):
    path = archive.snapshot_path("2026-12-08", tmp_path)
    df = archive.build_snapshot(active_payload, raw=b"x", date="2026-12-08", run="r1",
                                retrieved_at="t")
    archive.write_snapshot(df, path)
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        archive.write_snapshot(df.head(1), path)
    assert path.read_bytes() == before


def test_archive_active_adds_one_file_per_day(tmp_path, fixtures_dir, fake_session, fake_response):
    raw = (fixtures_dir / "dwr_calls_active_sample.json").read_bytes()
    day1 = dt.datetime(2026, 12, 9, 18, 37, tzinfo=UTC)
    day2 = day1 + dt.timedelta(days=1)
    first = archive.archive_active(snapshot_dir=tmp_path, now=day1, log=lambda m: None,
                                   sess=fake_session([fake_response(200, raw)]))
    before = first.read_bytes()
    # Same day again: nothing fetched, nothing written, the file is unchanged.
    again = fake_session([])
    assert archive.archive_active(snapshot_dir=tmp_path, now=day1, sess=again,
                                  log=lambda m: None) is None
    assert again.urls == [] and first.read_bytes() == before
    second = archive.archive_active(snapshot_dir=tmp_path, now=day2, log=lambda m: None,
                                    sess=fake_session([fake_response(200, raw)]))
    assert first != second and first.read_bytes() == before
    assert archive.archive_index(tmp_path)["snapshot_date"].tolist() == ["2026-12-09", "2026-12-10"]


def test_staged_write_checks_the_committed_archive(tmp_path, fixtures_dir, fake_session,
                                                   fake_response):
    """The daily job stages the file elsewhere; a day already committed is skipped."""
    raw = (fixtures_dir / "dwr_calls_active_sample.json").read_bytes()
    committed, staging = tmp_path / "snapshots", tmp_path / "staging"
    now = dt.datetime(2026, 12, 9, 18, 37, tzinfo=UTC)
    out = archive.archive_active(snapshot_dir=committed, out_dir=staging, now=now,
                                 log=lambda m: None, sess=fake_session([fake_response(200, raw)]))
    assert out.parent == staging and not committed.exists()
    committed.mkdir()
    out.rename(committed / out.name)
    assert archive.archive_active(snapshot_dir=committed, out_dir=staging, now=now,
                                  log=lambda m: None, sess=fake_session([])) is None
    assert not list(staging.glob("*.csv"))


def test_a_spent_key_limit_falls_back_to_an_anonymous_request(
        tmp_path, fixtures_dir, fake_session, fake_response, monkeypatch):
    """The shared key's daily limit must not lose a day that can't be fetched later."""
    monkeypatch.setattr(archive.config, "CDSS_API_KEY", "k")
    raw = (fixtures_dir / "dwr_calls_active_sample.json").read_bytes()
    now = dt.datetime(2026, 12, 21, 20, 0, tzinfo=UTC)
    keyed, anon = fake_session([fake_response(403)]), fake_session([fake_response(200, raw)])
    out = archive.archive_active(snapshot_dir=tmp_path, now=now, sess=keyed, anon_sess=anon,
                                 log=lambda m: None)
    assert out.exists() and len(keyed.urls) == len(anon.urls) == 1
    # Refused both ways: the job still fails loudly and writes nothing.
    later = now + dt.timedelta(days=1)
    with pytest.raises(Exception, match="403"):
        archive.archive_active(snapshot_dir=tmp_path, now=later, log=lambda m: None,
                               sess=fake_session([fake_response(403)]),
                               anon_sess=fake_session([fake_response(403)]))
    assert not archive.snapshot_path("2026-12-22", tmp_path).exists()


def test_no_active_calls_is_recorded_as_an_empty_snapshot(tmp_path, fake_session, fake_response):
    now = dt.datetime(2027, 1, 2, 18, 37, tzinfo=UTC)
    out = archive.archive_active(snapshot_dir=tmp_path, now=now, log=lambda m: None,
                                 sess=fake_session([fake_response(404)]))
    df = pd.read_csv(out)
    assert list(df.columns) == schema.ARCHIVE_COLUMNS and df.empty


def test_a_failed_request_writes_nothing(tmp_path, fake_session, fake_response):
    now = dt.datetime(2027, 1, 3, 18, 37, tzinfo=UTC)
    with pytest.raises(RuntimeError):
        archive.archive_active(snapshot_dir=tmp_path, now=now, log=lambda m: None,
                               sess=fake_session([fake_response(400)]))
    assert not list(tmp_path.rglob("*.csv"))


def test_archive_report_lists_missing_days(tmp_path, active_payload):
    for d in ("2026-12-08", "2026-12-09", "2026-12-12"):
        df = archive.build_snapshot(active_payload, raw=b"x", date=d, run="r", retrieved_at="t")
        archive.write_snapshot(df, archive.snapshot_path(d, tmp_path))
    rep = audit.archive_report(tmp_path)
    assert rep["snapshots"] == 3 and rep["missing_days"] == ["2026-12-10", "2026-12-11"]


def test_load_archive_leaves_out_pre_142_comment_columns(active_payload, tmp_path):
    new = archive.build_snapshot(active_payload, raw=b"x", date="2026-12-10", run="r",
                                 retrieved_at="t")
    archive.write_snapshot(new, archive.snapshot_path("2026-12-10", tmp_path))
    old = new.assign(snapshot_date="2026-12-08", set_comments="AFFECTS DISTRICT 7",
                     release_comment=None)[schema.ARCHIVE_COLUMNS_BEFORE_142]
    old.to_csv(archive.snapshot_path("2026-12-08", tmp_path), index=False)
    df = archive.load_archive(tmp_path)
    assert list(df.columns) == schema.ARCHIVE_COLUMNS and len(df) == 2 * len(new)


def test_committed_snapshots_follow_the_contract():
    """Every snapshot in the repository is named for its own date and has the columns
    (the current contract, or the one before the free-text comments were dropped, #142:
    committed snapshots are never rewritten)."""
    for p in sorted((ROOT / "data" / "processed" / "snapshots").glob("active_calls_*.csv")):
        df = pd.read_csv(p, dtype=str)
        date = p.stem.rsplit("_", 1)[1]
        assert list(df.columns) in (schema.ARCHIVE_COLUMNS, schema.ARCHIVE_COLUMNS_BEFORE_142), p
        assert df.empty or set(df["snapshot_date"]) == {date}, p
