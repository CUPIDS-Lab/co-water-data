"""Dataverse deposits: one dataset (one DOI) per pipeline, a new version per deposit (#200).

Every pipeline's ``dataverse/deposit_dataverse.py`` is a thin wrapper that names its
dataset and its upload folders and calls :func:`main`. The flow:

* **No dataset recorded** (``dataverse/persistent-id.txt`` has no ``persistentId``):
  a real run stops with instructions unless ``--create`` is passed. ``--create`` is the
  first deposit, a human step: it creates a DRAFT dataset from ``dataset.json`` in the
  collection, uploads the files, and writes the new persistent id to
  ``persistent-id.txt`` for the depositor to commit. CI never passes ``--create``.
* **Dataset recorded**: the run edits that dataset's metadata from ``dataset.json``
  (``PUT editMetadata``, ``replace=true``), which opens a draft of the next version if
  none is open, then makes the draft's file list match the local files exactly: an
  unchanged file (same checksum) is kept, a changed one is replaced in place (``POST
  /api/files/{id}/replace``, which keeps its file history), a new one is added, and a file
  that is no longer deposited is deleted from the draft (published versions keep it).
  It never creates a second dataset.
* **Publishing** happens only with ``--publish`` (major version; a DOI is permanent), and
  is refused inside GitHub Actions. Without it every run stops at a draft.

**What a dataset holds (#79, #234): the data, its documentation, and the code that built
it.** The layout is the same for every pipeline, written for a reader first::

    README.md          generated for each deposit (co_pipeline_core.deposit_readme)
    LICENSE-data.md    generated: CC BY 4.0 plus the sources' terms
    data/              data/processed/ (tables, provenance.csv, snapshots/)
    documentation/     docs/, and data/lookups/ under documentation/reference-tables/
    quality/           the run's QA evidence from data/audit/ (see :func:`quality_files`)
    code/              the code at the commit the README names (co_pipeline_core.deposit_code):
                       code/<pipeline>/ and code/_core/ side by side, and code/LICENSE (MIT)

The README names the exact commit and the commands that rebuild the version from
``code/``. Every upload sends ``tabIngest: false`` so Dataverse keeps each file exactly as
deposited (no ``.tab`` conversion), the code's CSV fixtures and notebooks included.

``DRY_RUN=1`` validates ``dataset.json`` and prints which path a real run would take
(create or new version) and the files it would deposit, with no network call. The curl
twin is ``pipelines/_core/scripts/dataverse-deposit.sh``; the two must stay in step.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from co_pipeline_core import deposit_code, deposit_readme

DEFAULT_URL = "https://dataverse.harvard.edu"
DEFAULT_COLLECTION = "cupids-lab"  # placeholder alias: confirm the real one (DATAVERSE_COLLECTION)
PID_FILE = "persistent-id.txt"
REQUIRED_CITATION_FIELDS = ("title", "author", "datasetContact", "dsDescription", "subject")
EXIT_REFUSED = 2
#: quality/ holds only small text evidence: files over this size are left out (and named).
QUALITY_MAX_BYTES = 5 * 1024 * 1024
QUALITY_SUFFIXES = (".md", ".csv", ".json")
#: A per-run copy of an audit file: ``<stem>-<UTC timestamp or date>.<ext>``.
DATED = re.compile(r"^(?P<stem>.+)-(?:\d{8}T\d{6}Z|\d{4}-\d{2}-\d{2})(?P<ext>\.[A-Za-z]+)$")

PID_FILE_HEADER = """\
# The Dataverse dataset this pipeline deposits to: one dataset, one DOI (#200).
# Empty until the first deposit (`deposit_dataverse.py --create`), which fills both
# lines; commit this file right after that run. Every later deposit adds a new draft
# version to this dataset. `server` must match DATAVERSE_URL, or the kit refuses to run.
# See pipelines/_core/README.md, "Dataverse deposits".
"""


@dataclass(frozen=True)
class UploadDir:
    """A folder of the pipeline to deposit: ``rel`` (relative to the pipeline root),
    the Dataverse file ``category``, the ``label`` (folder in the dataset), whether
    it holds data (``RESTRICT_DATA=1`` restricts data folders only), and ``select``:
    ``"all"`` files (with sub-folders) or ``"quality"`` (:func:`quality_files`)."""

    rel: str
    category: str
    label: str
    data: bool = False
    select: str = "all"


DEFAULT_UPLOAD_DIRS: tuple[UploadDir, ...] = (
    UploadDir("data/processed", "Data", "data", data=True),
    UploadDir("docs", "Documentation", "documentation"),
    UploadDir("data/lookups", "Documentation", "documentation/reference-tables"),
    UploadDir("data/audit", "Documentation", "quality", select="quality"),
)


@dataclass(frozen=True)
class Kit:
    """One pipeline's deposit kit: its ``dataverse/`` folder (holding ``dataset.json``
    and ``persistent-id.txt``) and what it uploads. The pipeline root is the kit
    folder's parent; the dataset's name is the ``title`` in ``dataset.json``."""

    kit_dir: Path
    upload_dirs: Sequence[UploadDir] = DEFAULT_UPLOAD_DIRS
    exclude: Sequence[str] = ()  # sub-folder names never deposited (e.g. telemetry_hourly)

    @property
    def name(self) -> str:
        try:
            doc = json.loads(self.manifest.read_text(encoding="utf-8"))
            return next(f["value"] for f in citation_fields(doc) if f["typeName"] == "title")
        except (OSError, ValueError, KeyError, StopIteration):
            return self.root.name

    @property
    def root(self) -> Path:
        return self.kit_dir.parent

    @property
    def manifest(self) -> Path:
        return self.kit_dir / "dataset.json"

    @property
    def pid_file(self) -> Path:
        return self.kit_dir / PID_FILE


@dataclass(frozen=True)
class LocalFile:
    path: Path
    category: str
    directory_label: str
    restrict: bool
    #: The file's name in the dataset, when it differs from the local name (a per-run
    #: audit file deposited under a stable name, see :func:`quality_files`).
    name: str | None = None

    @property
    def deposit_name(self) -> str:
        return self.name or self.path.name

    @property
    def key(self) -> str:
        return file_key(self.directory_label, self.deposit_name)


@dataclass(frozen=True)
class RemoteFile:
    file_id: int
    key: str
    checksum_type: str
    checksum: str


@dataclass(frozen=True)
class SyncPlan:
    add: tuple[LocalFile, ...]
    replace: tuple[tuple[LocalFile, RemoteFile], ...]
    keep: tuple[tuple[LocalFile, RemoteFile], ...]
    delete: tuple[RemoteFile, ...]


class DataverseError(RuntimeError):
    """A Native API call failed."""


class Refused(RuntimeError):
    """The kit refuses to run as asked (exit code 2); the message says why and what to do."""

    @property
    def message(self) -> str:
        return str(self)


# ── manifest and persistent id ───────────────────────────────────────────────


def validate_manifest(text: str) -> dict:
    """Parse ``dataset.json`` and confirm the Native-API-required citation fields are set,
    so a broken manifest fails before any network call (CI runs this every build)."""
    doc = json.loads(text)
    fields = {f["typeName"]: f for f in citation_fields(doc)}
    missing = [r for r in REQUIRED_CITATION_FIELDS if r not in fields or not fields[r].get("value")]
    if missing:
        raise ValueError("dataset.json missing required citation field(s): " + ", ".join(missing))
    return doc


def citation_fields(doc: Mapping) -> list[dict]:
    return list(doc["datasetVersion"]["metadataBlocks"]["citation"]["fields"])


def read_pid_file(path: Path) -> tuple[str, str]:
    """Return ``(persistent_id, server)`` from ``persistent-id.txt``; empty strings when
    the file is missing or the values are blank."""
    values = {"persistentId": "", "server": ""}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            if key.strip() in values:
                values[key.strip()] = value.strip()
    return values["persistentId"], values["server"].rstrip("/")


def write_pid_file(path: Path, persistent_id: str, server: str) -> None:
    path.write_text(
        PID_FILE_HEADER + f"persistentId: {persistent_id}\nserver: {server.rstrip('/')}\n",
        encoding="utf-8",
    )


def resolve_pid(kit: Kit, env: Mapping[str, str], base_url: str) -> str:
    """The dataset to version: ``DATAVERSE_PERSISTENT_ID`` if set, else the committed
    ``persistent-id.txt``. Refuses a committed id recorded for a different server, so a
    demo-server trial can't send a production run to the wrong dataset."""
    override = env.get("DATAVERSE_PERSISTENT_ID", "").strip()
    if override:
        return override
    pid, server = read_pid_file(kit.pid_file)
    if pid and server and server != base_url.rstrip("/"):
        raise Refused(
            f"{kit.pid_file} records {pid} on {server}, but DATAVERSE_URL is {base_url}. "
            "Point DATAVERSE_URL at the recorded server, set DATAVERSE_PERSISTENT_ID, or "
            "restore the committed file (`git checkout -- dataverse/persistent-id.txt`)."
        )
    return pid


