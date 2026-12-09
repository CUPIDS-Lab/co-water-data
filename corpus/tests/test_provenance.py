import json

from co_pipeline_core.provenance import sha256_file as core_sha256_file

from cejcorpus import provenance


def test_hashing_reuses_the_shared_core(tmp_path):
    assert provenance.sha256_file is core_sha256_file
    p = tmp_path / "x.bin"
    p.write_bytes(b"synthetic bytes")
    assert provenance.sha256_file(p) == provenance.sha256_bytes(b"synthetic bytes")
    assert provenance.hash_originals([p], tmp_path) == {"x.bin": provenance.sha256_bytes(
        b"synthetic bytes")}


def test_record_writes_the_sidecar(db):
    db.execute("INSERT INTO articles (article_id, run_id) VALUES ('a1', 'r')")
    rec = provenance.ProvenanceRecord("a1", "run-a", "sitemap", "trafilatura", "0.0",
                                      "2026-01-01T00:00:00+00:00", "0" * 64)
    assert provenance.record(db, [rec], "run-a") == 1
    row = db.execute("SELECT * FROM provenance").fetchone()
    assert row["content_sha256"] == "0" * 64 and row["run_id"] == "run-a"


def test_manifest_records_versions(tmp_path):
    doc = provenance.manifest("run-x", ["nb-00"], tmp_path / "m.json")
    assert json.loads((tmp_path / "m.json").read_text()) == doc
    assert doc["run_id"] == "run-x" and doc["packages"]["co-pipeline-core"]
