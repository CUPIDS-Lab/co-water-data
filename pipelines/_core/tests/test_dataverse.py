"""Dataverse deposits version one dataset (one DOI) instead of creating a new one (#200),
with the reader-first layout, the generated README and LICENSE, and no tabular ingest (#79),
and the code that built the version under code/ (#234).

Offline: a fake Native API (tests/fake_dataverse.py) stands in for Dataverse, for the
Python kit through a fake session and for the curl twin through a fake ``curl`` on PATH.
Each test pipeline sits in its own small git repository (LICENSE, pipelines/_core,
pipelines/pipe), because the README records the commit and code/ is what git tracks.
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fake_dataverse import FakeDataverse, FakeSession, install_fake_curl, new_state

from co_pipeline_core import dataverse as dv
from co_pipeline_core import deposit_code as dc
from co_pipeline_core import deposit_readme as dr
from co_pipeline_core import disclaimer

CORE = Path(__file__).resolve().parents[1]
PIPELINES = CORE.parent
SHELL_LIB = CORE / "scripts" / "dataverse-deposit.sh"
URL = "https://dataverse.example.org"


def _field(name, value, multiple=False, cls="primitive"):
    return {"typeName": name, "typeClass": cls, "multiple": multiple, "value": value}


def _manifest(*descriptions):
    descs = [{"dsDescriptionValue": _field("dsDescriptionValue", d)} for d in descriptions]
    return {"datasetVersion": {
        "license": {"name": "CC BY 4.0", "uri": "http://creativecommons.org/licenses/by/4.0/"},
        "metadataBlocks": {"citation": {"fields": [
            _field("title", "Test Pipeline"),
            _field("author", [{"authorName": _field("authorName", "Lab, Test")}], True, "compound"),
            _field("datasetContact", [{"datasetContactName": _field("datasetContactName", "Lab")}],
                   True, "compound"),
            _field("dsDescription", descs, True, "compound"),
            _field("subject", ["Earth and Environmental Sciences"], True, "controlledVocabulary"),
        ]}}}}


MANIFEST = _manifest("Daily flows at one test gage.")
README_CONFIG = {
    "main_table": "data/flows.csv",
    "commands": ["uv run python -m pkg.pipeline --mode live --fresh"],
    "key": "No API key is needed.",
    "public_domain_sources": ["U.S. Geological Survey (USGS)"],
    "license_notes": [],
    "files": {"documentation/reference-tables/sites.csv": "The gages."},
}
KIT_SCRIPT = (
    "#!/usr/bin/env bash\nset -euo pipefail\n"
    'DV_KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
    "DV_EXCLUDE=(hourly)\n"
    f'source "{SHELL_LIB}"\ndv_main "$@"\n')
GENERATED = {"README.md", "LICENSE-data.md"}
COLLECTED = {
    "data/flows.csv", "data/provenance.csv", "data/snapshots/flows_2026-01-01.csv",
    "documentation/data-dictionary.md", "documentation/reference-tables/sites.csv",
    "quality/summary-latest.md",  # its dated copies stay out: summary-latest.md is there
    "quality/raw-profile.md", "quality/fetch_errors.json",  # newest dated copy, stable name
}
#: code/: what git tracks in pipelines/pipe and pipelines/_core, side by side, plus LICENSE.
#: Not: .gitignore, __pycache__, persistent-id.txt, data/processed, the excluded hourly/.
CODE_KEYS = {
    "code/LICENSE",
    "code/_core/README.md", "code/_core/pyproject.toml", "code/_core/uv.lock",
    "code/_core/src/co_pipeline_core/__init__.py", "code/_core/tests/test_core.py",
    "code/pipe/README.md", "code/pipe/AGENTS.md", "code/pipe/pyproject.toml", "code/pipe/uv.lock",
    "code/pipe/src/pkg/__init__.py", "code/pipe/notebooks/pipeline.ipynb",
    "code/pipe/tests/test_pkg.py", "code/pipe/tests/fixtures/sample.csv",
    "code/pipe/docs/data-dictionary.md", "code/pipe/data/lookups/sites.csv",
    "code/pipe/dataverse/dataset.json", "code/pipe/dataverse/deposit-readme.json",
    "code/pipe/dataverse/deposit-dataverse.sh",
}
COLLECTED |= CODE_KEYS
EXPECTED_KEYS = COLLECTED | GENERATED


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), "-c", "user.name=Test",
                          "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                          *args], check=True, capture_output=True, text=True)
    return out.stdout.strip()


def commit(root: Path) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "test")
    return git(root, "rev-parse", "HEAD")


def make_pipeline(base: Path, manifest: dict = MANIFEST, config: dict = README_CONFIG) -> dv.Kit:
    """A minimal repository at ``base``: LICENSE, the shared library in pipelines/_core, and
    a pipeline in pipelines/pipe with data, code, docs, lookups, audit outputs, and an
    empty pid file. Returns the pipeline's kit."""
    root = base / "pipelines" / "pipe"
    core = {
        "LICENSE": "MIT License\n\nCopyright (c) 2026 Test Lab\n",
        "pipelines/_core/README.md": "# core\n",
        "pipelines/_core/pyproject.toml": "[project]\nname = 'core'\n",
        "pipelines/_core/uv.lock": "version = 1\n",
        "pipelines/_core/.gitignore": ".venv/\n",
        "pipelines/_core/src/co_pipeline_core/__init__.py": '"""core"""\n',
        "pipelines/_core/tests/test_core.py": "def test_core():\n    pass\n",
    }
    for rel, text in core.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)
    (root / "dataverse").mkdir(parents=True)
    (root / "dataverse" / "dataset.json").write_text(json.dumps(manifest))
    (root / "dataverse" / dr.CONFIG_FILE).write_text(json.dumps(config))
    (root / "dataverse" / "persistent-id.txt").write_text(dv.PID_FILE_HEADER + "persistentId:\nserver:\n")
    (root / "dataverse" / "deposit-dataverse.sh").write_text(KIT_SCRIPT)
    files = {
        ".gitignore": "data/processed/*\ndata/audit/*\n!.gitkeep\n",
        "data/processed/flows.csv": 'date,cfs,note\n2026-01-01,1,"two\nlines"\n2026-01-02,2,x\n',
        "data/processed/provenance.csv": "url\nx\n",
        "data/processed/.gitkeep": "",
        "data/processed/snapshots/flows_2026-01-01.csv": "date,cfs\n2026-01-01,1\n",
        "data/processed/hourly/wy2026.csv": "x\n",            # excluded by the kit
        "src/pkg/__init__.py": '"""pkg"""\n',                 # code: code/pipe/src/...
        "src/pkg/__pycache__/x.pyc": "junk",                  # build junk: never deposited
        "scripts/hourly/build.py": "x = 1\n",                 # under the kit's exclude
        "notebooks/pipeline.ipynb": "{}",
        "tests/test_pkg.py": "def test_pkg():\n    pass\n",
        "tests/fixtures/sample.csv": "a,b\n1,2\n",           # a code CSV: not ingested
        "pyproject.toml": "[project]\nname = 'pkg'\n",
        "uv.lock": "version = 1\n",
        "docs/data-dictionary.md": "# dd\n",
        "data/lookups/sites.csv": "site\n1\n",
        "data/audit/summary-latest.md": "# summary\n",
        "data/audit/summary-20261201T000000Z.md": "older run\n",   # an older run: left out
        "data/audit/summary-20261209T000000Z.md": "this run\n",
        "data/audit/raw-profile-2026-12-09.md": "raw\n",
        "data/audit/fetch_errors.json": "[]\n",
        "data/audit/plot.png": "png",                         # not md/csv/json: left out
        "data/audit/scratch/notes.md": "x\n",                 # a sub-folder: left out
        "README.md": "# readme\n",                            # the pipeline's README: in code/
        "AGENTS.md": "# agents\n",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    # over the 5 MiB guard: left out of quality/ and named
    (root / "data/audit/big.csv").write_bytes(b"x" * (dv.QUALITY_MAX_BYTES + 1))
    git(base, "init", "-q")
    commit(base)
    return dv.Kit(kit_dir=root / "dataverse", exclude=("hourly",))


def env(**extra):
    return {"DATAVERSE_URL": URL, "DATAVERSE_API_TOKEN": "test-token", **extra}


def run_py(kit, fake, *argv, **extra_env):
    return dv.main(kit, list(argv), env=env(**extra_env), session=FakeSession(fake))


def creates(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].startswith("/api/dataverses/")]