# ── local files ──────────────────────────────────────────────────────────────


def file_key(directory_label: str | None, name: str) -> str:
    """How a file is matched between the local deposit and the dataset: its folder in
    the dataset plus its file name."""
    return "/".join(p for p in ((directory_label or "").strip("/"), name) if p)


def skip(path: Path) -> bool:
    """Build/cache junk and dotfiles are never deposited into an archival dataset."""
    parts = set(path.parts)
    return (path.name == ".gitkeep" or path.name.startswith(".")
            or path.suffix in {".pyc", ".pyo"}
            or "__pycache__" in parts or ".ipynb_checkpoints" in parts)


def quality_files(base: Path, notes: list[str] | None = None) -> list[tuple[Path, str]]:
    """The audit files a deposit carries in ``quality/``, as ``(local path, name in the
    dataset)``: the top level of ``data/audit`` only, ``.md`` / ``.csv`` / ``.json`` only.
    Of a per-run file (``coverage-20261209T220918Z.md``, ``coverage-2026-12-09.md``) only
    the newest of its kind goes, under its **stable** name (``coverage.md``), so each
    monthly version replaces the same file and keeps its history instead of deleting one
    name and adding another. It is left out when the folder already has that stable name or
    a ``<stem>-latest`` copy (``summary-latest.md``). A file over :data:`QUALITY_MAX_BYTES`
    is left out and named in ``notes``. The curl twin applies the same rule."""
    newest: dict[tuple[str, str], Path] = {}
    keep: list[Path] = []
    for path in sorted(p for p in base.iterdir() if p.is_file()):
        if skip(Path(path.name)) or path.suffix.lower() not in QUALITY_SUFFIXES:
            continue
        m = DATED.match(path.name)
        if m:
            newest[(m["stem"], m["ext"])] = path  # sorted: the last one is the newest
        else:
            keep.append(path)
    names = {p.name for p in keep}
    chosen = [(p, p.name) for p in keep]
    for (stem, ext), path in newest.items():
        if f"{stem}{ext}" in names or f"{stem}-latest{ext}" in names:
            continue  # the stable copy is already there
        chosen.append((path, f"{stem}{ext}"))
    out = []
    for path, name in sorted(chosen, key=lambda pn: pn[1]):
        size = path.stat().st_size
        if size > QUALITY_MAX_BYTES:
            if notes is not None:
                notes.append(f"left out of quality/ (over {QUALITY_MAX_BYTES // 2**20} MiB, "
                             f"{size:,} bytes): {path.name}")
            continue
        out.append((path, name))
    return out


