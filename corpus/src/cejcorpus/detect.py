"""Two-stage citation detector (nb-05; methodology 3.3) and its guardrails (#35).

* **Stage A** (``url_match``) - deterministic host[/path] matching of an article's
  body links against the source dictionary. High precision; the system of record.
* **Stage B** (``llm_classify``) - closed-set LLM classification of prose candidates.
  The client is a stub (register M7). Its output must pass ``apply_llm_guardrails``
  before it is stored:

  1. **Output contract** - every asserted citation names a ``source_id``, a
     ``citation_type``, and a verbatim ``quote``.
  2. **Closed set** - ``source_id`` must be a catalog source and ``citation_type`` one
     of the six codebook types; anything else is rejected, never mapped.
  3. **Quote-span verification** - the quote must occur verbatim in the article text
     (``verify_quote_span``); quotes that do not are rejected as hallucinations.

Every surviving candidate is stored with ``verification_status = 'auto'``. Whether a
method's labels may be promoted unreviewed is decided by measured precision against
a gold standard (``reliability.promotion_decision``), never here.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from . import config as _config
from . import dictionary as _dictionary
from . import schema, stub

# A quote shorter than this cannot show *what* was attributed (a bare "EPA" matches
# almost any article), so it is rejected even if it occurs in the text.
MIN_QUOTE_CHARS = 20

# Typographic variants an LLM may normalize when it copies text. Mapping them both
# ways is not paraphrase tolerance: every other character must match exactly.
_EQUIVALENT_CHARS = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", " ": " ",
})


def url_match(article_id: str, article_links: Iterable[str],
              source_dictionary: _dictionary.SourceDictionary) -> list[dict]:
    """Stage A: one ``direct_link_data`` candidate per (article, source), first link wins.

    ``article_links`` must already be body links only (``extract.body_links``), so
    boilerplate navigation and footer links never reach the matcher.
    """
    out: dict[str, dict] = {}
    for url in article_links:
        for source_id in _dictionary.match(url, source_dictionary):
            out.setdefault(source_id, {
                "article_id": article_id,
                "source_id": source_id,
                "citation_type": "direct_link_data",
                "attribution_strength": 1,
                "data_origin": "published_portal",
                "is_secondary": 0,
                "evidence_quote": url,
                "cited_url": url,
                "detection_method": "url_match",
                "confidence": 1.0,
                "verification_status": "auto",
            })
    return list(out.values())


# === STUB:MANUAL-CONFIG ===  register M7: LLM endpoint, model, and prompt template.

def llm_classify(article_text: str, candidate_sources: list[str], *,
                 cfg: _config.Config | None = None) -> list[dict]:
    """Stage B: closed-set LLM classification with quote spans. Stub (M7; ingest gate).

    When built, it must return raw model output and pass it through
    ``apply_llm_guardrails`` before anything is stored.
    """
    _config.ingest_gate(cfg, "detect.llm_classify")
    _config.require_stage(cfg, "detect")
    raise stub("M7", "LLM classifier not built; set llm.model and the prompt template")


# --- Guardrails (#35) -------------------------------------------------------------

def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Map equivalent characters, collapse whitespace runs to one space, and keep, for
    each output character, its index in the original text."""
    out: list[str] = []
    index: list[int] = []
    in_space = False
    for i, ch in enumerate(text.translate(_EQUIVALENT_CHARS)):
        if ch.isspace():
            if not in_space and out:
                out.append(" ")
                index.append(i)
            in_space = True
            continue
        in_space = False
        out.append(ch)
        index.append(i)
    if out and out[-1] == " ":
        out.pop()
        index.pop()
    return "".join(out), index


def verify_quote_span(quote: str, text: str) -> tuple[int, int] | None:
    """Return ``(start, end)`` of ``quote`` in ``text``, or ``None`` if it is not there.

    Matching is verbatim and case-sensitive. The only tolerances are whitespace runs
    (line breaks, double spaces) and typographic equivalents (curly vs straight quotes,
    en/em dashes vs hyphens). Ellipses, paraphrase, and stitched fragments fail. The
    span indexes the original ``text``.
    """
    q, _ = _normalize_with_map(quote or "")
    if not q:
        return None
    t, index = _normalize_with_map(text or "")
    pos = t.find(q)
    if pos < 0:
        return None
    return index[pos], index[pos + len(q) - 1] + 1


@dataclass
class GuardrailResult:
    accepted: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)     # each carries rejection_reason

    @property
    def rejection_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for r in self.rejected:
            key = r["rejection_reason"].split(":")[0]
            counts[key] = counts.get(key, 0) + 1
        return counts


