"""Text, link, and metadata extraction; deduplication (nb-03).

``article`` and ``body_links`` operate on article HTML, so they are stubs until the
ingest gate clears (and the ``retrieve`` extra brings in trafilatura). ``dedupe_hash``
is pure and works today on any strings.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from . import config as _config
from . import stub

DEDUPE_PREFIX_CHARS = 200


def _norm(text: str | None) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"\s+", " ", text).strip()


def dedupe_hash(headline: str | None, date: str | None, author: str | None,
                text: str | None) -> str:
    """Hash of normalized headline + date + author + the first 200 characters of text.

    Methodology 1.2 / 3.1: identifies syndicated reprints across outlets and sources.
    Whitespace and case differences do not change the hash.
    """
    key = "\x1f".join([_norm(headline), (date or "").strip()[:10], _norm(author),
                       _norm(text)[:DEDUPE_PREFIX_CHARS]])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def article(html: bytes | str, *, cfg: _config.Config | None = None) -> dict:
    """Extract main text + metadata (trafilatura -> readability -> newspaper). Stub."""
    _config.ingest_gate(cfg, "extract.article")
    raise stub(None, "extraction chain not built (needs the `retrieve` extra)")


def body_links(html: bytes | str, *, cfg: _config.Config | None = None) -> list[str]:
    """Outbound links from the main-content node only (no header/footer/aside). Stub."""
    _config.ingest_gate(cfg, "extract.body_links")
    raise stub(None, "body-link extraction not built (needs the `retrieve` extra)")