def collect_files(kit: Kit, restrict_data: bool = False,
                  notes: list[str] | None = None, *, code: bool = True) -> list[LocalFile]:
    """Every file the deposit holds, in a stable order. A file's folder in the dataset is
    its upload label plus its sub-folder, so names in different sub-folders can't collide.
    Raises if two files would still land on the same name. With ``code`` (the default) the
    ``code/`` files come last (:mod:`co_pipeline_core.deposit_code`; raises
    :class:`deposit_code.NoCode` outside a git checkout). (README.md and LICENSE-data.md
    are generated at deposit time; see :func:`deposit`.)"""
    files: list[LocalFile] = []
    for up in kit.upload_dirs:
        base = kit.root / up.rel
        if not base.is_dir():
            continue
        if up.select == "quality":
            for path, name in quality_files(base, notes):
                files.append(LocalFile(path, up.category, up.label, up.data and restrict_data,
                                       name=None if name == path.name else name))
            continue
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(base)
            if not path.is_file() or skip(rel) or set(rel.parts[:-1]) & set(kit.exclude):
                continue
            sub = path.parent.relative_to(base).as_posix()
            label = up.label if sub == "." else f"{up.label}/{sub}"
            files.append(LocalFile(path, up.category, label, up.data and restrict_data))
    if code:
        for f in deposit_code.code_files(kit.root, extra=deposit_code.code_extra(kit.kit_dir),
                                         exclude=kit.exclude, notes=notes):
            files.append(LocalFile(f.path, deposit_code.CATEGORY, f.directory_label, False))
    seen: dict[str, Path] = {}
    for f in files:
        if f.key in seen:
            raise ValueError(f"two files would be deposited as {f.key}: {seen[f.key]} and {f.path}")
        seen[f.key] = f.path
    return files