def _reject(cand: dict, reason: str) -> dict:
    return {**cand, "rejection_reason": reason}


def enforce_closed_set(candidates: Iterable[dict], allowed_source_ids: Iterable[str]
                       ) -> GuardrailResult:
    """Keep only candidates naming a catalog source and a codebook citation type."""
    allowed = set(allowed_source_ids)
    result = GuardrailResult()
    for cand in candidates:
        sid, ctype = cand.get("source_id"), cand.get("citation_type")
        if sid not in allowed:
            result.rejected.append(_reject(cand, f"closed_set_source: {sid!r}"))
        elif ctype not in schema.CITATION_TYPES:
            result.rejected.append(_reject(cand, f"closed_set_type: {ctype!r}"))
        else:
            result.accepted.append(cand)
    return result


def reject_hallucinations(candidates: Iterable[dict], article_text: str, *,
                          min_quote_chars: int = MIN_QUOTE_CHARS) -> GuardrailResult:
    """Keep only candidates whose ``quote`` occurs verbatim in ``article_text``.

    Accepted candidates get ``evidence_quote`` set to the exact span from the article
    (so the stored evidence is the source text, not the model's copy) and
    ``quote_start`` / ``quote_end`` offsets.
    """
    result = GuardrailResult()
    for cand in candidates:
        quote = (cand.get("quote") or "").strip()
        if not quote:
            result.rejected.append(_reject(cand, "missing_quote"))
            continue
        if len(" ".join(quote.split())) < min_quote_chars:
            result.rejected.append(_reject(cand, f"quote_too_short: {len(quote)} chars"))
            continue
        span = verify_quote_span(quote, article_text)
        if span is None:
            result.rejected.append(_reject(cand, "quote_not_in_text"))
            continue
        start, end = span
        result.accepted.append({**cand, "evidence_quote": article_text[start:end],
                                "quote_start": start, "quote_end": end})
    return result


REQUIRED_LLM_KEYS = ("source_id", "citation_type", "quote")


def apply_llm_guardrails(raw: Iterable[dict], article_id: str, article_text: str,
                         allowed_source_ids: Iterable[str], *, model: str,
                         prompt_version: str, min_quote_chars: int = MIN_QUOTE_CHARS
                         ) -> GuardrailResult:
    """Run every Stage-B guardrail and shape survivors as ``citations`` candidates.

    ``model`` and ``prompt_version`` are required so every stored LLM label records
    what produced it (methodology 4.5). Duplicate (article, source) assertions keep
    the first that passes.
    """
    if not model or not prompt_version:
        raise ValueError("model and prompt_version are required to store LLM output")
    result = GuardrailResult()
    shaped = []
    for item in raw:
        if not isinstance(item, dict):
            result.rejected.append({"raw": item, "rejection_reason": "malformed: not an object"})
            continue
        missing = [k for k in REQUIRED_LLM_KEYS if not item.get(k)]
        if missing and missing != ["quote"]:          # a missing quote is reported below
            result.rejected.append(_reject(item, f"malformed: missing {', '.join(missing)}"))
            continue
        shaped.append(item)

    closed = enforce_closed_set(shaped, allowed_source_ids)
    quoted = reject_hallucinations(closed.accepted, article_text,
                                   min_quote_chars=min_quote_chars)
    result.rejected += closed.rejected + quoted.rejected

    seen: set[str] = set()
    for cand in quoted.accepted:
        sid = cand["source_id"]
        if sid in seen:
            result.rejected.append(_reject(cand, "duplicate_source"))
            continue
        seen.add(sid)
        ctype = cand["citation_type"]
        confidence = cand.get("confidence")
        result.accepted.append({
            "article_id": article_id,
            "source_id": sid,
            "citation_type": ctype,
            "attribution_strength": schema.ATTRIBUTION_STRENGTH[ctype],
            "data_origin": ("primary_records" if ctype == "foia_records"
                            else cand.get("data_origin")
                            if cand.get("data_origin") in schema.DATA_ORIGINS else "unclear"),
            "is_secondary": int(ctype == "secondary_citation"),
            "evidence_quote": cand["evidence_quote"],
            "detection_method": "llm",
            "confidence": (float(confidence) if isinstance(confidence, (int, float))
                           and 0 <= confidence <= 1 else None),
            "verification_status": "auto",
            "model": model,
            "prompt_version": prompt_version,
        })
    return result
