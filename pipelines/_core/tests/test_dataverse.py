"""Dataverse deposits version one dataset (one DOI) instead of creating a new one (#200).

Offline: a fake Native API (tests/fake_dataverse.py) stands in for Dataverse, for the
Python kit through a fake session and for the curl twin through a fake ``curl`` on PATH.
"""
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fake_dataverse import FakeDataverse, FakeSession, install_fake_curl, new_state

from co_pipeline_core import dataverse as dv

CORE = Path(__file__).resolve().parents[1]
SHELL_LIB = CORE / "scripts" / "dataverse-deposit.sh"
URL = "https://dataverse.example.org"


def _field(name, value, multiple=False, cls="primitive"):
    return {"typeName": name, "typeClass": cls, "multiple": multiple, "value": value}


MANIFEST = {"datasetVersion": {"metadataBlocks": {"citation": {"fields": [
    _field("title", "Test Pipeline"),
    _field("author", [{"authorName": _field("authorName", "Lab, Test")}], True, "compound"),
    _field("datasetContact", [{"datasetContactName": _field("datasetContactName", "Lab")}],
           True, "compound"),
    _field("dsDescription", [{"dsDescriptionValue": _field("dsDescriptionValue", "x")}],
           True, "compound"),
    _field("subject", ["Earth and Environmental Sciences"], True, "controlledVocabulary"),
]}}}}


def make_pipeline(root: Path) -> dv.Kit:
    """A minimal pipeline: data, code in a sub-package, docs, and an empty pid file."""
    (root / "dataverse").mkdir(parents=True)
    (root / "dataverse" / "dataset.json").write_text(json.dumps(MANIFEST))
    (root / "dataverse" / "persistent-id.txt").write_text(dv.PID_FILE_HEADER + "persistentId:\nserver:\n")
    files = {
        "data/processed/flows.csv": "date,cfs\n2026-01-01,1\n",
        "data/processed/provenance.csv": "url\nx\n",
        "data/processed/.gitkeep": "",
        "src/pkg/__init__.py": "",
        "src/pkg/sub/__init__.py": "",
        "src/pkg/__pycache__/x.pyc": "junk",
        "docs/DATA-DICTIONARY.md": "# dd\n",
        "README.md": "# readme\n",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return dv.Kit(kit_dir=root / "dataverse")


EXPECTED_KEYS = {"data/processed/flows.csv", "data/processed/provenance.csv",
                 "code/pkg/__init__.py", "code/pkg/sub/__init__.py",
                 "documentation/DATA-DICTIONARY.md", "documentation/README.md"}


def env(**extra):
    return {"DATAVERSE_URL": URL, "DATAVERSE_API_TOKEN": "test-token", **extra}


def run_py(kit, fake, *argv, **extra_env):
    return dv.main(kit, list(argv), env=env(**extra_env), session=FakeSession(fake))


def creates(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].startswith("/api/dataverses/")]


def publishes(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/actions/:publish")]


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


def test_next_deposit_adds_a_version_to_the_same_dataset(tmp_path):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == 0
    pid, _ = dv.read_pid_file(kit.pid_file)
    fake.publish(pid)  # the maintainer reviews and publishes v1.0 by hand
    before = {f["dataFile"].get("originalFileName") or f["label"]: f["dataFile"]["id"]
              for f in fake.latest(pid)["files"]}

    (tmp_path / "data/processed/flows.csv").write_text("date,cfs\n2026-01-01,1\n2026-02-01,2\n")
    (tmp_path / "data/processed/stations.csv").write_text("id\n1\n")
    (tmp_path / "src/pkg/sub/__init__.py").unlink()
    fake.state["calls"].clear()
    assert run_py(kit, fake, "--no-publish") == 0

    assert creates(fake) == [] and list(fake.state["datasets"]) == [pid]
    versions = fake.state["datasets"][pid]["versions"]
    assert [v["versionState"] for v in versions] == ["RELEASED", "DRAFT"]
    assert fake.keys(pid) == EXPECTED_KEYS - {"code/pkg/sub/__init__.py"} | {
        "data/processed/stations.csv"}
    after = {f["dataFile"].get("originalFileName") or f["label"]: f["dataFile"]["id"]
             for f in fake.latest(pid)["files"]}
    assert after["README.md"] == before["README.md"]          # unchanged: kept, not re-uploaded
    assert after["flows.csv"] != before["flows.csv"]          # changed: replaced
    assert ["PUT", "/api/datasets/:persistentId/editMetadata"] in fake.calls
    assert publishes(fake) == []
    assert dv.read_pid_file(kit.pid_file)[0] == pid


def test_an_unchanged_redeposit_touches_no_files(tmp_path, capsys):
    kit = make_pipeline(tmp_path)
    fake = FakeDataverse()
    run_py(kit, fake, "--create")
    fake.state["calls"].clear()
    assert run_py(kit, fake) == 0
    writes = [c for c in fake.calls if c[0] in ("POST", "DELETE")]
    assert writes == []
    assert "0 add, 0 replace, 6 unchanged, 0 delete" in capsys.readouterr().out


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
    assert "path = CREATE" in capsys.readouterr().out
    dv.write_pid_file(kit.pid_file, "doi:10.5072/FK2/ABC", URL)
    assert dv.main(kit, ["--publish"], env=dry, session=NoNetwork()) == 0
    out = capsys.readouterr().out
    assert "Path: NEW VERSION of doi:10.5072/FK2/ABC" in out and "Publishing" not in out


def test_refuses_to_deposit_a_version_without_data(tmp_path):
    kit = make_pipeline(tmp_path)
    shutil.rmtree(tmp_path / "data/processed")
    fake = FakeDataverse()
    assert run_py(kit, fake, "--create") == dv.EXIT_REFUSED and fake.calls == []


def test_collect_files_keeps_subfolders_and_rejects_name_collisions(tmp_path):
    kit = make_pipeline(tmp_path)
    assert {f.key for f in dv.collect_files(kit)} == EXPECTED_KEYS
    assert all(f.restrict == (f.category == "Data") for f in dv.collect_files(kit, restrict_data=True))
    (tmp_path / "data/processed/hourly").mkdir()
    (tmp_path / "data/processed/hourly/wy2026.csv").write_text("x\n")
    excluding = dv.Kit(kit_dir=kit.kit_dir, exclude=("hourly",))
    assert {f.key for f in dv.collect_files(excluding)} == EXPECTED_KEYS
    (tmp_path / "docs/README.md").write_text("# clash with the root README\n")
    with pytest.raises(ValueError, match="documentation/README.md"):
        dv.collect_files(kit)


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


# ── the curl twin, against the same fake through a fake `curl` ──────────────

needs_shell = pytest.mark.skipif(shutil.which("jq") is None or shutil.which("bash") is None,
                                 reason="the curl twin needs bash and jq")


def run_sh(kit, state_path, bin_dir, *argv, **extra_env):
    script = kit.kit_dir / "deposit-dataverse.sh"
    script.write_text(
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        'DV_KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
        "DV_UPLOADS=(\n  'data/processed Data data/processed 1'\n  'src Code code 0'\n"
        "  'notebooks Code code 0'\n  'docs Documentation documentation 0'\n"
        "  'data/lookups Documentation data/lookups 0'\n)\n"
        f'source "{SHELL_LIB}"\ndv_main "$@"\n')
    base = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}  # CI sets it
    e = {**base, **env(**extra_env), "FAKE_DV_STATE": str(state_path),
         "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(["bash", str(script), *argv], env=e, capture_output=True, text=True,
                          check=False)


