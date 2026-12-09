"""Parser test for USBR Reclamation RISE (JSON:API)."""
from pathlib import Path

from reservoir.parsers import reclamation_rise
from reservoir.sources import Artifact


def _artifact(path: Path) -> Artifact:
    return Artifact(
        source="reclamation_rise", vintage="current", url="https://example/rise",
        local_path=path,
        metadata={"reservoir_id": "blue-mesa", "reservoir_name": "Blue Mesa Reservoir",
                  "variable": "storage_af"},
    )


def test_parses_canonical_schema(fixtures_dir):
    fx = fixtures_dir / "reclamation_rise_storage_sample.json"
    df = reclamation_rise.parse(fx, _artifact(fx))
    assert len(df) == 3
    assert df["source"].unique().tolist() == ["reclamation_rise"]
    assert set(df["variable"]) == {"storage_af"}
    assert df["concept"].unique().tolist() == ["reservoir.storage_af"]


def test_known_value(fixtures_dir):
    fx = fixtures_dir / "reclamation_rise_storage_sample.json"
    df = reclamation_rise.parse(fx, _artifact(fx))
    latest = df.sort_values("datetime").iloc[-1]
    assert latest["value"] == 561800.0
    assert latest["unit"] == "acre-ft"


def _artifact_for(path: Path, variable: str) -> Artifact:
    return Artifact(
        source="reclamation_rise", vintage="current", url="https://example/rise",
        local_path=path,
        metadata={"reservoir_id": "blue-mesa", "reservoir_name": "Blue Mesa Reservoir",
                  "variable": variable},
    )


def test_real_zero_survives_as_zero(fixtures_dir):
    """#39: RISE reports a shut-off release (or a dead pool) as ``"result": 0``.
    The parser must keep it as 0.0, not coerce it to NA (the old ``a or b`` bug)."""
    fx = fixtures_dir / "reclamation_rise_release_zeros_sample.json"
    df = reclamation_rise.parse(fx, _artifact_for(fx, "release_cfs")).sort_values("datetime")
    assert len(df) == 5
    assert df["value"].isna().sum() == 0
    assert df["value"].tolist()[:3] == [0.0, 0.0, 0.0]
    assert df["value"].tolist()[3:] == [606.551, 668.589]


def test_null_result_stays_missing(fixtures_dir):
    """#39: a ``"result": null`` is an absent reading and stays NA (never zero-filled)."""
    fx = fixtures_dir / "reclamation_rise_storage_nulls_sample.json"
    df = reclamation_rise.parse(fx, _artifact_for(fx, "storage_af")).sort_values("datetime")
    assert len(df) == 3
    assert df["value"].isna().tolist() == [True, True, False]
    assert df["value"].iloc[-1] == 584227.0


def test_zero_storage_row_is_kept(tmp_path):
    """#39: a 0.0 storage (dead pool) row keeps its value; only null becomes NA."""
    import json
    fx = tmp_path / "rise.json"
    fx.write_text(json.dumps({"data": [
        {"type": "Result", "attributes": {"dateTime": "2026-01-01T07:00:00+00:00", "result": 0.0}},
        {"type": "Result", "attributes": {"dateTime": "2026-01-02T07:00:00+00:00", "result": None}},
    ]}))
    df = reclamation_rise.parse(fx, _artifact_for(fx, "storage_af")).sort_values("datetime")
    assert df["value"].iloc[0] == 0.0
    assert df["value"].isna().tolist() == [False, True]
