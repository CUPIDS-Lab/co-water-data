"""Canonical tables, enums, and contracts for the corpus database.

The single source of truth for the schema in ``context/methodology.md`` section 5 and
``context/architecture.md`` section 8. From ``TABLES`` this module derives:

* ``to_sql()`` - the SQLite DDL, mirrored in ``corpus/schema.sql``;
* ``dataframe_schema(name)`` - a pandera contract for each notebook boundary;
* ``data_dictionary_markdown()`` - ``corpus/docs/data-dictionary.md``.

Tests fail if either committed mirror drifts from this module.

Every table carries the ``GOVERNANCE.md`` access tier its rows fall under. No table
stores article text: ``articles`` holds pointers (``raw_html_key``, ``text_key``) into
restricted object storage, and the public site shows metadata, short excerpts, and
archived links only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandera.pandas as pa

# --- Enumerations (methodology sections 1.1-1.4, 4.3, 5.1) -----------------------

# Ordered strongest -> weakest evidence; position + 1 is the attribution_strength.
CITATION_TYPES: tuple[str, ...] = (
    "direct_link_data",
    "embedded_viz",
    "named_attribution",
    "agency_mention_ambiguous",
    "foia_records",
    "secondary_citation",
)
ATTRIBUTION_STRENGTH: dict[str, int] = {t: i + 1 for i, t in enumerate(CITATION_TYPES)}
COVERAGE_TIERS: tuple[str, ...] = ("dedicated-beat", "occasional", "one-off")
AFFILIATION_TYPES: tuple[str, ...] = (
    "staff", "freelance", "student", "newsletter", "fellow", "national", "wire",
)
GENRES: tuple[str, ...] = (
    "news", "investigation", "column-opinion", "explainer", "newsletter", "multimedia",
    "data-viz",
)
DATA_ORIGINS: tuple[str, ...] = ("published_portal", "primary_records", "unclear")
DETECTION_METHODS: tuple[str, ...] = ("url_match", "llm", "human")
# auto = candidate awaiting review; auto_promoted = stored unreviewed because the method's
# measured precision cleared the pre-registered threshold (reliability.promote, #35).
VERIFICATION_STATUSES: tuple[str, ...] = (
    "auto", "auto_promoted", "human_confirmed", "adjudicated",
)
DISAMBIGUATION_STATUSES: tuple[str, ...] = ("confirmed", "probable", "unresolved")
BYLINE_TYPES: tuple[str, ...] = ("person", "staff", "wire")
# Coding rounds (codebook Part D) and the codebook version every coding row records.
CODING_ROUNDS: tuple[str, ...] = ("training", "calibration", "live", "adjudication")
CODEBOOK_VERSION = "0.1.0-draft"            # corpus/docs/codebook.md

ENUMS: dict[str, tuple[str, ...]] = {
    "citation_type": CITATION_TYPES,
    "coverage_tier": COVERAGE_TIERS,
    "affiliation_type": AFFILIATION_TYPES,
    "genre": GENRES,
    "data_origin": DATA_ORIGINS,
    "detection_method": DETECTION_METHODS,
    "verification_status": VERIFICATION_STATUSES,
    "disambiguation_status": DISAMBIGUATION_STATUSES,
    "byline_type": BYLINE_TYPES,
    "round": CODING_ROUNDS,
}

ACCESS_TIERS: tuple[str, ...] = ("public", "restricted", "sensitive")


@dataclass(frozen=True)
class Column:
    name: str
    sqltype: str                      # TEXT | INTEGER | REAL
    doc: str
    pk: bool = False
    fk: str | None = None             # "table.column"
    enum: str | None = None           # key into ENUMS
    nullable: bool = True
    check: str | None = None          # extra SQL CHECK expression


@dataclass(frozen=True)
class Table:
    name: str
    doc: str
    access_tier: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...] = field(default=())

    @property
    def key(self) -> tuple[str, ...]:
        return self.primary_key or tuple(c.name for c in self.columns if c.pk)

    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]


def _c(name, sqltype, doc, **kw) -> Column:
    return Column(name=name, sqltype=sqltype, doc=doc, **kw)


RUN_ID = _c("run_id", "TEXT", "Run that created or last edited the row "
            "(`config.new_run_id()`).", nullable=False)
BOOL = "INTEGER"   # SQLite has no boolean; 0/1 with a CHECK

TABLES: dict[str, Table] = {t.name: t for t in (
    Table("outlets", "News outlets in the sampling frame (methodology 2.1).", "public", (
        _c("outlet_id", "TEXT", "Stable surrogate key.", pk=True, nullable=False),
        _c("name", "TEXT", "Outlet name.", nullable=False),
        _c("type", "TEXT", "Tier from methodology 2.1 (legacy daily, nonprofit/digital, ...)."),
        _c("hq_city", "TEXT", "Headquarters city."),
        _c("ownership", "TEXT", "Owner or ownership model."),
        _c("founded", "TEXT", "Founding date (ISO-8601, partial allowed)."),
        _c("defunct", BOOL, "1 if the outlet has closed.", check="defunct IN (0, 1)"),
        _c("last_pub_date", "TEXT", "Last publication date if defunct."),
        _c("sitemap_url", "TEXT", "Sitemap URL."),
        _c("rss_url", "TEXT", "RSS URL."),
        _c("author_archive_pattern", "TEXT", "Author-archive URL pattern (register M2)."),
        _c("paywall_status", "TEXT", "none / metered / hard / unknown."),
        RUN_ID,
    )),
    Table("journalists", "People (and org bylines) in the frame. Professional information "
          "only (methodology 6.2). Identity linked to article text is the sensitive tier.",
          "sensitive", (
        _c("journalist_id", "TEXT", "Stable internal ID; never merged on name alone.",
           pk=True, nullable=False),
        _c("full_name", "TEXT", "Byline name as published."),
        _c("name_variants", "TEXT", "JSON array of byline variants."),
        _c("affiliation_type", "TEXT", "Employment relationship.", enum="affiliation_type"),
        _c("coverage_tier", "TEXT", "Beat-test tier (methodology 1.1).", enum="coverage_tier"),
        _c("co_resident", BOOL, "1 if Colorado-based.", check="co_resident IN (0, 1)"),
        _c("is_org_byline", BOOL, "1 for staff/wire bylines (excluded from person-level "
           "analysis).", check="is_org_byline IN (0, 1)"),
        _c("disambiguation_status", "TEXT", "Identity resolution confidence.",
           enum="disambiguation_status"),
        _c("notes", "TEXT", "Coder notes (professional facts only)."),
        _c("created_by", "TEXT", "Coder or process that created the row."),
        RUN_ID,
    )),
    Table("affiliations", "Journalist-outlet affiliation history.", "sensitive", (
        _c("affiliation_id", "TEXT", "Surrogate key.", pk=True, nullable=False),
        _c("journalist_id", "TEXT", "Journalist.", fk="journalists.journalist_id",
           nullable=False),
        _c("outlet_id", "TEXT", "Outlet.", fk="outlets.outlet_id", nullable=False),
        _c("start_date", "TEXT", "Start (ISO-8601)."),
        _c("end_date", "TEXT", "End (ISO-8601); null if current."),
        _c("role", "TEXT", "Role as published (reporter, editor, fellow, ...)."),
        RUN_ID,
    )),
    Table("articles", "Article metadata. Text and HTML are pointers into restricted "
          "storage, never inline.", "restricted", (
        _c("article_id", "TEXT", "Stable surrogate key.", pk=True, nullable=False),
        _c("outlet_id", "TEXT", "Publishing outlet.", fk="outlets.outlet_id"),
        _c("headline", "TEXT", "Headline."),
        _c("canonical_url", "TEXT", "Canonical URL (`retrieve.canonical_url`)."),
        _c("publication_date", "TEXT", "Publication date (ISO-8601)."),
        _c("section_beat", "TEXT", "Section or beat label from the outlet."),
        _c("genre", "TEXT", "Genre (methodology 1.2).", enum="genre"),
        _c("topic_tags", "TEXT", "JSON array of topic tags."),
        _c("byline_type", "TEXT", "person / staff / wire.", enum="byline_type"),
        _c("is_syndicated", BOOL, "1 for wire or syndicated reprints.",
           check="is_syndicated IN (0, 1)"),
        _c("is_roundup", BOOL, "1 for link roundups (excluded unless ambiguous).",
           check="is_roundup IN (0, 1)"),
        _c("co_nexus", BOOL, "1 if the article has a Colorado nexus.",
           check="co_nexus IN (0, 1)"),
        _c("series_id", "TEXT", "Series grouping, if any."),
        _c("source_method", "TEXT", "Retrieval method (media_cloud, gdelt, sitemap, "
           "wayback, library_export)."),
        _c("retrieved_at", "TEXT", "Retrieval timestamp (ISO-8601 UTC)."),
        _c("raw_html_key", "TEXT", "Object key of the raw HTML in R2 (restricted)."),
        _c("text_key", "TEXT", "Object key of the extracted text in R2 (restricted)."),
        _c("links_unavailable", BOOL, "1 for library-database records without hyperlinks.",
           check="links_unavailable IN (0, 1)"),
        _c("needs_render", BOOL, "1 if a headless browser is needed to extract.",
           check="needs_render IN (0, 1)"),
        _c("archive_url", "TEXT", "Wayback snapshot of the article."),
        _c("archive_timestamp", "TEXT", "Snapshot timestamp (YYYYMMDDhhmmss)."),
        _c("dedupe_hash", "TEXT", "`extract.dedupe_hash` value."),
        RUN_ID,
    )),
    Table("article_authors", "Article-journalist junction.", "sensitive", (
        _c("article_id", "TEXT", "Article.", fk="articles.article_id", nullable=False),
        _c("journalist_id", "TEXT", "Journalist.", fk="journalists.journalist_id",
           nullable=False),
        _c("byline_order", "INTEGER", "1-based position in the byline."),
        RUN_ID,
    ), primary_key=("article_id", "journalist_id")),
    Table("data_sources", "The 56-source catalog, loaded read-only from "
          "the newest dated vintage of docs/planning/colorado_environmental_data_sources.<date>.json.", "public", (
        _c("source_id", "TEXT", "Catalog `id`.", pk=True, nullable=False),
        _c("name", "TEXT", "Catalog `name`.", nullable=False),
        _c("theme", "TEXT", "JSON array of catalog `themes`."),
        _c("provenance_tier", "TEXT", "Catalog `tier` (federal / state / local-regional)."),
        _c("agency", "TEXT", "Catalog `agency`."),
        _c("landing_url", "TEXT", "Catalog `links.landing_page`."),
        _c("doc_url", "TEXT", "Catalog `links.documentation`."),
        _c("match_hosts", "TEXT", "JSON array of host[/path] rules (`dictionary`)."),
        _c("match_keywords", "TEXT", "JSON array of prose aliases (register M6)."),
        RUN_ID,
    )),
    Table("citations", "Article x data-source citations: the heart of the database.",
          "restricted", (
        _c("citation_id", "TEXT", "Surrogate key.", pk=True, nullable=False),
        _c("article_id", "TEXT", "Citing article.", fk="articles.article_id", nullable=False),
        _c("source_id", "TEXT", "Cited catalog source (closed set).",
           fk="data_sources.source_id", nullable=False),
        _c("citation_type", "TEXT", "Typology from methodology 1.4.", enum="citation_type",
           nullable=False),
        _c("attribution_strength", "INTEGER", "1 (strongest) to 6; position of "
           "citation_type.", check="attribution_strength BETWEEN 1 AND 6"),
        _c("data_origin", "TEXT", "Where the data came from.", enum="data_origin"),
        _c("is_secondary", BOOL, "1 if cited via another outlet.",
           check="is_secondary IN (0, 1)"),
        _c("evidence_quote", "TEXT", "Verbatim supporting span (short excerpt) or the "
           "matched URL."),
        _c("detection_method", "TEXT", "How the citation was found.",
           enum="detection_method", nullable=False),
        _c("confidence", "REAL", "Detector confidence, 0-1.",
           check="confidence BETWEEN 0 AND 1"),
        _c("verification_status", "TEXT", "auto = candidate; auto_promoted = detector "
           "validated above threshold (#35); human_confirmed; adjudicated.",
           enum="verification_status", nullable=False),
        _c("coder_id", "TEXT", "Human coder, if any."),
        _c("cited_url", "TEXT", "The cited URL, if linked."),
        _c("cited_url_archive", "TEXT", "Wayback snapshot of the cited URL."),
        _c("cited_url_archive_ts", "TEXT", "Snapshot timestamp (YYYYMMDDhhmmss)."),
        _c("model", "TEXT", "LLM model name/version for detection_method = llm."),
        _c("prompt_version", "TEXT", "Prompt template version for detection_method = llm."),
        RUN_ID,
    )),
    Table("coding", "Human coding: gold standard and double-coding (architecture 8).",
          "restricted", (
        _c("coding_id", "TEXT", "Surrogate key.", pk=True, nullable=False),
        _c("article_id", "TEXT", "Coded article.", fk="articles.article_id", nullable=False),
        _c("source_id", "TEXT", "Catalog source the judgment is about; null = the coder "
           "found no catalog source cited in the article.", fk="data_sources.source_id"),
        _c("coder_id", "TEXT", "Pseudonymous coder ID (not a name).", nullable=False),
        _c("citation_type", "TEXT", "Coded type; null means 'no citation of this source'.",
           enum="citation_type"),
        _c("round", "TEXT", "Coding round (codebook Part D).", enum="round", nullable=False),
        _c("is_gold", BOOL, "1 if this row is the adjudicated gold-standard label.",
           check="is_gold IN (0, 1)"),
        _c("codebook_version", "TEXT", "Codebook version the coder used."),
        _c("notes", "TEXT", "Rationale (no personal data)."),
        RUN_ID,
    )),
    Table("provenance", "Per-extract provenance sidecar keyed on (article_id, "
          "retrieval_run) (architecture 10).", "restricted", (
        _c("article_id", "TEXT", "Article.", fk="articles.article_id", nullable=False),
        _c("retrieval_run", "TEXT", "Run that fetched this extract.", nullable=False),
        _c("source_method", "TEXT", "Retrieval method."),
        _c("tool", "TEXT", "Tool that produced the extract."),
        _c("tool_version", "TEXT", "Tool version."),
        _c("fetched_at", "TEXT", "Fetch timestamp (ISO-8601 UTC)."),
        _c("content_sha256", "TEXT", "SHA-256 of the raw bytes."),
        RUN_ID,
    ), primary_key=("article_id", "retrieval_run")),
)}


def _column_sql(table: Table, col: Column) -> str:
    parts = [col.name, col.sqltype]
    if col.pk and len(table.key) == 1:
        parts.append("PRIMARY KEY")
    if not col.nullable and not (col.pk and len(table.key) == 1):
        parts.append("NOT NULL")
    if col.enum:
        values = ", ".join(f"'{v}'" for v in ENUMS[col.enum])
        parts.append(f"CHECK ({col.name} IN ({values}))")
    if col.check:
        parts.append(f"CHECK ({col.check})")
    if col.fk:
        ref_table, ref_col = col.fk.split(".")
        parts.append(f"REFERENCES {ref_table}({ref_col})")
    return " ".join(parts)


def table_sql(name: str) -> str:
    table = TABLES[name]
    lines = [_column_sql(table, c) for c in table.columns]
    if len(table.key) > 1:
        lines.append(f"PRIMARY KEY ({', '.join(table.key)})")
    body = ",\n    ".join(lines)
    return (f"-- {table.doc} [access tier: {table.access_tier}]\n"
            f"CREATE TABLE IF NOT EXISTS {name} (\n    {body}\n);")


def to_sql() -> str:
    """The full SQLite DDL (mirrored, byte for byte, in ``corpus/schema.sql``)."""
    header = ("-- Generated from cejcorpus.schema.TABLES - do not edit by hand.\n"
              "-- Regenerate: uv run python -m cejcorpus.schema --sql > schema.sql\n")
    return header + "\n\n".join(table_sql(n) for n in TABLES) + "\n"


def ensure(db) -> None:
    """Create every table if absent on an open ``sqlite3`` connection."""
    db.executescript(to_sql())
    db.commit()


def dataframe_schema(name: str) -> pa.DataFrameSchema:
    """A pandera contract for one table (enum + range checks, required columns)."""
    table = TABLES[name]
    dtype = {"TEXT": object, "INTEGER": "Int64", "REAL": float}
    columns = {}
    for c in table.columns:
        checks = []
        if c.enum:
            checks.append(pa.Check.isin(list(ENUMS[c.enum])))
        if c.sqltype == BOOL and c.check and "IN (0, 1)" in c.check:
            checks.append(pa.Check.isin([0, 1]))
        if c.name == "attribution_strength":
            checks.append(pa.Check.in_range(1, 6))
        if c.name == "confidence":
            checks.append(pa.Check.in_range(0.0, 1.0))
        columns[c.name] = pa.Column(dtype[c.sqltype], checks=checks, nullable=c.nullable,
                                    coerce=True, required=not c.nullable)
    return pa.DataFrameSchema(columns, strict=True, name=name,
                              unique=list(table.key) or None)


Articles = dataframe_schema("articles")
Citations = dataframe_schema("citations")
Coding = dataframe_schema("coding")


def data_dictionary_markdown() -> str:
    """Render the data dictionary (mirrored in ``corpus/docs/data-dictionary.md``)."""
    out = [
        "# cejcorpus data dictionary",
        "",
        "Generated from `src/cejcorpus/schema.py` - do not edit by hand. Regenerate with",
        "`uv run python -m cejcorpus.schema --markdown > docs/data-dictionary.md`.",
        "",
        "Status: **schema only**. No rows exist; nothing is ingested until the blocking",
        "governance items (#32-#36, #83) clear. Access tiers are those in",
        "`docs/governance/GOVERNANCE.md`.",
        "",
        "## Enumerations",
        "",
        "| Enum | Allowed values |",
        "|---|---|",
    ]
    for name, values in ENUMS.items():
        out.append(f"| `{name}` | {', '.join(f'`{v}`' for v in values)} |")
    out += ["", ("`attribution_strength` is the 1-based position of `citation_type` in the "
                 "order above (1 = strongest evidence)."), ""]
    for table in TABLES.values():
        out += [f"## `{table.name}`", "",
                (f"{table.doc} Access tier: **{table.access_tier}**. "
                 f"Key: `({', '.join(table.key)})`."), "",
                "| Column | Type | Required | Allowed values / reference | Description |",
                "|---|---|---|---|---|"]
        for c in table.columns:
            ref = (f"enum `{c.enum}`" if c.enum else f"-> `{c.fk}`" if c.fk
                   else "0 / 1" if c.sqltype == BOOL and c.check else "")
            out.append(f"| `{c.name}` | {c.sqltype} | {'yes' if not c.nullable else 'no'} "
                       f"| {ref} | {c.doc} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":  # pragma: no cover - regeneration helper
    import sys

    if "--markdown" in sys.argv:
        sys.stdout.write(data_dictionary_markdown())
    else:
        sys.stdout.write(to_sql())
