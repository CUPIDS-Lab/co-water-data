"""DWR's adjudication-type legend and the undecoded plan types (#143)."""
import pandas as pd
import pytest

from water_rights import codes


@pytest.fixture
def dictionary_page(fixtures_dir) -> str:
    return (fixtures_dir / "transactions_data_dictionary_trimmed.html").read_text(encoding="utf-8")


def test_legend_parses_from_the_real_page(dictionary_page):
    adj, plan = codes.build_lookups(dictionary_page, "2026-12-09")
    assert list(adj["code"]) == ["A", "AB", "AP", "C", "CA", "EX", "O", "S", "TF", "TT"]
    assert dict(zip(adj.code, adj.meaning))["CA"] == "Conditional Made Absolute"
    assert not adj["meaning"].str.contains("\u200b").any()   # zero-width spaces stripped
    assert set(plan["status"]) == {"undecoded"} and (plan["meaning"] == "").all()
    assert (adj["source_url"] == codes.DICTIONARY_URL).all()


def test_committed_seeds_match_the_parsed_page(dictionary_page):
    adj, plan = codes.build_lookups(dictionary_page, "2026-12-09")
    seed = codes.load()
    assert list(seed.columns) == codes.LOOKUP_COLUMNS
    pd.testing.assert_frame_equal(seed[["code", "meaning", "status"]],
                                  adj[["code", "meaning", "status"]])
    plans = codes.load(codes.PLAN_TYPES_CSV)
    assert list(plans["code"]) == list(plan["code"]) and set(plans["status"]) == {"undecoded"}


def test_a_published_plan_legend_or_a_reworded_legend_fails_loudly(dictionary_page):
    with pytest.raises(ValueError, match="decode it"):
        codes.build_lookups(dictionary_page.replace("Type of association plan",
                                                    "A - Augmentation, R - Replacement"),
                            "2026-12-09")
    with pytest.raises(ValueError, match="CODE - meaning"):
        codes.parse_legend("A - Absolute, see the help page")


def test_decode_adjudication_type():
    assert codes.decode_adjudication_type("S,C,AB") == "supplemental; conditional; abandoned"
    assert codes.decode_adjudication_type("O,TF") == "original; transfer from"
    assert codes.decode_adjudication_type("O,ZZ") == "original; ZZ"   # unknown kept, not hidden
    assert codes.decode_adjudication_type(None) is None
    assert codes.decode_adjudication_type("") is None


def test_every_fixture_code_decodes(tx_payload):
    values = pd.Series([r["adjudicationType"] for r in tx_payload["ResultList"]])
    assert codes.unknown_codes(values) == {}
    assert codes.unknown_codes(pd.Series(["O,ZZ", "ZZ", None])) == {"ZZ": 2}
