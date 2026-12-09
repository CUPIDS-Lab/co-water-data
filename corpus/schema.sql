-- Generated from cejcorpus.schema.TABLES - do not edit by hand.
-- Regenerate: uv run python -m cejcorpus.schema --sql > schema.sql
-- News outlets in the sampling frame (methodology 2.1). [access tier: public]
CREATE TABLE IF NOT EXISTS outlets (
    outlet_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT,
    hq_city TEXT,
    ownership TEXT,
    founded TEXT,
    defunct INTEGER CHECK (defunct IN (0, 1)),
    last_pub_date TEXT,
    sitemap_url TEXT,
    rss_url TEXT,
    author_archive_pattern TEXT,
    paywall_status TEXT,
    run_id TEXT NOT NULL
);

-- People (and org bylines) in the frame. Professional information only (methodology 6.2). Identity linked to article text is the sensitive tier. [access tier: sensitive]
CREATE TABLE IF NOT EXISTS journalists (
    journalist_id TEXT PRIMARY KEY,
    full_name TEXT,
    name_variants TEXT,
    affiliation_type TEXT CHECK (affiliation_type IN ('staff', 'freelance', 'student', 'newsletter', 'fellow', 'national', 'wire')),
    coverage_tier TEXT CHECK (coverage_tier IN ('dedicated-beat', 'occasional', 'one-off')),
    co_resident INTEGER CHECK (co_resident IN (0, 1)),
    is_org_byline INTEGER CHECK (is_org_byline IN (0, 1)),
    disambiguation_status TEXT CHECK (disambiguation_status IN ('confirmed', 'probable', 'unresolved')),
    notes TEXT,
    created_by TEXT,
    run_id TEXT NOT NULL
);

-- Journalist-outlet affiliation history. [access tier: sensitive]
CREATE TABLE IF NOT EXISTS affiliations (
    affiliation_id TEXT PRIMARY KEY,
    journalist_id TEXT NOT NULL REFERENCES journalists(journalist_id),
    outlet_id TEXT NOT NULL REFERENCES outlets(outlet_id),
    start_date TEXT,
    end_date TEXT,
    role TEXT,
    run_id TEXT NOT NULL
);

-- Article metadata. Text and HTML are pointers into restricted storage, never inline. [access tier: restricted]
CREATE TABLE IF NOT EXISTS articles (
    article_id TEXT PRIMARY KEY,
    outlet_id TEXT REFERENCES outlets(outlet_id),
    headline TEXT,
    canonical_url TEXT,
    publication_date TEXT,
    section_beat TEXT,
    genre TEXT CHECK (genre IN ('news', 'investigation', 'column-opinion', 'explainer', 'newsletter', 'multimedia', 'data-viz')),
    topic_tags TEXT,
    byline_type TEXT CHECK (byline_type IN ('person', 'staff', 'wire')),
    is_syndicated INTEGER CHECK (is_syndicated IN (0, 1)),
    is_roundup INTEGER CHECK (is_roundup IN (0, 1)),
    co_nexus INTEGER CHECK (co_nexus IN (0, 1)),
    series_id TEXT,
    source_method TEXT,
    retrieved_at TEXT,
    raw_html_key TEXT,
    text_key TEXT,
    links_unavailable INTEGER CHECK (links_unavailable IN (0, 1)),
    needs_render INTEGER CHECK (needs_render IN (0, 1)),
    archive_url TEXT,
    archive_timestamp TEXT,
    dedupe_hash TEXT,
    run_id TEXT NOT NULL
);

-- Article-journalist junction. [access tier: sensitive]
CREATE TABLE IF NOT EXISTS article_authors (
    article_id TEXT NOT NULL REFERENCES articles(article_id),
    journalist_id TEXT NOT NULL REFERENCES journalists(journalist_id),
    byline_order INTEGER,
    run_id TEXT NOT NULL,
    PRIMARY KEY (article_id, journalist_id)
);

-- The 56-source catalog, loaded read-only from the newest dated vintage of docs/planning/colorado_environmental_data_sources.<date>.json. [access tier: public]
CREATE TABLE IF NOT EXISTS data_sources (
    source_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    theme TEXT,
    provenance_tier TEXT,
    agency TEXT,
    landing_url TEXT,
    doc_url TEXT,
    match_hosts TEXT,
    match_keywords TEXT,
    run_id TEXT NOT NULL
);

-- Article x data-source citations: the heart of the database. [access tier: restricted]
CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES articles(article_id),
    source_id TEXT NOT NULL REFERENCES data_sources(source_id),
    citation_type TEXT NOT NULL CHECK (citation_type IN ('direct_link_data', 'embedded_viz', 'named_attribution', 'agency_mention_ambiguous', 'foia_records', 'secondary_citation')),
    attribution_strength INTEGER CHECK (attribution_strength BETWEEN 1 AND 6),
    data_origin TEXT CHECK (data_origin IN ('published_portal', 'primary_records', 'unclear')),
    is_secondary INTEGER CHECK (is_secondary IN (0, 1)),
    evidence_quote TEXT,
    detection_method TEXT NOT NULL CHECK (detection_method IN ('url_match', 'llm', 'human')),
    confidence REAL CHECK (confidence BETWEEN 0 AND 1),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('auto', 'auto_promoted', 'human_confirmed', 'adjudicated')),
    coder_id TEXT,
    cited_url TEXT,
    cited_url_archive TEXT,
    cited_url_archive_ts TEXT,
    model TEXT,
    prompt_version TEXT,
    run_id TEXT NOT NULL
);

-- Human coding: gold standard and double-coding (architecture 8). [access tier: restricted]
CREATE TABLE IF NOT EXISTS coding (
    coding_id TEXT PRIMARY KEY,
    article_id TEXT NOT NULL REFERENCES articles(article_id),
    source_id TEXT REFERENCES data_sources(source_id),
    coder_id TEXT NOT NULL,
    citation_type TEXT CHECK (citation_type IN ('direct_link_data', 'embedded_viz', 'named_attribution', 'agency_mention_ambiguous', 'foia_records', 'secondary_citation')),
    round TEXT NOT NULL CHECK (round IN ('training', 'calibration', 'live', 'adjudication')),
    is_gold INTEGER CHECK (is_gold IN (0, 1)),
    codebook_version TEXT,
    notes TEXT,
    run_id TEXT NOT NULL
);

-- Per-extract provenance sidecar keyed on (article_id, retrieval_run) (architecture 10). [access tier: restricted]
CREATE TABLE IF NOT EXISTS provenance (
    article_id TEXT NOT NULL REFERENCES articles(article_id),
    retrieval_run TEXT NOT NULL,
    source_method TEXT,
    tool TEXT,
    tool_version TEXT,
    fetched_at TEXT,
    content_sha256 TEXT,
    run_id TEXT NOT NULL,
    PRIMARY KEY (article_id, retrieval_run)
);
