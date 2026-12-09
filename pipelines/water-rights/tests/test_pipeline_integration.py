"""End-to-end offline: demo seed → clean → audit, in a temp data tree."""
import pandas as pd
from co_pipeline_core import reference

from water_rights import clean, config, pipeline, schema, sources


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


def test_structures_carry_reference_names(tmp_data):
    """#122: division / district names come from co_pipeline_core.reference."""
    assert pipeline.run(mode="demo", log=lambda *_: None) == pipeline.EX_OK
    st = pd.read_csv(config.STRUCTURES_CSV, dtype={"wdid": str})
    div = reference.load("waterdivision").set_index("division")["divisionName"]
    wd = reference.load("waterdistrict").set_index("waterDistrict")["waterDistrictName"]
    coded = st[st["water_district"].notna()]
    assert len(coded) and coded["water_district_name"].notna().all()
    assert (coded["division_name"] == coded["division"].map(div)).all()
    assert (coded["water_district_name"] == coded["water_district"].map(wd)).all()
    # the WDID's first two digits are its district
    assert (coded["wdid"].map(reference.water_district_of_wdid) == coded["water_district"]).all()


def test_division_list_comes_from_the_reference_not_a_local_copy():
    assert "divisions" not in config.load_sources_config()["common"]
    assert [v for _, v in sources.partitions()] == list(reference.load("waterdivision")["division"])
    out = clean.with_reference_names(
        pd.DataFrame({"division": [6, 0, None], "water_district": [43, 0, None]}))
    assert out["division_name"].tolist()[0] == "Yampa/White"
    assert out[["division_name", "water_district_name"]].iloc[1:].isna().all().all()
