"""DWR's adjudication-type legend and the plan-type legend (#143)."""
import pandas as pd
import pytest

from water_rights import codes


@pytest.fixture
def dictionary_page(fixtures_dir) -> str:
    return (fixtures_dir / "transactions_data_dictionary_trimmed.html").read_text(encoding="utf-8")


@pytest.fixture
def hydrobase_source(fixtures_dir) -> str:
    return (fixtures_dir / "hydrobase_transact_tooltips_trimmed.java").read_text(encoding="utf-8")


def test_legend_parses_from_the_real_page(dictionary_page, hydrobase_source):
    adj, plan = codes.build_lookups(dictionary_page, "2026-12-09", hydrobase_source)
    assert list(adj["code"]) == ["A", "AB", "AP", "C", "CA", "EX", "O", "S", "TF", "TT"]
    assert dict(zip(adj.code, adj.meaning))["CA"] == "Conditional Made Absolute"
    assert not adj["meaning"].str.contains("\u200b").any()   # zero-width spaces stripped
    assert (adj["source_url"] == codes.DICTIONARY_URL).all()
    # Plan types: A and R from HydroBase's aug_role legend; E, P, 0 have no published meaning.
    by_code = plan.set_index("code")
    assert by_code.loc[["A", "R"], "meaning"].tolist() == ["Augmenting", "Replacing"]
    assert (by_code.loc[["A", "R"], "source_url"] == codes.HYDROBASE_URL).all()
    assert (by_code.loc[["E", "P", "0"], "status"] == "undecoded").all()
    assert (by_code.loc[["E", "P", "0"], "meaning"] == "").all()


def test_hydrobase_aug_role_legend(hydrobase_source):
    text, pairs = codes.hydrobase_aug_role_legend(hydrobase_source)
    assert pairs == [("A", "Augmenting"), ("R", "Replacing")]
    assert text.startswith("Describes the amount as related to an augmentation plan")
    # The status tooltip, "Absolute (A) ...", is not mistaken for the plan legend.
    assert "Absolute" not in text
    with pytest.raises(ValueError, match="expected one"):
        codes.hydrobase_aug_role_legend(hydrobase_source.replace("augmentation plan", "plan"))


def test_committed_seeds_match_the_parsed_sources(dictionary_page, hydrobase_source):
    adj, plan = codes.build_lookups(dictionary_page, "2026-12-09", hydrobase_source)
    seed = codes.load()
    assert list(seed.columns) == codes.LOOKUP_COLUMNS
    pd.testing.assert_frame_equal(seed[["code", "meaning", "status"]],
                                  adj[["code", "meaning", "status"]])
    plans = codes.load(codes.PLAN_TYPES_CSV)
    pd.testing.assert_frame_equal(plans[["code", "meaning", "status", "source_url"]],
                                  plan[["code", "meaning", "status", "source_url"]])


def test_a_published_plan_legend_or_a_reworded_legend_fails_loudly(dictionary_page,
                                                                   hydrobase_source):
    with pytest.raises(ValueError, match="decode it"):
        codes.build_lookups(dictionary_page.replace("Type of association plan",
                                                    "A - Augmentation, R - Replacement"),
                            "2026-12-09", hydrobase_source)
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


def test_decode_plan_type():
    assert codes.decode_plan_type("A") == "augmenting"
    assert codes.decode_plan_type("R") == "replacing"
    assert codes.decode_plan_type("E") is None      # undecoded: null, never the bare letter
    assert codes.decode_plan_type("ZZ") is None
    assert codes.decode_plan_type(None) is None and codes.decode_plan_type(" ") is None
