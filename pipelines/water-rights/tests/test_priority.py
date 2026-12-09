"""Admin-number arithmetic against worked examples and the fixture."""
import pytest

from water_rights import priority
from water_rights.parsers import dwr_netamount, dwr_transaction


@pytest.mark.parametrize("appropriation, prior, expected", [
    ("1861-11-10", None, 4332.0),                 # Home Supply Ditch (dossier 01 §8)
    ("1969-06-02", "1986-12-31", 50038.43617),    # Barnes Ditch, postponed
    ("2002-12-30", "2001-12-31", 55881.0),        # appropriation after prior adjudication
    ("1860-10-01", None, 3927.0),                 # Anderson Ditch (fixture)
    ("1904-11-04", "1907-03-13", 20890.20031),    # Anderson Ditch, postponed (fixture)
])
def test_admin_number_worked_examples(appropriation, prior, expected):
    assert priority.admin_number(appropriation, prior) == pytest.approx(expected, abs=1e-6)


def test_days_counts_from_1849_12_31():
    assert priority.days("1850-01-01") == 1


def test_fixture_admin_numbers_match_dwr(fixtures_dir):
    net, _ = dwr_netamount.parse([fixtures_dir / "netamount_sample.json"], vintage="2026-12-09")
    tx, _ = dwr_transaction.parse([fixtures_dir / "transaction_sample.json"], vintage="2026-12-09")
    for df in (net, tx):
        assert priority.check(df)["admin_number_matches"].all()