@needs_shell
def test_curl_twin_creates_once_then_versions_the_same_dataset(tmp_path):
    kit = make_pipeline(tmp_path / "pipe")
    state = tmp_path / "state.json"
    state.write_text(json.dumps(new_state()))
    bin_dir = tmp_path / "bin"
    install_fake_curl(bin_dir)

    r = run_sh(kit, state, bin_dir)
    assert r.returncode == 2 and "--create" in r.stderr
    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 0, r.stderr
    fake = FakeDataverse(json.loads(state.read_text()))
    pid, server = dv.read_pid_file(kit.pid_file)
    assert list(fake.state["datasets"]) == [pid] and server == URL
    assert fake.keys(pid) == EXPECTED_KEYS

    fake.publish(pid)
    state.write_text(json.dumps(fake.state))
    (kit.root / "data/processed/flows.csv").write_text("date,cfs\n2026-03-01,3\n")
    (kit.root / "docs/DATA-DICTIONARY.md").unlink()
    r = run_sh(kit, state, bin_dir, "--no-publish")
    assert r.returncode == 0, r.stderr
    assert "1 replace" in r.stdout and "1 delete" in r.stdout and "4 unchanged" in r.stdout
    fake = FakeDataverse(json.loads(state.read_text()))
    assert list(fake.state["datasets"]) == [pid] and len(creates(fake)) == 1
    assert [v["versionState"] for v in fake.state["datasets"][pid]["versions"]] == ["RELEASED", "DRAFT"]
    assert fake.keys(pid) == EXPECTED_KEYS - {"documentation/DATA-DICTIONARY.md"}
    assert publishes(fake) == []

    r = run_sh(kit, state, bin_dir, "--create")
    assert r.returncode == 2
    r = run_sh(kit, state, bin_dir, "--publish", GITHUB_ACTIONS="true")
    assert r.returncode == 2
    assert publishes(FakeDataverse(json.loads(state.read_text()))) == []


@needs_shell
def test_curl_twin_publishes_on_the_native_api_path(tmp_path):
    # #227: both twins called actions/publish, which Dataverse answers with 404. The fake
    # routes only actions/:publish, so a wrong path fails here.
    kit = make_pipeline(tmp_path / "pipe")
    state = tmp_path / "state.json"
    state.write_text(json.dumps(new_state()))
    bin_dir = tmp_path / "bin"
    install_fake_curl(bin_dir)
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
    state = tmp_path / "state.json"
    state.write_text(json.dumps(new_state()))
    bin_dir = tmp_path / "bin"
    install_fake_curl(bin_dir)
    r = run_sh(kit, state, bin_dir, "--no-publish", DRY_RUN="1")
    assert r.returncode == 0 and "path = CREATE" in r.stdout
    dv.write_pid_file(kit.pid_file, "doi:10.5072/FK2/ABC", URL)
    r = run_sh(kit, state, bin_dir, DRY_RUN="1")
    assert r.returncode == 0 and "Path: NEW VERSION of doi:10.5072/FK2/ABC" in r.stdout
    assert json.loads(state.read_text())["calls"] == []
