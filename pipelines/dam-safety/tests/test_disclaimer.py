"""The State of Colorado's redistribution disclaimer ships with the data (issue #92)."""
from pathlib import Path

from co_pipeline_core import disclaimer

ROOT = Path(__file__).resolve().parents[1]


def test_state_of_colorado_disclaimer_is_published():
    docs = [ROOT / "README.md", ROOT / "docs" / "data-dictionary.md", ROOT / "dataverse" / "dataset.json"]
    assert disclaimer.missing_from(docs) == [], "copy co_pipeline_core.disclaimer.as_markdown() verbatim"
