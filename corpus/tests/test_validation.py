"""Detector validation harness and promotion rule (#35), on synthetic gold standards."""
import pandas as pd
import pytest

from cejcorpus import reliability

from .conftest import FIXTURES


@pytest.fixture
def gold():
    return reliability.load_gold(FIXTURES / "gold_synthetic.csv")


@pytest.fixture
def pred():
    return pd.read_csv(FIXTURES / "pred_synthetic.csv", dtype=str)


def test_load_gold_validates(tmp_path):
    def write(body):
        p = tmp_path / "g.csv"
        p.write_text("article_id,source_id,citation_type\n" + body)
        return p
    with pytest.raises(ValueError, match="unknown citation_type"):
        reliability.load_gold(write("a,s,vibes\n"))
    with pytest.raises(ValueError, match="both set or both blank"):
        reliability.load_gold(write("a,s,\n"))
    with pytest.raises(ValueError, match="duplicate"):
        reliability.load_gold(write("a,s,foia_records\na,s,named_attribution\n"))
    with pytest.raises(ValueError, match="not in the catalog"):
        reliability.load_gold(write("a,s,foia_records\n"), allowed_source_ids={"t"})
    with pytest.raises(ValueError, match="missing column"):
        reliability.validate_gold(pd.DataFrame({"article_id": ["a"]}))


def test_precision_recall_all_llm(pred, gold):
    m = reliability.precision_recall(pred, gold, detection_method="llm")
    assert m["n_articles_coded"] == 3
    assert m["n_pred_unscored"] == 1                    # syn-a9 was never gold-coded
    # llm predictions scored: (a1,beta,named) TP; (a2,alpha,viz) wrong type; (a3,gamma) FP
    assert (m["presence"]["tp"], m["presence"]["fp"], m["presence"]["fn"]) == (2, 1, 1)
    assert (m["overall"]["tp"], m["overall"]["fp"], m["overall"]["fn"]) == (1, 2, 2)
    assert m["overall"]["precision"] == pytest.approx(1 / 3)
    assert m["overall"]["recall"] == pytest.approx(1 / 3)
    named = m["per_type"]["named_attribution"]
    assert (named["tp"], named["fp"], named["fn"]) == (1, 1, 1)
    assert m["per_type"]["embedded_viz"]["precision"] == 0.0
    assert m["per_type"]["embedded_viz"]["f1"] is None            # recall undefined
    assert m["per_type"]["foia_records"]["precision"] is None


def test_precision_recall_url_match(pred, gold):
    m = reliability.precision_recall(pred, gold, detection_method="url_match")
    assert m["overall"]["precision"] == 1.0
    assert m["per_type"]["direct_link_data"]["recall"] == 1.0


def _metrics(per_type):
    base = {t: {"precision": None, "n_pred": 0} for t in reliability.schema.CITATION_TYPES}
    base.update(per_type)
    return {"per_type": base}


def test_promotion_rule():
    m = _metrics({
        "direct_link_data": {"precision": 0.95, "n_pred": 200},
        "named_attribution": {"precision": 0.899, "n_pred": 200},
        "embedded_viz": {"precision": 1.0, "n_pred": 5},
        "agency_mention_ambiguous": {"precision": 1.0, "n_pred": 500},
        "foia_records": {"precision": 0.90, "n_pred": 30},
    })
    d = reliability.promotion_decision(m, threshold=0.90, min_support=30)
    assert d["direct_link_data"]["promote"] is True
    assert d["foia_records"]["promote"] is True                       # boundary: >= threshold
    assert d["named_attribution"]["promote"] is False
    assert "0.899" in d["named_attribution"]["reason"]
    assert d["embedded_viz"]["promote"] is False                      # too little support
    assert d["agency_mention_ambiguous"]["promote"] is False          # never
    assert d["secondary_citation"]["promote"] is False                # nothing to score


def test_promote_only_touches_qualifying_candidates():
    rows = pd.DataFrame([
        {"citation_type": "named_attribution", "detection_method": "llm",
         "verification_status": "auto", "evidence_quote": "a verbatim span of text"},
        {"citation_type": "named_attribution", "detection_method": "llm",
         "verification_status": "auto", "evidence_quote": ""},              # no evidence
        {"citation_type": "embedded_viz", "detection_method": "llm",
         "verification_status": "auto", "evidence_quote": "another span"},  # type not promoted
        {"citation_type": "named_attribution", "detection_method": "url_match",
         "verification_status": "auto", "evidence_quote": "https://x.example/"},  # other method
        {"citation_type": "named_attribution", "detection_method": "llm",
         "verification_status": "human_confirmed", "evidence_quote": "span"},  # already reviewed
    ])
    decision = {"named_attribution": {"promote": True}, "embedded_viz": {"promote": False}}
    out = reliability.promote(rows, decision, detection_method="llm")
    assert out["verification_status"].tolist() == [
        "auto_promoted", "auto", "auto", "auto", "human_confirmed"]
    assert rows["verification_status"].tolist()[0] == "auto"             # input untouched


def test_gold_from_coding_table():
    coding = pd.DataFrame([
        {"article_id": "a1", "source_id": "s1", "citation_type": "foia_records", "is_gold": 1},
        {"article_id": "a1", "source_id": "s2", "citation_type": None, "is_gold": 1},
        {"article_id": "a2", "source_id": "s1", "citation_type": None, "is_gold": 1},
        {"article_id": "a3", "source_id": "s1", "citation_type": "foia_records", "is_gold": 0},
    ])
    gold = reliability.gold_from_coding(coding)
    assert sorted(map(tuple, gold[["article_id", "source_id", "citation_type"]].values)) == [
        ("a1", "s1", "foia_records"), ("a2", "", "")]


def test_evaluate_cli_writes_report(tmp_path, capsys):
    out = tmp_path / "report.md"
    rc = reliability.main(["evaluate", "--pred", str(FIXTURES / "pred_synthetic.csv"),
                           "--gold", str(FIXTURES / "gold_synthetic.csv"), "--method", "llm",
                           "--min-support", "1", "--out", str(out)])
    assert rc == 0
    report = out.read_text()
    assert report == capsys.readouterr().out
    assert "precision >= 0.90" in report
    assert "| `named_attribution` | 1 | 1 | 1 | 0.500 |" in report
