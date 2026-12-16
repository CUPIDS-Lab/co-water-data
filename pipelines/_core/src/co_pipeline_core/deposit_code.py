"""The code a Dataverse deposit carries under ``code/`` (#234).

Maintainer decision, 2026-12-16: each pipeline's code is archived **in the same dataset as
its data**, as browsable files, so one DOI and one version history cover both. The layout
keeps the repository's folders, so the pipeline's path dependency on the shared library
(``co-pipeline-core = { path = "../_core" }``) resolves the same way in a download::

    code/LICENSE              the repository's LICENSE (the code's license, MIT)
    code/<pipeline>/          what git tracks in pipelines/<pipeline>/, minus its outputs
    code/_core/               what git tracks in pipelines/_core/ (co_pipeline_core)
    code/<other>/...          what git tracks at the paths a kit names in
                              ``deposit-readme.json`` ``code_extra``: files of other
                              pipelines the code or its tests read (e.g. the shared DWR
                              reference tables, ``dwr-reference/data/lookups``)

**The rule.** A file goes in when git tracks it (``git ls-files``) under one of those
folders, unless it is

* a pipeline output: ``data/processed/``, ``data/audit/`` or ``data/original/`` (the
  dataset already holds the outputs as ``data/`` and ``quality/``), or the deposit record
  ``dataverse/persistent-id.txt`` (:data:`NOT_CODE`, the same paths the uncommitted-code
  check ignores);
* a dotfile, ``.gitkeep``, or build junk (``__pycache__``, ``*.pyc``), as everywhere in a
  deposit;
* under a sub-folder the kit excludes (``Kit(exclude=...)`` / ``DV_EXCLUDE``);
* over :data:`CODE_MAX_BYTES` (5 MiB). It is left out and named.

A real deposit is refused while the code has uncommitted changes
(:mod:`co_pipeline_core.deposit_readme`), so these files are the code at the commit the
deposit's README names. Both deposit twins use this one module: the Python twin imports
it, the curl twin runs it with ``python3 -I``. It uses the standard library only.

Command line (the curl twin)::

    python3 -I deposit_code.py --kit-dir <pipeline>/dataverse [--exclude NAME]... [--dry-run]

prints one line per file, in the curl twin's TSV form: key (folder/name in the dataset),
local path, category (``Code``), folder in the dataset, restrict (``false``). Files left
out are named on stderr as ``NOTE:`` lines. Exit 2: the code could not be listed (no git
checkout) for a real deposit; a dry run only warns and lists no code.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

LABEL = "code"
CATEGORY = "Code"
CORE = "_core"
CONFIG_FILE = "deposit-readme.json"
#: A tracked file bigger than this is left out of code/ (and named). None was on 2026-12-16.
CODE_MAX_BYTES = 5 * 1024 * 1024
#: Pipeline outputs and the deposit record: not code (the dataset holds the outputs as
#: data/ and quality/; persistent-id.txt changes after the commit, on the first deposit).
NOT_CODE = ("data/processed/", "data/audit/", "data/original/", "dataverse/persistent-id.txt")
#: Dataverse's rule for a folder ("File Path"): letters, digits, _, -, ., /, \ and spaces.
FOLDER_OK = re.compile(r"[\w\-./\\ ]*")
EXIT_REFUSED = 2


class NoCode(RuntimeError):
    """The code could not be listed (no git checkout)."""


@dataclass(frozen=True)
class CodeFile:
    key: str     # code/<folder>/<path> in the dataset
    path: Path   # the local file

    @property
    def directory_label(self) -> str:
        return self.key.rsplit("/", 1)[0]


def _git(cwd: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8", "replace")


def code_extra(kit_dir: Path) -> list[str]:
    """The kit's extra code paths (folders or files, relative to ``pipelines/``), from
    ``deposit-readme.json``."""
    path = Path(kit_dir) / CONFIG_FILE
    if not path.is_file():
        return []
    extra = json.loads(path.read_text(encoding="utf-8")).get("code_extra", [])
    if not isinstance(extra, list) or not all(isinstance(e, str) for e in extra):
        raise ValueError(f"{path}: code_extra must be a list of paths under pipelines/")
    return [e.strip("/") for e in extra if e.strip("/")]


def folders(root: Path, extra: Iterable[str] = ()) -> list[Path]:
    """The folders whose tracked files make up ``code/``: the pipeline, ``_core`` beside it
    (when there is one), and the kit's extras, all under the pipeline's parent folder."""
    root = Path(root).resolve()
    out = [root]
    core = root.parent / CORE
    if core.is_dir() and core != root:
        out.append(core)
    out += [root.parent / e for e in extra]
    return out


def _skip(rel: Path, exclude: Sequence[str]) -> bool:
    parts = set(rel.parts)
    return (rel.name == ".gitkeep" or any(p.startswith(".") for p in rel.parts)
            or rel.suffix in {".pyc", ".pyo"} or "__pycache__" in parts
            or bool(set(rel.parts[:-1]) & set(exclude)))


def code_files(root: Path, *, extra: Iterable[str] = (), exclude: Sequence[str] = (),
               notes: list[str] | None = None) -> list[CodeFile]:
    """Every file ``code/`` holds for the pipeline at ``root``, sorted by key (see the module
    docstring for the rule). Raises :class:`NoCode` outside a git checkout."""
    root = Path(root).resolve()
    top_out = _git(root, "rev-parse", "--show-toplevel")
    if not top_out or not top_out.strip():
        raise NoCode(f"{root} is not in a git checkout, so the code to deposit is unknown")
    top = Path(top_out.strip()).resolve()
    base = root.parent
    wanted = []
    for folder in folders(root, extra):
        try:
            wanted.append(folder.relative_to(top).as_posix() or ".")
        except ValueError:
            continue  # outside this repository (e.g. a pipeline that is its own repository)
    listed = _git(top, "ls-files", "-z", "--full-name", "--", *wanted) if wanted else ""
    if listed is None:
        raise NoCode(f"`git ls-files` failed in {top}")
    out: dict[str, CodeFile] = {}
    for name in sorted(p for p in listed.split("\0") if p):
        path = top / name
        try:
            rel = path.relative_to(base)
        except ValueError:
            continue
        folder, _, sub = rel.as_posix().partition("/")
        if not sub or sub.startswith(NOT_CODE) or _skip(Path(sub), exclude):
            continue
        if not path.is_file():
            continue  # deleted in the working copy (the README lists uncommitted changes)
        size = path.stat().st_size
        if size > CODE_MAX_BYTES:
            if notes is not None:
                notes.append(f"left out of code/ (over {CODE_MAX_BYTES // 2**20} MiB, "
                             f"{size:,} bytes): {rel.as_posix()}")
            continue
        key = f"{LABEL}/{rel.as_posix()}"
        out[key] = CodeFile(key, path)
    for e in extra:
        if not any(k == f"{LABEL}/{e}" or k.startswith(f"{LABEL}/{e}/") for k in out):
            raise ValueError(f"code_extra {e!r}: git tracks no such file or folder under "
                             "pipelines/")
    lic = top / "LICENSE"
    if lic.is_file() and (_git(top, "ls-files", "--", "LICENSE") or "").strip():
        out[f"{LABEL}/LICENSE"] = CodeFile(f"{LABEL}/LICENSE", lic)
    files = [out[k] for k in sorted(out)]
    for f in files:
        if not FOLDER_OK.fullmatch(f.directory_label):
            raise ValueError(f"{f.path}: Dataverse folder names allow only letters, digits, "
                             f"_, -, ., / and spaces (got {f.directory_label!r})")
    return files


def license_name(files: Iterable[tuple[str, Path]]) -> str | None:
    """The code's license as its file names it (``MIT License``), from ``code/LICENSE``."""
    for key, path in files:
        if key == f"{LABEL}/LICENSE":
            for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip():
                    return line.strip()
    return None


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    kit_dir = None
    exclude: list[str] = []
    dry_run = False
    while argv:
        arg = argv.pop(0)
        if arg == "--kit-dir" and argv:
            kit_dir = Path(argv.pop(0))
        elif arg == "--exclude" and argv:
            exclude.append(argv.pop(0))
        elif arg == "--dry-run":
            dry_run = True
        else:
            print(f"unknown argument: {arg}", file=sys.stderr)
            return EXIT_REFUSED
    if kit_dir is None:
        print("usage: deposit_code.py --kit-dir DIR [--exclude NAME]... [--dry-run]",
              file=sys.stderr)
        return EXIT_REFUSED
    notes: list[str] = []
    try:
        files = code_files(kit_dir.resolve().parent, extra=code_extra(kit_dir),
                           exclude=exclude, notes=notes)
    except NoCode as exc:
        if not dry_run:
            print(f"REFUSED: {exc}. Deposit from a git checkout of the repository.",
                  file=sys.stderr)
            return EXIT_REFUSED
        print(f"WARNING: {exc}; the dry run lists no code/ files", file=sys.stderr)
        return 0
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for note in notes:
        print(f"NOTE: {note}", file=sys.stderr)
    for f in files:
        print(f"{f.key}\t{f.path}\t{CATEGORY}\t{f.directory_label}\tfalse")
    return 0


if __name__ == "__main__":
    sys.exit(main())
