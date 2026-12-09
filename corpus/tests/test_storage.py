import pytest

from cejcorpus import config, storage


def test_upsert_inserts_then_updates_and_stamps_run_id(db):
    assert storage.upsert(db, "outlets", [{"outlet_id": "o1", "name": "Example One"}], "run-1") == 1
    storage.upsert(db, "outlets", [{"outlet_id": "o1", "name": "Example One (renamed)"}], "run-2")
    rows = db.execute("SELECT outlet_id, name, run_id FROM outlets").fetchall()
    assert [tuple(r) for r in rows] == [("o1", "Example One (renamed)", "run-2")]


def test_upsert_composite_key(db):
    storage.upsert(db, "outlets", [{"outlet_id": "o1", "name": "O"}], "r")
    storage.upsert(db, "articles", [{"article_id": "a1", "outlet_id": "o1"}], "r")
    rec = {"article_id": "a1", "retrieval_run": "r1", "tool": "t", "tool_version": "1"}
    storage.upsert(db, "provenance", [rec], "r")
    storage.upsert(db, "provenance", [{**rec, "tool_version": "2"}], "r")
    assert db.execute("SELECT tool_version FROM provenance").fetchall()[0][0] == "2"


def test_upsert_rejects_unknown_columns(db):
    with pytest.raises(KeyError, match="full_text"):
        storage.upsert(db, "articles", [{"article_id": "a1", "full_text": "x"}], "r")


def test_connect_sqlite_uses_configured_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)
    cfg = config.Config(settings={"paths": {"sqlite": "out/corpus.db"}})
    conn = storage.connect_sqlite(cfg)
    storage.ensure_schema(conn)
    conn.close()
    assert (tmp_path / "out" / "corpus.db").exists()