def publishes(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/actions/:publish")]


def by_key(fake, pid):
    out = {}
    for f in fake.latest(pid)["files"]:
        name = f["dataFile"].get("originalFileName") or f["label"]
        out["/".join(p for p in (f.get("directoryLabel", ""), name) if p)] = f
    return out


def test_first_deposit_creates_one_draft_and_records_its_pid(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == 0
    assert len(creates(fake)) == 1 and len(fake.state["datasets"]) == 1
    pid, server = dv.read_pid_file(kit.pid_file)
    assert pid in fake.state["datasets"] and server == URL
    assert fake.latest(pid)["versionState"] == "DRAFT"
    assert fake.keys(pid) == EXPECTED_KEYS
    assert publishes(fake) == []


def test_the_dataset_holds_data_documentation_and_code_in_the_reader_layout(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == 0
    pid, _ = dv.read_pid_file(kit.pid_file)
    files = by_key(fake, pid)
    # code only under code/, never at the old paths (src/, notebooks/)
    assert not any(k.startswith(("src/", "notebooks/")) for k in files)
    assert {k for k in files if k.endswith(".py")} <= CODE_KEYS
    for key, f in files.items():
        expected = ("Data" if key.startswith("data/") else "Code" if key.startswith("code/")
                    else "Documentation")
        assert f["categories"] == [expected], key
    assert "directoryLabel" not in files["README.md"] and "directoryLabel" not in files["LICENSE-data.md"]
    labels = {f["directoryLabel"] for k, f in files.items() if k not in GENERATED}
    assert {lb for lb in labels if not lb.startswith("code")} == {
        "data", "data/snapshots", "documentation", "documentation/reference-tables", "quality"}
    assert {"code", "code/pipe", "code/pipe/src/pkg", "code/pipe/tests/fixtures", "code/_core",
            "code/_core/src/co_pipeline_core"} <= labels


def test_every_upload_turns_tabular_ingest_off(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    pid, _ = dv.read_pid_file(kit.pid_file)
    (kit.root / "data/processed/flows.csv").write_text("date,cfs\n2026-03-01,3\n")
    assert run_py(kit, fake) == 0
    uploads = fake.state["uploads"]
    assert {u["route"] for u in uploads} == {"add", "replace"}
    assert all(u["tabIngest"] is False for u in uploads)
    assert not any(f["label"].endswith(".tab") for f in fake.latest(pid)["files"])
    assert "code/pipe/tests/fixtures/sample.csv" in fake.keys(pid)   # a code CSV stays a CSV


def test_next_deposit_adds_a_version_to_the_same_dataset(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == 0
    pid, _ = dv.read_pid_file(kit.pid_file)
    fake.publish(pid)  # the maintainer reviews and publishes v1.0 by hand
    before = {k: f["dataFile"]["id"] for k, f in by_key(fake, pid).items()}

    (kit.root / "data/processed/flows.csv").write_text("date,cfs\n2026-01-01,1\n2026-02-01,2\n")
    (kit.root / "data/processed/stations.csv").write_text("id\n1\n")
    (kit.root / "data/lookups/sites.csv").unlink()
    commit(kit.root)
    fake.state["calls"].clear()
    assert run_py(kit, fake, "--no-publish") == 0

    assert creates(fake) == [] and list(fake.state["datasets"]) == [pid]
    versions = fake.state["datasets"][pid]["versions"]
    assert [v["versionState"] for v in versions] == ["RELEASED", "DRAFT"]
    assert fake.keys(pid) == EXPECTED_KEYS - {"documentation/reference-tables/sites.csv",
                                              "code/pipe/data/lookups/sites.csv"} | {
        "data/stations.csv"}
    after = {k: f["dataFile"]["id"] for k, f in by_key(fake, pid).items()}
    for unchanged in ("documentation/data-dictionary.md", "code/_core/README.md",
                      "code/pipe/src/pkg/__init__.py"):
        assert after[unchanged] == before[unchanged]            # kept, not re-uploaded
    assert after["data/flows.csv"] != before["data/flows.csv"]  # changed: replaced
    assert after["README.md"] != before["README.md"]            # new commit and checksums
    assert ["PUT", "/api/datasets/:persistentId/editMetadata"] in fake.calls
    assert publishes(fake) == []
    assert dv.read_pid_file(kit.pid_file)[0] == pid


def test_an_old_layout_dataset_gets_its_old_paths_deleted(tmp_path):
    # A dataset deposited before #79 (code/, data/processed/, ...) moves to the new paths in
    # its next version: a file under a new path is a different file.
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    old = dv.Kit(kit_dir=kit.kit_dir, exclude=("hourly",), upload_dirs=(
        dv.UploadDir("data/processed", "Data", "data/processed", data=True),
        dv.UploadDir("src", "Code", "code")))
    assert run_py(old, fake, "--create") == 0
    pid, _ = dv.read_pid_file(kit.pid_file)
    assert "code/pkg/__init__.py" in fake.keys(pid)
    assert run_py(kit, fake) == 0
    assert fake.keys(pid) == EXPECTED_KEYS


def test_an_unchanged_redeposit_touches_no_files(tmp_path, capsys):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    fake.state["calls"].clear()
    assert run_py(kit, fake) == 0
    writes = [c for c in fake.calls if c[0] in ("POST", "DELETE")]
    assert writes == []
    assert f"0 add, 0 replace, {len(EXPECTED_KEYS)} unchanged, 0 delete" in capsys.readouterr().out


def test_without_a_recorded_dataset_a_real_run_refuses_instead_of_creating(tmp_path, capsys):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    assert run_py(kit, fake, "--no-publish") == dv.EXIT_REFUSED
    assert fake.calls == []
    assert "--create" in capsys.readouterr().err


def test_create_is_refused_once_a_dataset_is_recorded(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    n = len(fake.calls)
    assert run_py(kit, fake, "--create") == dv.EXIT_REFUSED
    assert len(fake.calls) == n and len(fake.state["datasets"]) == 1


def test_publish_only_with_the_flag_and_never_in_ci(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    run_py(kit, fake)
    assert publishes(fake) == []
    assert run_py(kit, fake, "--publish", GITHUB_ACTIONS="true") == dv.EXIT_REFUSED
    assert publishes(fake) == []
    assert run_py(kit, fake, "--publish") == 0
    pid, _ = dv.read_pid_file(kit.pid_file)
    assert len(publishes(fake)) == 1 and fake.latest(pid)["versionState"] == "RELEASED"


def test_env_override_and_server_mismatch(tmp_path):
    kit = make_pipeline(tmp_path)
    dv.write_pid_file(kit.pid_file, "doi:10.5072/FK2/DEMO", "https://demo.dataverse.org")
    fake = FakeDataverse()
    assert run_py(kit, fake) == dv.EXIT_REFUSED and fake.calls == []
    assert dv.resolve_pid(kit, {"DATAVERSE_PERSISTENT_ID": "doi:X"}, URL) == "doi:X"


def test_dry_run_reports_the_path_and_makes_no_calls(tmp_path, capsys):
    kit = make_pipeline(tmp_path)

    class NoNetwork:
        def request(self, *a, **k):
            raise AssertionError("dry run must not call the API")

    dry = {"DRY_RUN": "1", "DATAVERSE_URL": URL}
    assert dv.main(kit, ["--no-publish"], env=dry, session=NoNetwork()) == 0
    out = capsys.readouterr().out
    assert "path = CREATE" in out and "? [Documentation] README.md" in out
    dv.write_pid_file(kit.pid_file, "doi:10.5072/FK2/ABC", URL)
    assert dv.main(kit, ["--publish"], env=dry, session=NoNetwork()) == 0
    out = capsys.readouterr().out
    assert "Path: NEW VERSION of doi:10.5072/FK2/ABC" in out and "Publishing" not in out


def test_refuses_to_deposit_a_version_without_data(tmp_path):
    kit = make_pipeline(tmp_path)
    shutil.rmtree(kit.root / "data/processed")
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == dv.EXIT_REFUSED and fake.calls == []


def test_collect_files_keeps_subfolders_excludes_and_rejects_name_collisions(tmp_path):
    kit = make_pipeline(tmp_path)
    notes = []
    assert {f.key for f in dv.collect_files(kit, notes=notes)} == COLLECTED
    assert notes == [f"left out of quality/ (over 5 MiB, {dv.QUALITY_MAX_BYTES + 1:,} bytes): big.csv"]
    assert all(f.restrict == (f.category == "Data")
               for f in dv.collect_files(kit, restrict_data=True))
    everything = dv.Kit(kit_dir=kit.kit_dir)  # without the kit's exclude
    assert {f.key for f in dv.collect_files(everything)} == COLLECTED | {
        "data/hourly/wy2026.csv", "code/pipe/scripts/hourly/build.py"}
    assert {f.key for f in dv.collect_files(kit, code=False)} == COLLECTED - CODE_KEYS
    (kit.root / "docs/reference-tables").mkdir()
    (kit.root / "docs/reference-tables/sites.csv").write_text("clash with the lookup\n")
    with pytest.raises(ValueError, match="documentation/reference-tables/sites.csv"):
        dv.collect_files(kit)


def test_code_is_what_git_tracks_in_the_pipeline_and_core(tmp_path):
    kit = make_pipeline(tmp_path)
    (kit.root / "src/pkg/untracked.py").write_text("x = 1\n")   # not committed: not code
    files = dc.code_files(kit.root, exclude=kit.exclude)
    assert {f.key for f in files} == CODE_KEYS
    by = {f.key: f for f in files}
    assert by["code/LICENSE"].path == tmp_path / "LICENSE"
    assert by["code/_core/README.md"].directory_label == "code/_core"
    assert by["code/pipe/src/pkg/__init__.py"].path == kit.root / "src/pkg/__init__.py"
    # a tracked file deleted in the working copy is left out (the README lists the change)
    (kit.root / "AGENTS.md").unlink()
    assert "code/pipe/AGENTS.md" not in {f.key for f in dc.code_files(kit.root)}
    assert dc.license_name([("code/LICENSE", tmp_path / "LICENSE")]) == "MIT License"


def test_code_leaves_out_a_tracked_file_over_the_cap_and_names_it(tmp_path):
    kit = make_pipeline(tmp_path)
    (kit.root / "tests/fixtures/huge.json").write_bytes(b"x" * (dc.CODE_MAX_BYTES + 1))
    commit(kit.root)
    notes = []
    keys = {f.key for f in dv.collect_files(kit, notes=notes)}
    assert "code/pipe/tests/fixtures/huge.json" not in keys and CODE_KEYS <= keys
    assert (f"left out of code/ (over 5 MiB, {dc.CODE_MAX_BYTES + 1:,} bytes): "
            "pipe/tests/fixtures/huge.json") in notes


def test_code_extra_adds_files_other_pipelines_hold(tmp_path):
    config = {**README_CONFIG, "code_extra": ["ref/data/lookups", "other/sites.csv"]}
    kit = make_pipeline(tmp_path, config=config)
    pipelines = tmp_path / "pipelines"
    for rel in ("ref/data/lookups/county.csv", "ref/data/lookups/manifest.csv",
                "ref/src/ref/__init__.py", "other/sites.csv", "other/README.md"):
        (pipelines / rel).parent.mkdir(parents=True, exist_ok=True)
        (pipelines / rel).write_text("x\n")
    commit(kit.root)
    keys = {f.key for f in dv.collect_files(kit)}
    assert keys - COLLECTED == {"code/ref/data/lookups/county.csv",
                                "code/ref/data/lookups/manifest.csv", "code/other/sites.csv"}
    text, _ = generated(tmp_path / "gen", kit)
    assert "| `code/ref/` | Files from the project's `pipelines/ref/` that the code reads (2 files). |" \
        in text["README.md"]
    # an uncommitted change there makes the deposit dirty too, like the pipeline's own code
    (pipelines / "ref/data/lookups/county.csv").write_text("changed\n")
    assert dr.git_state(kit.root, {}, dc.code_extra(kit.kit_dir)).dirty == [
        "pipelines/ref/data/lookups/county.csv"]
    (kit.kit_dir / dr.CONFIG_FILE).write_text(json.dumps({**config, "code_extra": ["nowhere"]}))
    with pytest.raises(ValueError, match="nowhere"):
        dv.collect_files(kit)


def test_outside_a_git_checkout_a_real_deposit_is_refused(tmp_path, capsys):
    kit = make_pipeline(tmp_path)
    shutil.rmtree(tmp_path / ".git")
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == dv.EXIT_REFUSED and fake.calls == []
    assert "not in a git checkout" in capsys.readouterr().err
    assert dv.main(kit, [], env={"DRY_RUN": "1", "DATAVERSE_URL": URL}) == 0
    out = capsys.readouterr().out
    assert "the dry run lists no code/ files" in out and "code/" not in out.split("Target:")[1]


def test_quality_keeps_the_newest_copy_of_each_per_run_file(tmp_path):
    base = tmp_path / "audit"
    base.mkdir()
    for name in ("coverage-20261101T000000Z.md", "coverage-20261209T120000Z.md",
                 "summary-2026-11-01.md", "summary-2026-12-09.md", "summary-latest.md",
                 "reconcile.json", "screened_out.csv", "chart.svg", ".gitkeep"):
        (base / name).write_text("x\n")
    # The newest per-run copy goes under its stable name; summary's dated copies stay out
    # because summary-latest.md is already there.
    assert [(p.name, n) for p, n in dv.quality_files(base)] == [
        ("coverage-20261209T120000Z.md", "coverage.md"), ("reconcile.json", "reconcile.json"),
        ("screened_out.csv", "screened_out.csv"), ("summary-latest.md", "summary-latest.md")]


def test_quality_per_run_file_keeps_its_name_across_versions(tmp_path):
    """Two monthly runs write differently dated coverage files: both deposits use the same
    key, so the second run replaces quality/coverage.md instead of delete + add."""
    kit = make_pipeline(tmp_path)
    audit = kit.root / "data/audit"
    audit.mkdir(parents=True, exist_ok=True)
    (audit / "coverage-20261101T000000Z.md").write_text("november\n")
    first = {f.key for f in dv.collect_files(kit)}
    (audit / "coverage-20261101T000000Z.md").unlink()
    (audit / "coverage-20261201T000000Z.md").write_text("december\n")
    second = {f.key: f for f in dv.collect_files(kit)}
    assert "quality/coverage.md" in first and "quality/coverage.md" in second
    assert second["quality/coverage.md"].path.name == "coverage-20261201T000000Z.md"
    assert not any(k.startswith("quality/") and "2026" in k for k in second)


def test_validate_manifest_names_missing_fields():
    broken = json.loads(json.dumps(MANIFEST))
    broken["datasetVersion"]["metadataBlocks"]["citation"]["fields"].pop()
    with pytest.raises(ValueError, match="subject"):
        dv.validate_manifest(json.dumps(broken))


def test_writes_wait_out_dataset_locks(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    pid, _ = dv.read_pid_file(kit.pid_file)
    fake.state["locks"][pid] = 2
    slept = []
    api = dv.NativeApi(URL, "t", session=FakeSession(fake), sleep=slept.append)
    dv.deposit(kit, api=api, base_url=URL, collection="c", create=False, publish=False,
               dry_run=False, env={}, out=io.StringIO())
    assert slept == [10, 10]


def test_publish_waits_for_the_background_publication(tmp_path):
    # #227: Dataverse answered the publish call with 202 WORKFLOW_IN_PROGRESS; the kit took
    # that for an error although the version was released. It now waits and confirms.
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    pid, _ = dv.read_pid_file(kit.pid_file)
    fake.state["publish_lock"] = 2
    slept = []
    api = dv.NativeApi(URL, "t", session=FakeSession(fake), sleep=slept.append)
    dv.deposit(kit, api=api, base_url=URL, collection="c", create=False, publish=True,
               dry_run=False, env={}, out=io.StringIO())
    assert slept == [10, 10] and fake.latest(pid)["versionState"] == "RELEASED"


# ── the generated README.md and LICENSE-data.md ─────────────────────────────


def generated(tmp_path, kit, **extra_env):
    files = [dr.DepositFile(f.key, f.path, f.category) for f in dv.collect_files(kit)]
    made, warnings = dr.write(kit.kit_dir, files, tmp_path / "out", dry_run=False,
                              env={**extra_env})
    return {m.key: m.path.read_text(encoding="utf-8") for m in made}, warnings


def test_readme_says_what_the_dataset_is_and_how_to_rebuild_it(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    sha = git(kit.root, "rev-parse", "HEAD")
    text, warnings = generated(tmp_path, kit)
    readme = text["README.md"]
    assert warnings == []
    assert readme.startswith("# Test Pipeline\n\nDaily flows at one test gage.\n")
    assert f"- Commit: `{sha}`" in readme and f"git checkout {sha}" in readme
    assert f"{dr.REPO_URL}/tree/{sha}/pipelines/pipe" in readme
    assert "uv sync --locked\nuv run python -m pkg.pipeline --mode live --fresh\n" in readme
    assert "No API key is needed." in readme
    assert 'pd.read_csv("data/flows.csv"' in readme and "documentation/data-dictionary.md" in readme
    flows = (kit.root / "data/processed/flows.csv").read_bytes()
    assert f"| `data/flows.csv` | 2 | `{hashlib.sha256(flows).hexdigest()}` |" in readme
    for key in EXPECTED_KEYS - CODE_KEYS:
        assert f"| `{key}` |" in readme
    assert "| `documentation/reference-tables/sites.csv` | The gages. |" in readme
    # code/ is listed by folder, with its file count, not file by file
    assert "| `code/pipe/` | The pipeline's code at this version's commit (13 files)" in readme
    assert "| `code/_core/` | The shared library the pipeline is built on (5 files). |" in readme
    assert "| `code/LICENSE` |" in readme and "code/pipe/src/pkg/__init__.py" not in readme
    code = readme.split("## The code\n")[1].split("## How to rebuild")[0]
    assert f"at commit `{sha}`" in code and "`code/pipe/`" in code and "`code/_core/`" in code
    assert "MIT License (`code/LICENSE`)" in code and "CC BY 4.0 license covers the data" in code
    rebuild = readme.split("## How to rebuild this version\n")[1]
    assert rebuild.index("cd code/pipe\nuv sync --locked --extra dev\nuv run pytest -q\n"
                         "uv run python -m pkg.pipeline --mode live --fresh\n") < rebuild.index(
                             "git clone")
    lic = text["LICENSE-data.md"]
    assert "CC BY 4.0" in lic and "- U.S. Geological Survey (USGS)" in lic
    assert not disclaimer.contains(lic)                      # no State of Colorado source
    assert f"{dr.REPO_URL}/tree/{sha}/pipelines/pipe" in lic
    assert "The code in `code/` is not covered by CC BY 4.0" in lic and "MIT License" in lic
    assert "The files in this dataset, except those in `code/`, are released under CC BY" in lic


def test_license_carries_the_state_of_colorado_disclaimer_verbatim(tmp_path):
    kit = make_pipeline(tmp_path / "pipe", _manifest("Water calls.", disclaimer.TEXT))
    text, _ = generated(tmp_path, kit)
    assert disclaimer.contains(text["LICENSE-data.md"]) and disclaimer.TERMS_URL in text["LICENSE-data.md"]
    assert not disclaimer.contains(text["README.md"])        # the README keeps to the description
    assert text["README.md"].startswith("# Test Pipeline\n\nWater calls.\n")


def test_readme_uses_the_ci_commit(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    text, _ = generated(tmp_path, kit, GITHUB_SHA="0123abc")
    assert "- Commit: `0123abc`" in text["README.md"]


def test_a_real_deposit_from_uncommitted_code_is_refused(tmp_path, capsys):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    (kit.root / "data/processed/flows.csv").write_text("date,cfs\n2026-05-01,5\n")  # output
    (kit.root / "data/audit/fetch_errors.json").write_text("[1]\n")                 # output
    assert run_py(kit, fake, "--create") == 0       # outputs and persistent-id.txt don't count
    pid, _ = dv.read_pid_file(kit.pid_file)
    (kit.root / "src/pkg/__init__.py").write_text("CHANGED = True\n")
    n = len(fake.calls)
    assert run_py(kit, fake) == dv.EXIT_REFUSED and len(fake.calls) == n
    assert "src/pkg/__init__.py" in capsys.readouterr().err
    dry = {"DRY_RUN": "1", "DATAVERSE_URL": URL}
    assert dv.main(kit, [], env=dry) == 0           # a dry run only warns
    assert "WARNING: 1 uncommitted change" in capsys.readouterr().out
    assert run_py(kit, fake, DATAVERSE_ALLOW_DIRTY="1") == 0
    readme = next(f for f in fake.latest(pid)["files"] if f["label"] == "README.md")
    assert readme["dataFile"]["id"] > 0
    text, warnings = generated(tmp_path / "gen", kit, DATAVERSE_ALLOW_DIRTY="1")
    assert "**Warning:** this version was deposited from a copy of the code" in text["README.md"]
    assert "- `pipelines/pipe/src/pkg/__init__.py`" in text["README.md"] and warnings


def test_every_pipeline_kit_has_readme_inputs():
    kits = sorted(PIPELINES.glob("*/dataverse/dataset.json"))
    assert len(kits) >= 14
    for manifest in kits:
        cfg = dr.load_config(manifest.parent)
        assert cfg["main_table"].startswith("data/"), manifest
        assert all("python -m" in c or c.startswith("#") for c in cfg["commands"]), manifest
        state = dr.GitState("abc", "git", f"pipelines/{manifest.parents[1].name}")
        text = dr.render(manifest.parent, [], state)
        assert set(text) == GENERATED
        for extra in dc.code_extra(manifest.parent):   # code/ reads files that exist
            assert (PIPELINES / extra).exists(), f"{manifest}: code_extra {extra}"
        colorado = disclaimer.missing_from([manifest]) == []
        assert disclaimer.contains(text["LICENSE-data.md"]) == colorado, manifest
        assert colorado or cfg["public_domain_sources"], f"{manifest}: whose data is it?"


# ── the curl twin, against the same fake through a fake `curl` ──────────────

needs_shell = pytest.mark.skipif(shutil.which("jq") is None or shutil.which("bash") is None,
                                 reason="the curl twin needs bash and jq")


def run_sh(kit, state_path, bin_dir, *argv, **extra_env):
    script = kit.kit_dir / "deposit-dataverse.sh"
    base = {k: v for k, v in os.environ.items()
            if k not in ("GITHUB_ACTIONS", "GITHUB_SHA")}  # CI sets them
    e = {**base, **env(**extra_env), "FAKE_DV_STATE": str(state_path),
         "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(["bash", str(script), *argv], env=e, capture_output=True, text=True,
                          check=False)


def shell_fake(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps(new_state()))
    bin_dir = tmp_path / "bin"
    install_fake_curl(bin_dir)
    return state, bin_dir


@needs_shell
def test_curl_twin_creates_once_then_versions_the_same_dataset(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    state, bin_dir = shell_fake(tmp_path)

    r = run_sh(kit, state, bin_dir)
    assert r.returncode == 2 and "--create" in r.stderr
    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 0, r.stderr
    assert "left out of quality/ (over 5 MiB" in r.stderr
    fake = FakeDataverse(json.loads(state.read_text()))
    pid, server = dv.read_pid_file(kit.pid_file)
    assert list(fake.state["datasets"]) == [pid] and server == URL
    assert fake.keys(pid) == EXPECTED_KEYS
    files = by_key(fake, pid)
    assert "directoryLabel" not in files["README.md"]
    assert files["data/flows.csv"]["categories"] == ["Data"]
    assert files["quality/summary-latest.md"]["categories"] == ["Documentation"]

    fake.publish(pid)
    state.write_text(json.dumps(fake.state))
    (kit.root / "data/processed/flows.csv").write_text("date,cfs\n2026-03-01,3\n")
    (kit.root / "docs/data-dictionary.md").unlink()
    commit(kit.root)
    r = run_sh(kit, state, bin_dir, "--no-publish")
    assert r.returncode == 0, r.stderr
    # flows.csv, and README.md + LICENSE-data.md (new commit) replaced; the dictionary
    # deleted from documentation/ and from code/pipe/docs/
    assert "3 replace" in r.stdout and "2 delete" in r.stdout and f"{len(EXPECTED_KEYS) - 5} unchanged" in r.stdout
    fake = FakeDataverse(json.loads(state.read_text()))
    assert list(fake.state["datasets"]) == [pid] and len(creates(fake)) == 1
    assert [v["versionState"] for v in fake.state["datasets"][pid]["versions"]] == ["RELEASED", "DRAFT"]
    assert fake.keys(pid) == EXPECTED_KEYS - {"documentation/data-dictionary.md",
                                              "code/pipe/docs/data-dictionary.md"}
    uploads = fake.state["uploads"]
    assert {u["route"] for u in uploads} == {"add", "replace"}
    assert all(u["tabIngest"] is False for u in uploads)
    assert not any(f["label"].endswith(".tab") for f in fake.latest(pid)["files"])
    assert publishes(fake) == []

    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 2
    r = run_sh(kit, state, bin_dir, "--publish", GITHUB_ACTIONS="true")
    assert r.returncode == 2
    assert publishes(FakeDataverse(json.loads(state.read_text()))) == []


@needs_shell
def test_both_twins_deposit_the_same_files_and_byte_identical_readme_and_license(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    py_fake = FakeDataverse()
    assert run_py(kit, py_fake, "--create") == 0
    py_pid, _ = dv.read_pid_file(kit.pid_file)
    git(kit.root, "checkout", "--", "dataverse/persistent-id.txt")
    state, bin_dir = shell_fake(tmp_path)
    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 0, r.stderr
    sh_fake = FakeDataverse(json.loads(state.read_text()))
    sh_pid, _ = dv.read_pid_file(kit.pid_file)

    def md5s(fake, pid):
        return {k: f["dataFile"]["checksum"]["value"] for k, f in by_key(fake, pid).items()}

    assert md5s(py_fake, py_pid) == md5s(sh_fake, sh_pid)
    # Per-run audit files go under stable names in both twins.
    keys = set(md5s(sh_fake, sh_pid))
    assert keys == EXPECTED_KEYS                           # code/ included, by both twins
    assert "quality/raw-profile.md" in keys and "quality/summary-latest.md" in keys
    assert not any(k.startswith("quality/") and "2026" in k for k in keys)
    text, _ = generated(tmp_path, kit)
    for name in GENERATED:
        assert md5s(sh_fake, sh_pid)[name] == hashlib.md5(text[name].encode()).hexdigest()


@needs_shell
def test_curl_twin_refuses_uncommitted_code(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    state, bin_dir = shell_fake(tmp_path)
    (kit.root / "src/pkg/new_module.py").write_text("x = 1\n")
    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 2 and "src/pkg/new_module.py" in r.stderr
    assert json.loads(state.read_text())["calls"] == []
    r = run_sh(kit, state, bin_dir, "--create", DATAVERSE_ALLOW_DIRTY="1")
    assert r.returncode == 0, r.stderr


@needs_shell
def test_curl_twin_refuses_outside_a_git_checkout(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    state, bin_dir = shell_fake(tmp_path)
    shutil.rmtree(tmp_path / "pipe" / ".git")
    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 2 and "not in a git checkout" in r.stderr
    assert json.loads(state.read_text())["calls"] == []
    r = run_sh(kit, state, bin_dir, DRY_RUN="1")
    assert r.returncode == 0 and "the dry run lists no code/ files" in r.stderr
    assert "[Code]" not in r.stdout


@needs_shell
def test_curl_twin_publishes_on_the_native_api_path(tmp_path):
    # #227: both twins called actions/publish, which Dataverse answers with 404. The fake
    # routes only actions/:publish, so a wrong path fails here.
    kit = make_pipeline(tmp_path / "pipe")
    state, bin_dir = shell_fake(tmp_path)
    assert run_sh(kit, state, bin_dir, "--create").returncode == 0
    r = run_sh(kit, state, bin_dir, "--publish")
    assert r.returncode == 0, r.stderr
    fake = FakeDataverse(json.loads(state.read_text()))
    pid, _ = dv.read_pid_file(kit.pid_file)
    assert publishes(fake) == [["POST", "/api/datasets/:persistentId/actions/:publish"]]
    assert fake.latest(pid)["versionState"] == "RELEASED"


@needs_shell
def test_curl_twin_dry_run_reports_the_path_without_calls(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    state, bin_dir = shell_fake(tmp_path)
    r = run_sh(kit, state, bin_dir, "--no-publish", DRY_RUN="1")
    assert r.returncode == 0 and "path = CREATE" in r.stdout
    assert "? [Documentation] LICENSE-data.md" in r.stdout
    assert "? [Code] code/pipe/src/pkg/__init__.py" in r.stdout and "? [Code] code/LICENSE" in r.stdout
    dv.write_pid_file(kit.pid_file, "doi:10.5072/FK2/ABC", URL)
    r = run_sh(kit, state, bin_dir, DRY_RUN="1")
    assert r.returncode == 0 and "Path: NEW VERSION of doi:10.5072/FK2/ABC" in r.stdout
    assert json.loads(state.read_text())["calls"] == []
