"""Key validation: duplicates, nulls and empties fail loudly."""
import pandas as pd
import pytest

from dwr_reference import schema


def test_every_table_has_a_key():
    assert len(schema.ALL_TABLES) == 20
    for t in schema.ALL_TABLES:
        assert schema.key_of(t)


def test_validate_rejects_duplicates_nulls_and_empty():
    with pytest.raises(ValueError, match="duplicate"):
        schema.validate("waterdivision", pd.DataFrame({"division": [1, 1]}))
    with pytest.raises(ValueError, match="null"):
        schema.validate("waterdivision", pd.DataFrame({"division": [1, None]}))
    with pytest.raises(ValueError, match="zero rows"):
        schema.validate("waterdivision", pd.DataFrame({"division": []}))


def test_reused_code_is_keyed_by_era():
    df = pd.DataFrame({"obsCode": ["U", "U"], "startIyr": [1850, 2011]})
    assert len(schema.validate("divrecobservationcodes", df)) == 2
