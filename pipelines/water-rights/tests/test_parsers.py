"""Parsers against trimmed real responses (retrieved 2026-12-09)."""
import pandas as pd

from water_rights import schema
from water_rights.parsers import dwr_netamount, dwr_transaction

V = "2026-12-09"


def test_netamount_parses_to_contract(fixtures_dir):
    net, _st = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage=V)
    assert list(net.columns) == schema.NET_AMOUNT_COLUMNS
    assert len(net) == 7 and net["right_id"].is_unique
    schema.validate_net_amounts(net)
    assert set(net["unit"]) == {"cfs", "af"}               # C → cfs, A → af
    assert (net["vintage"] == V).all() and (net["source"] == "dwr_netamount").all()


def test_netamount_dates_and_sentinels(fixtures_dir):
    net, _ = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage=V)
    first = net.set_index("right_id").loc[1865365]
    assert first["appropriation_date"] == "1860-10-01"
    assert first["adjudication_date"] == "1882-06-02"
    assert pd.isna(first["prior_adjudication_date"])       # 0001-01-01 sentinel
    assert first["net_absolute"] == 16.3522 and first["unit"] == "cfs"
    assert not first["seasonal_limitation"]


def test_rate_and_volume_rows_share_a_priority(fixtures_dir):
    net, _ = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage=V)
    well = net[net["wdid"] == "0603342"]
    assert sorted(well["unit"]) == ["af", "cfs"]
    assert not net.duplicated(["wdid", "admin_number", "order_number", "unit"]).any()


def test_well_permit_number_is_published_with_the_name_dropped(fixtures_dir):
    # GOVERNANCE.md "Authoritative ID numbers are published" (#103): the well's
    # permit number is kept on its rights; its name is still dropped.
    net, st = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage=V)
    tx, _ = dwr_transaction.parse([fixtures_dir / "transaction_sample.json"], vintage=V)
    for df in (net, tx):
        assert set(df.loc[df["wdid"] == "0603342", "permit"]) == {"37316-F"}
        assert df.loc[df["wdid"] == "0600501", "permit"].isna().all()   # a ditch has none
    assert st.loc[st["wdid"] == "0603342", "structure_name"].isna().all()


def test_transaction_parses_to_contract(fixtures_dir):
    tx, st = dwr_transaction.parse([fixtures_dir / "transaction_sample.json"], vintage=V)
    assert list(tx.columns) == schema.TRANSACTION_COLUMNS
    schema.validate_transactions(tx)
    well = tx[tx["wdid"] == "0603342"].iloc[0]
    assert well["rate_cfs"] == 0.0499 and well["volume_af"] == 5.3
    assert well["adjudication_type"] == "S,C" and well["case_number"] == "90CW0190"
    assert well["adjudication_type_decoded"] == "supplemental; conditional"   # #143
    assert well["plan_type"] == "A" and well["plan_wdid"] == "0602642"
    assert well["plan_type_decoded"] == "augmenting"   # HydroBase aug_role legend, #143
    assert st.loc[st["wdid"] == "0603342", "structure_name"].isna().all()


def test_decode_uses():
    assert schema.decode_uses("01A") == "storage; irrigation; augmentation"
    assert schema.decode_uses(None) is None
