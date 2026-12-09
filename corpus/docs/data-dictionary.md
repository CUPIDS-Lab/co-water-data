# cejcorpus data dictionary

Generated from `src/cejcorpus/schema.py` - do not edit by hand. Regenerate with
`uv run python -m cejcorpus.schema --markdown > docs/data-dictionary.md`.

Status: **schema only**. No rows exist; nothing is ingested until the blocking
governance items (#32-#36, #83) clear. Access tiers are those in
`docs/governance/GOVERNANCE.md`.

## Enumerations

| Enum | Allowed values |
|---|---|
| `citation_type` | `direct_link_data`, `embedded_viz`, `named_attribution`, `agency_mention_ambiguous`, `foia_records`, `secondary_citation` |
| `coverage_tier` | `dedicated-beat`, `occasional`, `one-off` |
| `affiliation_type` | `staff`, `freelance`, `student`, `newsletter`, `fellow`, `national`, `wire` |
| `genre` | `news`, `investigation`, `column-opinion`, `explainer`, `newsletter`, `multimedia`, `data-viz` |
| `data_origin` | `published_portal`, `primary_records`, `unclear` |
| `detection_method` | `url_match`, `llm`, `human` |
| `verification_status` | `auto`, `auto_promoted`, `human_confirmed`, `adjudicated` |
| `disambiguation_status` | `confirmed`, `probable`, `unresolved` |
| `byline_type` | `person`, `staff`, `wire` |
| `round` | `training`, `calibration`, `live`, `adjudication` |

`attribution_strength` is the 1-based position of `citation_type` in the order above (1 = strongest evidence).

## `outlets`

News outlets in the sampling frame (methodology 2.1). Access tier: **public**. Key: `(outlet_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `outlet_id` | TEXT | yes |  | Stable surrogate key. |
| `name` | TEXT | yes |  | Outlet name. |
| `type` | TEXT | no |  | Tier from methodology 2.1 (legacy daily, nonprofit/digital, ...). |
| `hq_city` | TEXT | no |  | Headquarters city. |
| `ownership` | TEXT | no |  | Owner or ownership model. |
| `founded` | TEXT | no |  | Founding date (ISO-8601, partial allowed). |
| `defunct` | INTEGER | no | 0 / 1 | 1 if the outlet has closed. |
| `last_pub_date` | TEXT | no |  | Last publication date if defunct. |
| `sitemap_url` | TEXT | no |  | Sitemap URL. |
| `rss_url` | TEXT | no |  | RSS URL. |
| `author_archive_pattern` | TEXT | no |  | Author-archive URL pattern (register M2). |
| `paywall_status` | TEXT | no |  | none / metered / hard / unknown. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `journalists`

People (and org bylines) in the frame. Professional information only (methodology 6.2). Identity linked to article text is the sensitive tier. Access tier: **sensitive**. Key: `(journalist_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `journalist_id` | TEXT | yes |  | Stable internal ID; never merged on name alone. |
| `full_name` | TEXT | no |  | Byline name as published. |
| `name_variants` | TEXT | no |  | JSON array of byline variants. |
| `affiliation_type` | TEXT | no | enum `affiliation_type` | Employment relationship. |
| `coverage_tier` | TEXT | no | enum `coverage_tier` | Beat-test tier (methodology 1.1). |
| `co_resident` | INTEGER | no | 0 / 1 | 1 if Colorado-based. |
| `is_org_byline` | INTEGER | no | 0 / 1 | 1 for staff/wire bylines (excluded from person-level analysis). |
| `disambiguation_status` | TEXT | no | enum `disambiguation_status` | Identity resolution confidence. |
| `notes` | TEXT | no |  | Coder notes (professional facts only). |
| `created_by` | TEXT | no |  | Coder or process that created the row. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `affiliations`

Journalist-outlet affiliation history. Access tier: **sensitive**. Key: `(affiliation_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `affiliation_id` | TEXT | yes |  | Surrogate key. |
| `journalist_id` | TEXT | yes | -> `journalists.journalist_id` | Journalist. |
| `outlet_id` | TEXT | yes | -> `outlets.outlet_id` | Outlet. |
| `start_date` | TEXT | no |  | Start (ISO-8601). |
| `end_date` | TEXT | no |  | End (ISO-8601); null if current. |
| `role` | TEXT | no |  | Role as published (reporter, editor, fellow, ...). |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `articles`

Article metadata. Text and HTML are pointers into restricted storage, never inline. Access tier: **restricted**. Key: `(article_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `article_id` | TEXT | yes |  | Stable surrogate key. |
| `outlet_id` | TEXT | no | -> `outlets.outlet_id` | Publishing outlet. |
| `headline` | TEXT | no |  | Headline. |
| `canonical_url` | TEXT | no |  | Canonical URL (`retrieve.canonical_url`). |
| `publication_date` | TEXT | no |  | Publication date (ISO-8601). |
| `section_beat` | TEXT | no |  | Section or beat label from the outlet. |
| `genre` | TEXT | no | enum `genre` | Genre (methodology 1.2). |
| `topic_tags` | TEXT | no |  | JSON array of topic tags. |
| `byline_type` | TEXT | no | enum `byline_type` | person / staff / wire. |
| `is_syndicated` | INTEGER | no | 0 / 1 | 1 for wire or syndicated reprints. |
| `is_roundup` | INTEGER | no | 0 / 1 | 1 for link roundups (excluded unless ambiguous). |
| `co_nexus` | INTEGER | no | 0 / 1 | 1 if the article has a Colorado nexus. |
| `series_id` | TEXT | no |  | Series grouping, if any. |
| `source_method` | TEXT | no |  | Retrieval method (media_cloud, gdelt, sitemap, wayback, library_export). |
| `retrieved_at` | TEXT | no |  | Retrieval timestamp (ISO-8601 UTC). |
| `raw_html_key` | TEXT | no |  | Object key of the raw HTML in R2 (restricted). |
| `text_key` | TEXT | no |  | Object key of the extracted text in R2 (restricted). |
| `links_unavailable` | INTEGER | no | 0 / 1 | 1 for library-database records without hyperlinks. |
| `needs_render` | INTEGER | no | 0 / 1 | 1 if a headless browser is needed to extract. |
| `archive_url` | TEXT | no |  | Wayback snapshot of the article. |
| `archive_timestamp` | TEXT | no |  | Snapshot timestamp (YYYYMMDDhhmmss). |
| `dedupe_hash` | TEXT | no |  | `extract.dedupe_hash` value. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `article_authors`

Article-journalist junction. Access tier: **sensitive**. Key: `(article_id, journalist_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `article_id` | TEXT | yes | -> `articles.article_id` | Article. |
| `journalist_id` | TEXT | yes | -> `journalists.journalist_id` | Journalist. |
| `byline_order` | INTEGER | no |  | 1-based position in the byline. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `data_sources`

The 56-source catalog, loaded read-only from the newest dated vintage of docs/planning/colorado_environmental_data_sources.<date>.json. Access tier: **public**. Key: `(source_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `source_id` | TEXT | yes |  | Catalog `id`. |
| `name` | TEXT | yes |  | Catalog `name`. |
| `theme` | TEXT | no |  | JSON array of catalog `themes`. |
| `provenance_tier` | TEXT | no |  | Catalog `tier` (federal / state / local-regional). |
| `agency` | TEXT | no |  | Catalog `agency`. |
| `landing_url` | TEXT | no |  | Catalog `links.landing_page`. |
| `doc_url` | TEXT | no |  | Catalog `links.documentation`. |
| `match_hosts` | TEXT | no |  | JSON array of host[/path] rules (`dictionary`). |
| `match_keywords` | TEXT | no |  | JSON array of prose aliases (register M6). |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `citations`

Article x data-source citations: the heart of the database. Access tier: **restricted**. Key: `(citation_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `citation_id` | TEXT | yes |  | Surrogate key. |
| `article_id` | TEXT | yes | -> `articles.article_id` | Citing article. |
| `source_id` | TEXT | yes | -> `data_sources.source_id` | Cited catalog source (closed set). |
| `citation_type` | TEXT | yes | enum `citation_type` | Typology from methodology 1.4. |
| `attribution_strength` | INTEGER | no | 0 / 1 | 1 (strongest) to 6; position of citation_type. |
| `data_origin` | TEXT | no | enum `data_origin` | Where the data came from. |
| `is_secondary` | INTEGER | no | 0 / 1 | 1 if cited via another outlet. |
| `evidence_quote` | TEXT | no |  | Verbatim supporting span (short excerpt) or the matched URL. |
| `detection_method` | TEXT | yes | enum `detection_method` | How the citation was found. |
| `confidence` | REAL | no |  | Detector confidence, 0-1. |
| `verification_status` | TEXT | yes | enum `verification_status` | auto = candidate; auto_promoted = detector validated above threshold (#35); human_confirmed; adjudicated. |
| `coder_id` | TEXT | no |  | Human coder, if any. |
| `cited_url` | TEXT | no |  | The cited URL, if linked. |
| `cited_url_archive` | TEXT | no |  | Wayback snapshot of the cited URL. |
| `cited_url_archive_ts` | TEXT | no |  | Snapshot timestamp (YYYYMMDDhhmmss). |
| `model` | TEXT | no |  | LLM model name/version for detection_method = llm. |
| `prompt_version` | TEXT | no |  | Prompt template version for detection_method = llm. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `coding`

Human coding: gold standard and double-coding (architecture 8). Access tier: **restricted**. Key: `(coding_id)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `coding_id` | TEXT | yes |  | Surrogate key. |
| `article_id` | TEXT | yes | -> `articles.article_id` | Coded article. |
| `source_id` | TEXT | no | -> `data_sources.source_id` | Catalog source the judgment is about; null = the coder found no catalog source cited in the article. |
| `coder_id` | TEXT | yes |  | Pseudonymous coder ID (not a name). |
| `citation_type` | TEXT | no | enum `citation_type` | Coded type; null means 'no citation of this source'. |
| `round` | TEXT | yes | enum `round` | Coding round (codebook Part D). |
| `is_gold` | INTEGER | no | 0 / 1 | 1 if this row is the adjudicated gold-standard label. |
| `codebook_version` | TEXT | no |  | Codebook version the coder used. |
| `notes` | TEXT | no |  | Rationale (no personal data). |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |

## `provenance`

Per-extract provenance sidecar keyed on (article_id, retrieval_run) (architecture 10). Access tier: **restricted**. Key: `(article_id, retrieval_run)`.

| Column | Type | Required | Allowed values / reference | Description |
|---|---|---|---|---|
| `article_id` | TEXT | yes | -> `articles.article_id` | Article. |
| `retrieval_run` | TEXT | yes |  | Run that fetched this extract. |
| `source_method` | TEXT | no |  | Retrieval method. |
| `tool` | TEXT | no |  | Tool that produced the extract. |
| `tool_version` | TEXT | no |  | Tool version. |
| `fetched_at` | TEXT | no |  | Fetch timestamp (ISO-8601 UTC). |
| `content_sha256` | TEXT | no |  | SHA-256 of the raw bytes. |
| `run_id` | TEXT | yes |  | Run that created or last edited the row (`config.new_run_id()`). |
