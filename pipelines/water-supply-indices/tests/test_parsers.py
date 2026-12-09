"""Parser on trimmed real responses (2026-12-09)."""
import json

import pytest

from water_supply_indices import parsers, sources

ARTS = {a.name: a for a in sources.discover()}


def test_every_fixture_parses_to_its_select_list(fixtures_dir):
    for art in ARTS.values():
        df = parsers.parse_socrata(fixtures_dir / "socrata" / art.local_path.name,
                                   art.metadata["select"])
        assert list(df.columns) == art.metadata["select"] and len(df) > 0


def test_unselected_columns_are_rejected(tmp_path, fixtures_dir):
    rows = json.loads((fixtures_dir / "socrata" / "izbn-diak.json").read_text())
    rows[0]["plan_name"] = "A PERSON"
    (tmp_path / "x.json").write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="unselected"):
        parsers.parse_socrata(tmp_path / "x.json", ARTS["swsp_plans"].metadata["select"])


def test_no_index_sentinel_is_blanked():
    import pandas as pd

    from water_supply_indices import schema

    raw = pd.DataFrame({"swsi": ["-99.99", "-99.00", "-4.17", "1.5"],
                        "nep": ["-99.99", "50.00", "0", "75.1"],
                        "component_volume": ["-99.99", "1", "2", "3"]})
    out = schema.coerce(raw)
    assert out["swsi"].isna().tolist() == [True, True, False, False]
    assert out["nep"].isna().tolist() == [True, False, False, False]
    assert out["component_volume"].iloc[0] == -99.99      # volumes are not index columns
