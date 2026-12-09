"""The codebook (#34) covers every enum value with definitions and >= 2 examples, and its
version matches the package. Structural checks only; meaning is reviewed by people."""
import json
import re

import pytest

from cejcorpus import config, frame, schema

CODEBOOK = (config.PROJECT_DIR / "docs" / "codebook.md").read_text()


def _section(value: str) -> str:
    m = re.search(rf"^### `{re.escape(value)}`.*?(?=^### |^## |\Z)", CODEBOOK, re.DOTALL | re.MULTILINE)
    assert m, f"no section for {value}"
    return m.group(0)


def test_version_matches_the_package():
    assert f"**Version:** {schema.CODEBOOK_VERSION}" in CODEBOOK


@pytest.mark.parametrize("value", schema.CITATION_TYPES + schema.COVERAGE_TIERS)
def test_every_value_has_definition_criteria_and_two_examples(value):
    sec = _section(value)
    for part in ("**Definition.**", "**Include when**", "**Exclude when**"):
        assert part in sec, (value, part)
    assert len(re.findall(r"^\*\*Example \d", sec, re.MULTILINE)) >= 2, value


def test_examples_name_only_catalog_sources():
    catalog = json.loads(config.CATALOG_PATH.read_text())
    catalog_ids = {s["id"] for s in catalog["sources"]}
    cited = set(re.findall(r"`((?:water|fire|wind|minerals|pollution|landuse)-[a-z0-9-]+)`",
                           CODEBOOK))
    assert cited and cited <= catalog_ids, cited - catalog_ids


@pytest.mark.parametrize("dates,tier", [
    ([], None),
    (["2019-03-01"], "one-off"),
    (["2016-01-10", "2022-06-01"], "occasional"),
    (["2018-01-15", "2018-09-01", "2019-12-20"], "dedicated-beat"),
    (["2018-01-15", "2019-06-01", "2020-01-15"], "occasional"),      # third on the 24-month anniversary
    (["2018-01-15", "2019-06-01", "2020-01-14"], "dedicated-beat"),  # one day inside
    (["2014-05-01", "2017-01-01", "2021-03-01", "2021-08-01", "2022-02-01"], "dedicated-beat"),
])
def test_coverage_tier_rule(dates, tier):
    assert frame.coverage_tier(dates) == tier
