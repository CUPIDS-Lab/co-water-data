"""End-to-end offline: demo seed → clean → audit, in a temp data tree."""
import pandas as pd

from water_rights import config, pipeline, schema


def test_demo_run_writes_three_valid_tables(tmp_data):
    assert pipeline.run(mode="demo", log=lambda *_: None) == pipeline.EX_OK
    net = pd.read_csv(config.NET_AMOUNTS_CSV, dtype={"wdid": str})
    tx = pd.read_csv(config.TRANSACTIONS_CSV, dtype={"wdid": str})
    st = pd.read_csv(config.STRUCTURES_CSV, dtype={"wdid": str})
    assert list(net.columns) == schema.NET_AMOUNT_COLUMNS and len(net) == 7
    assert list(tx.columns) == schema.TRANSACTION_COLUMNS and len(tx) == 5
    assert list(st.columns) == schema.STRUCTURE_COLUMNS and st["wdid"].is_unique
    assert set(net["wdid"]) | set(tx["wdid"]) <= set(st["wdid"])
    # transactions join net amounts on the priority key
    key = ["wdid", "admin_number", "order_number"]
    assert len(tx.merge(net[key].drop_duplicates(), on=key)) == len(tx)
    prov = pd.read_csv(config.PROVENANCE_CSV)
    assert set(prov["source"]) == {"dwr_netamount", "dwr_transaction"}
    assert prov["sha256"].str.len().eq(64).all()
    assert (config.AUDIT / "summary-latest.md").exists()


def test_structures_reject_a_leaked_well_name():
    import pytest
    bad = pd.DataFrame([{c: None for c in schema.STRUCTURE_COLUMNS}])
    bad.loc[0, ["wdid", "structure_name", "privacy_redacted"]] = ["0603342", "A NAME", True]
    with pytest.raises(ValueError, match="redacted"):
        schema.validate_structures(bad)
