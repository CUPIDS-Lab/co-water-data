"""Krippendorff's alpha and the double-coding tools (#34). Synthetic coding only."""
import math

import numpy as np
import pandas as pd
import pytest

from cejcorpus import reliability

N = np.nan
# Krippendorff (2011), "Computing Krippendorff's Alpha-Reliability": 4 observers x 12
# units with missing values. Published values: nominal .743, ordinal .815, interval .849.
CANONICAL = pd.DataFrame({
    "A": [1, 2, 3, 3, 2, 1, 4, 1, 2, N, N, N],
    "B": [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, N, 3],
    "C": [N, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, N],
    "D": [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, N],
})


@pytest.mark.parametrize("level,expected", [
    ("nominal", 0.743), ("ordinal", 0.815), ("interval", 0.849)])
def test_matches_the_published_example(level, expected):
    assert reliability.krippendorff_alpha(CANONICAL, level=level) == pytest.approx(
        expected, abs=5e-4)


def test_perfect_and_undefined_agreement():
    assert reliability.krippendorff_alpha([["a", "a"], ["b", "b"], ["a", "a"]]) == 1.0
    assert math.isnan(reliability.krippendorff_alpha([["a", "a"], ["a", "a"]]))
    assert math.isnan(reliability.krippendorff_alpha([["a"], ["b", None]]))  # nothing pairable


def test_systematic_disagreement_is_negative():
    assert reliability.krippendorff_alpha([["a", "b"], ["b", "a"], ["a", "b"]]) < 0


def test_categorical_labels_and_validation():
    data = [["named_attribution", "named_attribution"], ["foia_records", "none"],
            ["none", "none"], ["direct_link_data", "direct_link_data"]]
    a = reliability.krippendorff_alpha(data)
    assert 0 < a < 1
    with pytest.raises(ValueError, match="level"):
        reliability.krippendorff_alpha(data, level="ratio")
    with pytest.raises(ValueError, match="not in categories"):
        reliability.krippendorff_alpha([[1, 2]], level="ordinal", categories=[1])


def _row(article, source, coder, ctype, rnd="calibration"):
    return {"article_id": article, "source_id": source, "coder_id": coder,
            "citation_type": ctype, "round": rnd}


def test_reliability_table_fills_implicit_absence():
    coding = pd.DataFrame([
        _row("a1", "s1", "c1", "named_attribution"),
        _row("a1", "s1", "c2", "named_attribution"),
        _row("a1", "s2", "c1", "foia_records"),        # c2 coded a1 but did not flag s2
        _row("a2", None, "c1", None),                 # c1: a2 cites no catalog source
        _row("a2", "s1", "c2", "agency_mention_ambiguous"),
        _row("a3", "s3", "c1", "embedded_viz"),        # c2 never coded a3
    ])
    t = reliability.reliability_table(coding)
    assert t.loc[("a1", "s2"), "c2"] == reliability.NO_CITATION
    assert t.loc[("a2", "s1"), "c1"] == reliability.NO_CITATION
    assert pd.isna(t.loc[("a3", "s3"), "c2"])
    assert len(t) == 4
    alpha = reliability.alpha_from_coding(coding)
    assert alpha == pytest.approx(reliability.krippendorff_alpha(t))


def test_rounds_filter():
    coding = pd.DataFrame([
        _row("a1", "s1", "c1", "named_attribution", "training"),
        _row("a1", "s1", "c2", "foia_records", "training"),
        _row("a2", "s1", "c1", "named_attribution"), _row("a2", "s1", "c2", "named_attribution"),
        _row("a3", "s1", "c1", "foia_records"), _row("a3", "s1", "c2", "foia_records"),
    ])
    assert reliability.alpha_from_coding(coding, rounds=["calibration"]) == 1.0
    assert reliability.alpha_from_coding(coding) < 1.0


def test_coder_clearance_against_the_reference():
    ref_codes = {"a1": "named_attribution", "a2": "foia_records", "a3": "direct_link_data",
                 "a4": "named_attribution", "a5": "embedded_viz"}
    reference = pd.DataFrame([_row(a, "s1", "adj", t, "adjudication") for a, t in ref_codes.items()])
    good = [_row(a, "s1", "c-good", t) for a, t in ref_codes.items()]
    bad = [_row(a, "s1", "c-bad", "named_attribution") for a in ref_codes]
    out = reliability.coder_clearance(pd.DataFrame(good + bad), reference).set_index("coder_id")
    assert bool(out.loc["c-good", "cleared"]) and out.loc["c-good", "alpha"] == 1.0
    assert not bool(out.loc["c-bad", "cleared"])
    assert out.loc["c-good", "n_articles"] == 5


def test_double_coding_sample_is_stratified_and_reproducible():
    rng = np.random.default_rng(0)
    articles = pd.DataFrame({
        "article_id": [f"a{i}" for i in range(200)],
        "outlet_id": rng.choice(["o1", "o2"], 200),
        "theme": rng.choice(["water", "fire"], 200),
        "year": rng.choice([2015, 2020], 200),
    })
    s1 = reliability.double_coding_sample(articles, seed=7)
    s2 = reliability.double_coding_sample(articles, seed=7)
    assert s1["article_id"].tolist() == s2["article_id"].tolist()
    groups = articles.groupby(["outlet_id", "theme", "year"]).size()
    picked = s1.groupby(["outlet_id", "theme", "year"]).size()
    assert (picked.reindex(groups.index) >= 1).all()          # every stratum represented
    assert 0.10 * 200 <= len(s1) <= 0.10 * 200 + len(groups)  # ~10%, ceil per stratum
    with pytest.raises(ValueError):
        reliability.double_coding_sample(articles, fraction=0)
