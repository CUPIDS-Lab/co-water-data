"""An in-memory fake of the Dataverse Native API calls the deposit kits make (#200).

Its state is plain JSON, so the same fake serves the Python client (through
:class:`FakeSession`) and the curl twin (through the ``curl`` shim that
:func:`install_fake_curl` writes, which loads and saves the state per call). It models
what matters for versioning: a dataset has versions; editing metadata or files of a
released dataset opens a draft; replacing a file gives it a new id; ``.csv`` uploads are
"ingested" to ``.tab`` with ``originalFileName`` kept, as Dataverse does, unless the upload's
jsonData says ``tabIngest: false`` (#79; every upload's jsonData is kept in
``state["uploads"]`` for the tests); publishing answers
202 ``WORKFLOW_IN_PROGRESS`` and finishes in the background, as demo.dataverse.org did (#227).
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent


def new_state() -> dict:
    return {"datasets": {}, "next_id": 1, "calls": [], "locks": {}}


class FakeDataverse:
    def __init__(self, state: dict | None = None):
        self.state = state or new_state()

    # helpers for tests
    @property
    def calls(self) -> list[list[str]]:
        return self.state["calls"]

    def latest(self, pid: str) -> dict:
        return self.state["datasets"][pid]["versions"][-1]

    def keys(self, pid: str) -> set[str]:
        out = set()
        for f in self.latest(pid)["files"]:
            name = f["dataFile"].get("originalFileName") or f["label"]
            out.add("/".join(p for p in (f.get("directoryLabel", ""), name) if p))
        return out

    def publish(self, pid: str) -> None:
        self._publish(pid)

    # the API
    def handle(self, method: str, url: str, body: bytes | dict | None = None,
               upload: tuple[str, bytes] | None = None) -> tuple[int, dict]:
        parts = urlsplit(url)
        path = parts.path
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.state["calls"].append([method, path])
        pid = q.get("persistentId")
        ds = self.state["datasets"].get(pid) if pid else None
        if pid and ds is None and not path.endswith("/datasets"):
            return 404, {"status": "ERROR", "message": f"Dataset with Persistent ID {pid} not found."}

        m = re.fullmatch(r"/api/dataverses/([^/]+)/datasets", path)
        if method == "POST" and m:
            doc = body if isinstance(body, dict) else json.loads(body)
            pid = f"doi:10.5072/FK2/FAKE{len(self.state['datasets']) + 1}"
            fields = doc["datasetVersion"]["metadataBlocks"]["citation"]["fields"]
            self.state["datasets"][pid] = {"collection": m.group(1), "versions": [
                {"versionState": "DRAFT", "fields": fields, "files": []}]}
            return 201, {"status": "OK", "data": {"id": 1, "persistentId": pid}}
        if method == "GET" and path == "/api/datasets/:persistentId/versions/:latest":
            v = self.latest(pid)
            return 200, {"status": "OK", "data": {"versionState": v["versionState"], "files": v["files"]}}
        if method == "GET" and path == "/api/datasets/:persistentId/locks":
            n = self.state["locks"].get(pid, 0)
            if n:
                self.state["locks"][pid] = n - 1
                return 200, {"status": "OK", "data": [{"lockType": "Ingest"}]}
            if pid in self.state.get("publishing", []):  # the background publication finishes
                self.state["publishing"].remove(pid)
                self._publish(pid)
            return 200, {"status": "OK", "data": []}
        if method == "PUT" and path == "/api/datasets/:persistentId/editMetadata":
            doc = body if isinstance(body, dict) else json.loads(body)
            assert q.get("replace") == "true"
            self._draft(pid)["fields"] = doc["fields"]
            return 200, {"status": "OK", "data": {}}
        if method == "POST" and path == "/api/datasets/:persistentId/add":
            self._draft(pid)["files"].append(self._file(body, upload, "add"))
            return 200, {"status": "OK", "data": {"files": []}}
        m = re.fullmatch(r"/api/files/(\d+)(/replace)?", path)
        if m:
            fid = int(m.group(1))
            for pid, ds in self.state["datasets"].items():
                if any(f["dataFile"]["id"] == fid for f in ds["versions"][-1]["files"]):
                    draft = self._draft(pid)
                    idx = next(i for i, f in enumerate(draft["files"]) if f["dataFile"]["id"] == fid)
                    if method == "DELETE" and not m.group(2):
                        del draft["files"][idx]
                        return 200, {"status": "OK", "data": {}}
                    if method == "POST" and m.group(2):
                        draft["files"][idx] = self._file(body, upload, "replace")
                        return 200, {"status": "OK", "data": {"files": []}}
            return 404, {"status": "ERROR", "message": f"file {fid} not found"}
        if method == "POST" and path == "/api/datasets/:persistentId/actions/:publish":
            # Like demo.dataverse.org: 202 WORKFLOW_IN_PROGRESS, and the publication finishes
            # in the background. With ``publish_lock`` set, the dataset stays locked (and the
            # version a draft) for that many lock checks.
            assert q.get("type") == "major"
            lock = self.state.get("publish_lock", 0)
            if lock:
                self.state["locks"][pid] = lock
                self.state.setdefault("publishing", []).append(pid)
            else:
                self._publish(pid)
            return 202, {"status": "WORKFLOW_IN_PROGRESS", "data": {"persistentUrl": pid}}
        return 400, {"status": "ERROR", "message": f"fake has no route for {method} {path}"}

    def _draft(self, pid: str) -> dict:
        versions = self.state["datasets"][pid]["versions"]
        if versions[-1]["versionState"] != "DRAFT":
            versions.append(json.loads(json.dumps(versions[-1])) | {"versionState": "DRAFT"})
        return versions[-1]

    def _publish(self, pid: str) -> None:
        versions = self.state["datasets"][pid]["versions"]
        assert versions[-1]["versionState"] == "DRAFT"
        versions[-1]["versionState"] = "RELEASED"
        versions[-1]["versionNumber"] = sum(v["versionState"] == "RELEASED" for v in versions)

    def _file(self, form: dict | bytes | None, upload: tuple[str, bytes], route: str) -> dict:
        meta = json.loads(form["jsonData"]) if isinstance(form, dict) else {}
        name, content = upload
        self.state.setdefault("uploads", []).append({"route": route, "name": name, **meta})
        # Dataverse's rule for a File Path: letters, digits, "_", "-", ".", "/", "\\", space
        assert re.fullmatch(r"[\w\-./\\ ]*", meta.get("directoryLabel", "")), meta
        fid = self.state["next_id"]
        self.state["next_id"] += 1
        data_file = {"id": fid, "filename": name,
                     "checksum": {"type": "MD5", "value": hashlib.md5(content).hexdigest()}}
        label = name
        ingest = meta.get("tabIngest", True) not in (False, "false")
        if name.endswith(".csv") and ingest:  # ingest renames the file, keeps the original name
            label = name[:-4] + ".tab"
            data_file["originalFileName"] = name
            data_file["filename"] = label
        out = {"label": label, "restricted": bool(meta.get("restrict")), "dataFile": data_file,
               "categories": meta.get("categories", [])}
        if meta.get("directoryLabel"):
            out["directoryLabel"] = meta["directoryLabel"]
        return out


class _Response:
    def __init__(self, status: int, body: dict):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body)

    def json(self) -> dict:
        return self._body


class FakeSession:
    """Stands in for ``requests.Session`` in :class:`co_pipeline_core.dataverse.NativeApi`."""

    def __init__(self, fake: FakeDataverse):
        self.fake = fake

    def request(self, method, url, headers=None, params=None, json=None, data=None, files=None):
        assert headers and headers.get("X-Dataverse-key"), "every call carries the API token"
        if params:
            url = url + "?" + "&".join(f"{k}={v}" for k, v in params.items())
        upload = None
        if files:
            name, fh = files["file"]
            upload = (name, fh.read())
        body = json if json is not None else data
        return _Response(*self.fake.handle(method, url, body, upload))


CURL_SHIM = """#!{python}
# Fake curl for the deposit kit tests: routes one Native API call to the fake Dataverse.
import json, os, sys
sys.path.insert(0, {here!r})
from fake_dataverse import FakeDataverse
args = sys.argv[1:]
method, url, body, upload, form, wfmt, out = "GET", None, None, None, {{}}, "", None
i = 0
while i < len(args):
    a = args[i]
    if a == "-X": method = args[i + 1]; i += 2; continue
    if a in ("-H", "-o"): i += 2; continue
    if a == "-w": wfmt = args[i + 1]; i += 2; continue
    if a == "--data-binary":
        body = open(args[i + 1][1:], "rb").read(); i += 2; continue
    if a == "-F":
        k, v = args[i + 1].split("=", 1)
        if v.startswith("@"):
            fpath, _, fname = v[1:].partition(";filename="); upload = (fname or os.path.basename(fpath), open(fpath, "rb").read())
        else:
            form[k] = v
        i += 2; continue
    if a.startswith("-"): i += 1; continue
    url = a; i += 1
state_path = os.environ["FAKE_DV_STATE"]
fake = FakeDataverse(json.load(open(state_path)))
status, resp = fake.handle(method, url, form if upload else body, upload)
json.dump(fake.state, open(state_path, "w"))
sys.stdout.write(json.dumps(resp) + wfmt.replace("%{{http_code}}", str(status)))
"""


def install_fake_curl(bin_dir: Path) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    shim = bin_dir / "curl"
    shim.write_text(CURL_SHIM.format(python=sys.executable, here=str(HERE)))
    shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return shim
