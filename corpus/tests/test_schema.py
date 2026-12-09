import sqlite3

import pandas as pd
import pandera.errors
import pytest

SCHEMA_ERRORS = (pandera.errors.SchemaError, pandera.errors.SchemaErrors)

from cejcorpus import config, schema


def test_citation_types_follow_the_methodology_order():
    assert schema.CITATION_TYPES == (
        "direct_link_data", "embedded_viz", "named_attribution",
        "agency_mention_ambiguous", "foia_records", "secondary_citation")
    assert schema.ATTRIBUTION_STRENGTH["direct_link_data"] == 1
    assert schema.ATTRIBUTION_STRENGTH["secondary_citation"] == 6
    assert schema.COVERAGE_TIERS == ("dedicated-beat", "occasional", "one-off")


def test_every_table_has_an_access_tier_a_key_and_run_id():
    for table in schema.TABLES.values():
        assert table.access_tier in schema.ACCESS_TIERS
        assert table.key, table.name
        assert "run_id" in table.column_names()
        for col in table.columns:
            assert col.enum is None or col.enum in schema.ENUMS


def test_people_tables_are_sensitive_tier():
    for name in ("journalists", "affiliations", "article_authors"):
        assert schema.TABLES[name].access_tier == "sensitive"


def test_no_table_stores_article_text_inline():
    banned = {"text", "body", "full_text", "article_text", "html", "raw_html", "content"}
    for table in schema.TABLES.values():
        assert not banned & set(table.column_names()), table.name


def test_committed_schema_sql_matches_the_module():
    assert (config.PROJECT_DIR / "schema.sql").read_text() == schema.to_sql()


def test_committed_data_dictionary_matches_the_module():
    path = config.PROJECT_DIR / "docs" / "data-dictionary.md"
    assert path.read_text() == schema.data_dictionary_markdown()


def test_ensure_is_idempotent_and_enforces_enums(db):
    schema.ensure(db)
    db.execute("INSERT INTO data_sources (source_id, name, run_id) VALUES ('s', 'S', 'r')")
    db.execute("INSERT INTO articles (article_id, run_id) VALUES ('a', 'r')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO citations (citation_id, article_id, source_id, citation_type,"
                   " detection_method, verification_status, run_id) VALUES"
                   " ('c', 'a', 's', 'vibes', 'human', 'auto', 'r')")
    with pytest.raises(sqlite3.IntegrityError):            # foreign key
        db.execute("INSERT INTO citations (citation_id, article_id, source_id, citation_type,"
                   " detection_method, verification_status, run_id) VALUES"
                   " ('c', 'missing', 's', 'foia_records', 'human', 'auto', 'r')")


def _citation(**kw):
    row = {"citation_id": "c1", "article_id": "a1", "source_id": "s1",
           "citation_type": "named_attribution", "detection_method": "llm",
           "verification_status": "auto", "confidence": 0.7, "run_id": "r"}
    row.update(kw)
    return pd.DataFrame([row])


def test_pandera_citations_contract():
    schema.Citations.validate(_citation())
    with pytest.raises(SCHEMA_ERRORS):
        schema.Citations.validate(_citation(citation_type="vibes"))
    with pytest.raises(SCHEMA_ERRORS):
        schema.Citations.validate(_citation(confidence=1.5))
    with pytest.raises(SCHEMA_ERRORS):
        schema.Citations.validate(_citation(unexpected="x"))