def checksum(path: Path, kind: str) -> str:
    """The file's checksum in the algorithm Dataverse reports (MD5, SHA-1, SHA-256, SHA-512)."""
    algo = {"MD5": "md5", "SHA-1": "sha1", "SHA-256": "sha256", "SHA-512": "sha512"}.get(kind.upper())
    if algo is None:
        return ""
    h = hashlib.new(algo)
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def plan_sync(local: Iterable[LocalFile], remote: Iterable[RemoteFile]) -> SyncPlan:
    """Match the deposit against the draft's files by folder + name: keep an identical
    file, replace a changed one, add a new one, delete one no longer deposited."""
    by_key = {r.key: r for r in remote}
    add, replace, keep = [], [], []
    for f in local:
        r = by_key.pop(f.key, None)
        if r is None:
            add.append(f)
        elif r.checksum and checksum(f.path, r.checksum_type) == r.checksum.lower():
            keep.append((f, r))
        else:
            replace.append((f, r))
    return SyncPlan(tuple(add), tuple(replace), tuple(keep), tuple(by_key.values()))


# ── Native API client ────────────────────────────────────────────────────────


class NativeApi:
    """The handful of Dataverse Native API calls the kit needs. ``session`` is a
    ``requests.Session`` (tests pass a fake with the same ``request`` method)."""

    def __init__(self, base_url: str, token: str, session=None,
                 sleep: Callable[[float], None] = time.sleep, lock_timeout: float = 1800):
        if session is None:
            import requests

            session = requests.Session()
        self.base = base_url.rstrip("/")
        self.session = session
        self.headers = {"X-Dataverse-key": token}
        self.sleep = sleep
        self.lock_timeout = lock_timeout

    def _call(self, method: str, path: str, headers: Mapping[str, str] | None = None,
              ok: tuple[str, ...] = ("OK",), **kw) -> dict:
        resp = self.session.request(method, self.base + path,
                                    headers={**self.headers, **(headers or {})}, **kw)
        try:
            body = resp.json()
        except ValueError:
            body = {"status": "ERROR", "message": resp.text[:500]}
        if resp.status_code >= 400 or body.get("status") not in ok:
            raise DataverseError(f"{method} {path} -> {resp.status_code}: {body.get('message', body)}")
        return body.get("data", {})

    def create_dataset(self, collection: str, manifest_text: str) -> str:
        data = self._call("POST", f"/api/dataverses/{collection}/datasets",
                          data=manifest_text.encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        return data["persistentId"]

    def latest_files(self, pid: str) -> list[RemoteFile]:
        """Files of the dataset's latest version (its draft, if one is open)."""
        data = self._call("GET", "/api/datasets/:persistentId/versions/:latest",
                          params={"persistentId": pid})
        out = []
        for f in data.get("files", []):
            df = f["dataFile"]
            name = df.get("originalFileName") or f.get("label") or df.get("filename")
            ck = df.get("checksum") or {"type": "MD5", "value": df.get("md5", "")}
            out.append(RemoteFile(int(df["id"]), file_key(f.get("directoryLabel"), name),
                                  ck.get("type", "MD5"), (ck.get("value") or "").lower()))
        return out

    def edit_metadata(self, pid: str, fields: list[dict]) -> None:
        self._call("PUT", "/api/datasets/:persistentId/editMetadata",
                   params={"persistentId": pid, "replace": "true"}, json={"fields": fields})

    def add_file(self, pid: str, f: LocalFile) -> None:
        self._upload("POST", "/api/datasets/:persistentId/add", f, {"persistentId": pid})

    def replace_file(self, file_id: int, f: LocalFile) -> None:
        self._upload("POST", f"/api/files/{file_id}/replace", f, None, forceReplace=True)

    def delete_file(self, file_id: int) -> None:
        self._call("DELETE", f"/api/files/{file_id}")

    def publish(self, pid: str) -> None:
        """Publish the draft as a major version. Dataverse may finish the publication in the
        background (HTTP 202, status ``WORKFLOW_IN_PROGRESS``, e.g. while it registers file
        DOIs), so wait out the locks and then confirm the latest version is released."""
        self._call("POST", "/api/datasets/:persistentId/actions/:publish",
                   params={"persistentId": pid, "type": "major"},
                   ok=("OK", "WORKFLOW_IN_PROGRESS"))
        waited = 0.0
        while True:
            self.wait_unlocked(pid)
            state = self._call("GET", "/api/datasets/:persistentId/versions/:latest",
                               params={"persistentId": pid}).get("versionState")
            if state == "RELEASED":
                return
            if waited >= self.lock_timeout:
                raise DataverseError(f"publish of {pid} did not finish: latest version is {state}")
            self.sleep(10)
            waited += 10

    def wait_unlocked(self, pid: str) -> None:
        """Wait out ingest / publish locks, which make the next write fail."""
        waited = 0.0
        while self._call("GET", "/api/datasets/:persistentId/locks", params={"persistentId": pid}):
            if waited >= self.lock_timeout:
                raise DataverseError(f"{pid} still locked after {waited:.0f}s")
            self.sleep(10)
            waited += 10

    def _upload(self, method, path, f: LocalFile, params, **extra) -> None:
        # tabIngest false: Dataverse keeps the file exactly as deposited (no .tab copy).
        meta = {"description": f"{f.category} file", "categories": [f.category],
                "restrict": f.restrict, "tabIngest": False, **extra}
        if f.directory_label:
            meta["directoryLabel"] = f.directory_label
        with f.path.open("rb") as fh:
            self._call(method, path, params=params, data={"jsonData": json.dumps(meta)},
                       files={"file": (f.deposit_name, fh)})


# ── the deposit ──────────────────────────────────────────────────────────────


def deposit(kit: Kit, *, api: NativeApi | None, base_url: str, collection: str, create: bool,
            publish: bool, dry_run: bool, restrict_data: bool = False,
            env: Mapping[str, str] | None = None, out: TextIO | None = None) -> str:
    """Create the dataset (first deposit, ``create=True``) or add a draft version to the
    recorded one, then publish only if ``publish``. Returns the persistent id."""
    env = os.environ if env is None else env

    def say(msg: str) -> None:
        print(msg, file=out or sys.stdout)

    manifest_text = kit.manifest.read_text(encoding="utf-8")
    doc = validate_manifest(manifest_text)
    notes: list[str] = []
    try:
        files = collect_files(kit, restrict_data, notes)
    except deposit_code.NoCode as exc:
        if not dry_run:
            raise Refused(f"{exc}. Deposit from a git checkout of the repository.") from exc
        say(f"WARNING: {exc}; the dry run lists no code/ files")
        notes = []
        files = collect_files(kit, restrict_data, notes, code=False)
    n_data = sum(f.category == "Data" for f in files)
    if publish and env.get("GITHUB_ACTIONS") == "true":
        raise Refused("--publish is refused in CI: publishing mints a permanent DOI, so a "
                      "person reviews the draft and publishes it.")
    if n_data == 0:
        msg = f"no Data files under {kit.root} (run the pipeline first)"
        if not dry_run:
            raise Refused(msg + "; refusing to deposit a version without its data.")
        say("WARNING: " + msg)

    with tempfile.TemporaryDirectory(prefix="dataverse-readme-") as tmp:
        # README.md and LICENSE-data.md, written for this deposit (both twins share the code)
        try:
            made, warnings = deposit_readme.write(
                kit.kit_dir, [deposit_readme.DepositFile(f.key, f.path, f.category) for f in files],
                Path(tmp), dry_run=dry_run, env=env)
        except deposit_readme.NotReproducible as exc:
            raise Refused(str(exc)) from exc
        for w in warnings:
            say("WARNING: " + w)
        for note in notes:
            say("NOTE: " + note)
        files = [LocalFile(m.path, m.category, "", False) for m in made] + files

        pid = resolve_pid(kit, env, base_url)
        say(f"Target: {base_url}  collection: {collection}")
        if not pid:
            if not create:
                msg = (f"No dataset recorded in {kit.pid_file}. The first deposit is a human step: "
                       "run with --create, review the draft, and commit dataverse/persistent-id.txt.")
                if dry_run:
                    say(f"DRY-RUN: path = CREATE (needs --create). {msg}")
                    for f in files:
                        say(f"  ? [{f.category}] {f.key}")
                    return ""
                raise Refused(msg)
            say(f"Path: CREATE a new dataset in collection {collection} (first deposit)")
            if dry_run:
                say(f"DRY-RUN: POST {base_url}/api/dataverses/{collection}/datasets (from dataset.json)")
                pid = "doi:10.5072/FK2/DRYRUN"
            else:
                pid = api.create_dataset(collection, manifest_text)
                write_pid_file(kit.pid_file, pid, base_url)
                say(f"Recorded {pid} in {kit.pid_file}: commit it so later deposits version it.")
            plan = SyncPlan(tuple(files), (), (), ())
        else:
            if create:
                raise Refused(f"{kit.name} already has a dataset ({pid}); --create would mint a second "
                              "DOI. Re-run without --create to add a new version.")
            say(f"Path: NEW VERSION of {pid} (draft; one dataset, one DOI)")
            if dry_run:
                say(f"DRY-RUN: PUT editMetadata on {pid} (replace=true, from dataset.json), then make "
                    f"the draft's files match these {len(files)} files (keep / replace / add / delete)")
                for f in files:
                    say(f"  ? [{f.category}] {f.key}")
                say(f"Left as DRAFT for review (dry run): {base_url}/dataset.xhtml?persistentId={pid}")
                return pid
            else:
                api.wait_unlocked(pid)
                api.edit_metadata(pid, citation_fields(doc))
                plan = plan_sync(files, api.latest_files(pid))

        say(f"Files: {len(plan.add)} add, {len(plan.replace)} replace, {len(plan.keep)} unchanged, "
            f"{len(plan.delete)} delete")
        for f, _ in plan.keep:
            say(f"  = {f.key}")
        for f, r in plan.replace:
            say(f"  ~ [{f.category}] {f.key}")
            if not dry_run:
                api.wait_unlocked(pid)
                api.replace_file(r.file_id, f)
        for f in plan.add:
            say(f"  + [{f.category}] {f.key}")
            if not dry_run:
                api.wait_unlocked(pid)
                api.add_file(pid, f)
        for r in plan.delete:
            say(f"  - {r.key}")
            if not dry_run:
                api.wait_unlocked(pid)
                api.delete_file(r.file_id)

        url = f"{base_url}/dataset.xhtml?persistentId={pid}&version=DRAFT"
        if publish:
            say(f"Publishing {pid} (major version; the DOI is permanent)...")
            if not dry_run:
                api.wait_unlocked(pid)
                api.publish(pid)
            say(f"Published: {base_url}/dataset.xhtml?persistentId={pid}")
        else:
            say(f"Left as DRAFT for review: {url}")
            say("Publish after review: deposit_dataverse.py --publish (a person, never CI).")
        return pid


USAGE = """\
usage: deposit_dataverse.py [--create] [--publish] [--no-publish]

  (no flag)     add a new draft version to the dataset in dataverse/persistent-id.txt
  --create      first deposit only: create the dataset and record its persistent id
  --publish     publish the draft as a major version (mints / updates the DOI; never in CI)
  --no-publish  leave the draft unpublished (the default; kept for CI)

env: DATAVERSE_URL, DATAVERSE_COLLECTION, DATAVERSE_API_TOKEN, DATAVERSE_PERSISTENT_ID
     (overrides persistent-id.txt), DRY_RUN=1 (no network), RESTRICT_DATA=1
"""


def main(kit: Kit, argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None,
         session=None) -> int:
    """Command-line entry point each kit's ``deposit_dataverse.py`` calls."""
    env = os.environ if env is None else env
    argv = sys.argv[1:] if argv is None else list(argv)
    create = publish = False
    for arg in argv:
        if arg == "--create":
            create = True
        elif arg == "--publish":
            publish = True
        elif arg == "--no-publish":
            publish = False
        elif arg in ("-h", "--help"):
            print(USAGE)
            return 0
        else:
            print(USAGE, file=sys.stderr)
            return EXIT_REFUSED
    if not kit.manifest.exists():
        print(f"missing {kit.manifest}", file=sys.stderr)
        return 1
    base_url = env.get("DATAVERSE_URL") or DEFAULT_URL
    collection = env.get("DATAVERSE_COLLECTION") or DEFAULT_COLLECTION
    dry_run = env.get("DRY_RUN", "0") == "1"
    token = env.get("DATAVERSE_API_TOKEN", "")
    if not dry_run and not token:
        print(f"Set DATAVERSE_API_TOKEN (account menu -> API Token on {base_url}).", file=sys.stderr)
        return 1
    print(f"{kit.name}: Dataverse deposit")
    api = None if dry_run else NativeApi(base_url, token, session=session)
    try:
        deposit(kit, api=api, base_url=base_url.rstrip("/"), collection=collection,
                create=create, publish=publish, dry_run=dry_run,
                restrict_data=env.get("RESTRICT_DATA", "0") == "1", env=env)
    except Refused as exc:
        print(f"REFUSED: {exc.message}", file=sys.stderr)
        return EXIT_REFUSED
    except (DataverseError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0
