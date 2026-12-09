"""The nb-00..nb-09 stubs: present, output-free, bannered, and runnable in dry-run."""
import json

import pytest

from cejcorpus import config
from cejcorpus.pipeline import STAGES


def _load(stage):
    return json.loads((config.NOTEBOOKS_DIR / f"{stage.notebook}.ipynb").read_text())


def _source(cell):
    return "".join(cell["source"])


def test_exactly_the_architecture_notebooks_exist():
    names = sorted(p.stem for p in config.NOTEBOOKS_DIR.glob("*.ipynb"))
    assert names == sorted(s.notebook for s in STAGES)
    assert [s.notebook[:5] for s in STAGES] == [f"nb-0{i}" for i in range(10)]


@pytest.mark.parametrize("stage", STAGES, ids=lambda s: s.notebook)
def test_notebook_is_output_free_and_parameterized(stage):
    nb = _load(stage)
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert all(c["outputs"] == [] and c["execution_count"] is None for c in code)
    params = [c for c in code if "parameters" in c["metadata"].get("tags", [])]
    assert len(params) == 1 and "DRY_RUN = True" in _source(params[0])


@pytest.mark.parametrize("stage", STAGES, ids=lambda s: s.notebook)
def test_notebook_carries_its_manual_touchpoint_banners(stage):
    text = "\n".join(_source(c) for c in _load(stage)["cells"])
    for kind in stage.banners:
        assert f"=== STUB:{kind} ===" in text
    for row in stage.register:
        assert f"({row}" in text or f" {row}," in text or f"register {row}" in text
    assert "#32-#36, #83" in text           # the governance note


@pytest.mark.parametrize("stage", STAGES, ids=lambda s: s.notebook)
def test_notebook_runs_in_dry_run(stage, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)              # a dry run must not write into the repo
    namespace: dict = {}
    for cell in _load(stage)["cells"]:
        if cell["cell_type"] == "code":
            exec(compile(_source(cell), f"{stage.notebook}:{cell['id']}", "exec"), namespace)  # noqa: S102
    assert namespace["DRY_RUN"] is True
    assert list(tmp_path.iterdir()) == []
