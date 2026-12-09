"""The State of Colorado's required redistribution disclaimer (issue #92).

The State of Colorado's Terms of Service for data it publishes (DWR / CDSS REST,
HydroBase, Colorado Information Marketplace) require every product, service,
output or accompanying documentation that incorporates, uses or redistributes the
data to carry this disclaimer **verbatim**, in an appropriate and reasonably
accessible location. Terms: :data:`TERMS_URL`, retrieved :data:`RETRIEVED`.

Every pipeline that republishes State of Colorado data carries the text in its
README, its data dictionary and its Dataverse ``dataset.json``; each such pipeline
has a test that calls :func:`missing_from` on those files so the text can't be
dropped or paraphrased by a later edit.

Do not edit :data:`PARAGRAPHS` except to re-copy the terms page when the State
revises it (then bump :data:`RETRIEVED` and log it in the decision log).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TERMS_URL = "https://dwr.state.co.us/Tools/TermsOfUse.htm"
RETRIEVED = "2026-12-09"

#: The quoted disclaimer from the Terms of Service, one entry per paragraph.
PARAGRAPHS: tuple[str, ...] = (
    ("The data presented here may have been modified, processed, or incorporated "
     "into other data, products, or analyses, and may differ from the original "
     "source data obtained from the State of Colorado. The State of Colorado has "
     "not verified the appropriateness or accuracy of the data's use for this "
     "purpose."),
    ("THE STATE OF COLORADO MAKES NO REPRESENTATIONS OR WARRANTY AS TO THE "
     "COMPLETENESS, ACCURACY, TIMELINESS, OR CONTENT OF ANY DATA MADE AVAILABLE "
     "UNDER THESE TERMS OF SERVICE. THE STATE OF COLORADO EXPRESSLY DISCLAIMS ALL "
     "WARRANTIES, WHETHER EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTIES OF "
     "MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE."),
    ("The source data is subject to change as corrections, modifications, and "
     "updates are made. Use of the data is at one's own risk."),
)

#: The whole disclaimer as plain text (paragraphs separated by a blank line).
TEXT = "\n\n".join(PARAGRAPHS)


def as_markdown() -> str:
    """The disclaimer as a Markdown blockquote, ready to paste into a README."""
    return "\n>\n".join("> " + p for p in PARAGRAPHS)


def _normalize(text: str) -> str:
    """Collapse whitespace and Markdown blockquote markers so wrapping doesn't matter."""
    text = re.sub(r"(?m)^\s*>\s?", " ", text)
    return " ".join(text.split())


def contains(text: str) -> bool:
    """True if ``text`` carries every paragraph of the disclaimer, word for word."""
    flat = _normalize(text)
    return all(_normalize(p) in flat for p in PARAGRAPHS)


def missing_from(paths: list[Path]) -> list[str]:
    """Return the files among ``paths`` that lack the verbatim disclaimer.

    A ``.json`` file is checked on its parsed string values (so JSON escaping
    doesn't hide the text); anything else is checked as text.
    """
    missing = []
    for path in paths:
        raw = Path(path).read_text(encoding="utf-8")
        if Path(path).suffix == ".json":
            raw = "\n".join(_strings(json.loads(raw)))
        if not contains(raw):
            missing.append(str(path))
    return missing


def _strings(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []
