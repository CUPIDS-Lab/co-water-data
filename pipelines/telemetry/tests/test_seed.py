"""The committed series seed: built by rule, checksummed, and no series in two pipelines."""
import json

import pandas as pd
from co_pipeline_core.provenance import sha256_file

from dwr_telemetry import config, seed


def test_scope_rules(fixtures_dir):
    rows = json.loads((fixtures_dir / "datatypes.json").read_text())["ResultList"]
    out = seed.build_from_inventory(pd.DataFrame(rows)).set_index(["abbrev", "parameter"])["scope"]
    assert out[("ADATUNCO", "DISCHRG")] == "out:rise"                  # USBR station
    assert out[("0203358B", "STORAGE")] == "out:reservoir-storage"
    assert out[("RIODELCO", "DISCHRG")] == "out:streamflow"
    assert out[("RIODELCO", "WATTEMP")] == "in"                        # same gage, new parameter
    assert out[("CCBCCRCO", seed.NO_PARAMETER)] == "out:blank-parameter"
    assert out[("0100569A", "DISCHRG")] == "in"                        # a diversion, not a gage
    assert out[("0106615A", "WLEVEL")] == "in"


def test_parameter_codes_are_normalized():
    s = seed.normalize_parameter(pd.Series(["STORAGE ", "", None, "GAGE_HT"]))
    assert list(s) == ["STORAGE", seed.NO_PARAMETER, seed.NO_PARAMETER, "GAGE_HT"]


def test_committed_seed_matches_its_manifest():
    m = pd.read_csv(config.LOOKUPS / "manifest.csv", dtype=str).iloc[0]
    assert m["table"] == "series" and m["source_url"].startswith("https://dwr.state.co.us/")
    assert sha256_file(config.SERIES_CSV) == m["csv_sha256"], "regenerate, don't hand-edit"
    s = seed.load_series()
    assert len(s) == int(m["rows"]) and not s.duplicated(["abbrev", "parameter"]).any()
    assert set(s["scope"]) <= {"in", "out:rise", "out:reservoir-storage", "out:streamflow",
                               "out:blank-parameter"}


def test_no_in_scope_series_is_published_by_a_sibling_pipeline():
    """Fails when reservoir-storage or streamflow starts publishing a series this seed has in
    scope: rerun scripts/build_series_seed.py and log it in the decision log."""
    scoped = seed.in_scope()
    pairs = set(zip(scoped["abbrev"], scoped["parameter"]))
    for name, published in seed.sibling_series().items():
        assert not pairs & published, name
