"""Two-stage citation detector (nb-05; methodology 3.3).

* **Stage A** (``url_match``) - deterministic host[/path] matching of an article's
  body links against the source dictionary. High precision; the system of record.
* **Stage B** (``llm_classify``) - closed-set LLM classification of prose candidates,
  with a verbatim quote span per asserted citation. Stub (register M7); its guardrails
  are tracked in #35.

Every candidate starts at ``verification_status = 'auto'``: a candidate, not a label,
until nb-07 validates it.
"""
from __future__ import annotations

from collections.abc import Iterable

from . import config as _config
from . import dictionary as _dictionary
from . import stub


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
    """Stage B: closed-set LLM classification with quote spans. Stub (M7; ingest gate)."""
    _config.ingest_gate(cfg, "detect.llm_classify")
    _config.require_stage(cfg, "detect")
    raise stub("M7", "LLM classifier not built; set llm.model and the prompt template")


def reject_hallucinations(candidates: list[dict], article_text: str) -> list[dict]:
    """Drop LLM candidates whose quote is not verbatim in the text. Stub (#35)."""
    raise stub(None, "quote-span verification is tracked in issue #35")
