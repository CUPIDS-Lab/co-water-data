"""Stage-B guardrails (#35) on synthetic article text. No real article or person."""
import pytest

from cejcorpus import detect

TEXT = (
    "Flows on the Example River fell to 40 percent of normal this week,\n"
    "according to  streamgage records from the Example Water Agency. A spokesperson\n"
    "for the agency said crews would inspect the dam. “We are watching it closely,”\n"
    "she said. Records the newsroom obtained under an open-records request show three "
    "inspections were skipped in 2023."
)
ALLOWED = {"src-alpha", "src-beta"}


def _raw(**kw):
    item = {"source_id": "src-alpha", "citation_type": "named_attribution",
            "quote": "streamgage records from the Example Water Agency", "confidence": 0.8}
    item.update(kw)
    return item


def test_verify_quote_span_exact_and_offsets():
    quote = "fell to 40 percent of normal"
    start, end = detect.verify_quote_span(quote, TEXT)
    assert TEXT[start:end] == quote


def test_verify_quote_span_tolerates_whitespace_and_typography_only():
    # the source has a line break and a double space inside the span
    span = detect.verify_quote_span(
        "this week, according to streamgage records from the Example Water Agency", TEXT)
    assert span is not None
    assert "\n" in TEXT[span[0]:span[1]]
    # straight quotes match the curly quotes in the source
    assert detect.verify_quote_span('"We are watching it closely,"', TEXT) is not None


@pytest.mark.parametrize("quote", [
    "Flows on the Example River fell to 45 percent of normal",       # altered number
    "flows on the example river fell to 40 percent of normal",       # case changed
    "streamgage records ... Example Water Agency",                  # ellipsis stitch
    "according to state streamgage records",                         # inserted word
    "The Example Water Agency's gauges show flows at 40 percent",    # paraphrase
])
def test_verify_quote_span_rejects_non_verbatim(quote):
    assert detect.verify_quote_span(quote, TEXT) is None


def test_reject_hallucinations_splits_and_stores_source_span():
    cands = [_raw(), _raw(quote="the Example Water Agency's dashboard shows"), _raw(quote=""),
             _raw(quote="Example")]
    result = detect.reject_hallucinations(cands, TEXT)
    assert len(result.accepted) == 1
    acc = result.accepted[0]
    assert acc["evidence_quote"] == TEXT[acc["quote_start"]:acc["quote_end"]]
    assert result.rejection_counts == {"quote_not_in_text": 1, "missing_quote": 1,
                                       "quote_too_short": 1}


def test_enforce_closed_set():
    cands = [_raw(), _raw(source_id="src-invented"), _raw(citation_type="vibes"),
             _raw(source_id=None)]
    result = detect.enforce_closed_set(cands, ALLOWED)
    assert [c["source_id"] for c in result.accepted] == ["src-alpha"]
    assert result.rejection_counts == {"closed_set_source": 2, "closed_set_type": 1}


def test_apply_llm_guardrails_end_to_end():
    raw = [
        _raw(),                                                        # ok
        _raw(source_id="src-alpha", quote="fell to 40 percent of normal this week"),  # dup
        _raw(source_id="src-beta", citation_type="foia_records",
             quote="Records the newsroom obtained under an open-records request", confidence=7),
        _raw(source_id="src-made-up"),                                 # outside closed set
        _raw(source_id="src-beta", quote="inspections were skipped in 2022"),  # not in text
        {"source_id": "src-beta"},                                     # malformed
        "not a dict",
    ]
    result = detect.apply_llm_guardrails(raw, "syn-1", TEXT, ALLOWED,
                                         model="example-model:7b", prompt_version="p0")
    acc = {c["source_id"]: c for c in result.accepted}
    assert set(acc) == {"src-alpha", "src-beta"}
    assert acc["src-alpha"]["detection_method"] == "llm"
    assert acc["src-alpha"]["verification_status"] == "auto"
    assert acc["src-alpha"]["attribution_strength"] == 3
    assert acc["src-alpha"]["model"] == "example-model:7b"
    assert acc["src-beta"]["data_origin"] == "primary_records"
    assert acc["src-beta"]["confidence"] is None                      # out of range dropped
    assert result.rejection_counts == {"duplicate_source": 1, "closed_set_source": 1,
                                       "quote_not_in_text": 1, "malformed": 2}


def test_apply_llm_guardrails_requires_model_and_prompt():
    with pytest.raises(ValueError, match="prompt_version"):
        detect.apply_llm_guardrails([], "syn-1", TEXT, ALLOWED, model="m", prompt_version="")


def test_guardrail_output_fits_the_citations_contract():
    import pandas as pd

    from cejcorpus import schema

    result = detect.apply_llm_guardrails([_raw()], "syn-1", TEXT, ALLOWED,
                                         model="m", prompt_version="p0")
    rows = [{**c, "citation_id": "c1", "run_id": "r"} for c in result.accepted]
    schema.Citations.validate(pd.DataFrame(rows))
