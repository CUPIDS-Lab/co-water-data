"""End to end, offline: fixtures -> 20 validated tables -> audit -> exit 0."""
import pandas as pd

from dwr_reference import config, pipeline, schema


def test_demo_run(sandbox):
    rc = pipeline.run(mode="demo", fresh=True, log=lambda *_: None)
    assert rc == pipeline.EX_OK
    for t in schema.ALL_TABLES:
        assert (config.PROCESSED / f"{t}.csv").exists(), t
    manifest = pd.read_csv(config.PROCESSED / "manifest.csv")
    assert set(manifest["table"]) == set(schema.ALL_TABLES)
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert (prov["extraction_quality"] == "clean").all() and len(prov) == 20
    assert (config.AUDIT / "summary-latest.md").read_text().startswith("# dwr-reference audit")


def test_update_lookups_refuses_demo_fixtures(sandbox):
    assert pipeline.run(mode="demo", update_lookups=True, log=lambda *_: None) == pipeline.EX_EMPTY
