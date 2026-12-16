"""The README.md and LICENSE-data.md that open every Dataverse deposit (#79).

Both deposit twins use this one module, so the two files are byte-identical for the same
inputs: ``co_pipeline_core.dataverse`` imports it, and the curl twin
(``pipelines/_core/scripts/dataverse-deposit.sh``) runs it as a script with ``python3 -I``.
It uses the standard library only, so the curl twin needs no virtual environment.

The files are written fresh for every deposit and never edited in the dataset. They hold
nothing that changes between two runs on the same commit with the same files (no date,
no host), so an unchanged re-deposit leaves them unchanged.

Inputs:

* ``dataverse/dataset.json``: the title, description and license.
* ``dataverse/deposit-readme.json``: the main table, the rebuild commands, the API-key
  note, the public-domain sources and extra license notes, and optional one-line file
  descriptions.
* the deposited files (folder in the dataset, local path, category).
* the git commit: ``GITHUB_SHA`` in CI, else ``git rev-parse HEAD``.

**Uncommitted changes.** A real deposit is refused when the pipeline folder or
``pipelines/_core`` has uncommitted changes (outputs under ``data/processed``,
``data/audit`` and ``data/original``, and ``dataverse/persistent-id.txt``, do not count),
or when the commit is unknown, because the README could not say how to rebuild that
version. ``DATAVERSE_ALLOW_DIRTY=1`` overrides the dirty-tree refusal; the README then
says so and lists the changed paths. A dry run only warns.

Command line (the curl twin)::

    python3 -I deposit_readme.py --kit-dir <pipeline>/dataverse --out <dir> [--dry-run] < files.tsv

``files.tsv`` has one line per deposited file: key (folder/name in the dataset), local
path, category, folder in the dataset, restrict. The script writes README.md and
LICENSE-data.md to ``--out``; exit 2 means refused (the reason is on stderr).
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):  # run as a script by the curl twin
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from co_pipeline_core import deposit_code, disclaimer  # stdlib-only

REPO_URL = "https://github.com/CUPIDS-Lab/co-water-data"
CONFIG_FILE = "deposit-readme.json"
README = "README.md"
LICENSE = "LICENSE-data.md"
GENERATED = (README, LICENSE)
#: Pipeline outputs and the deposit record do not make a working copy "dirty" (and are
#: not deposited under code/).
NOT_CODE = deposit_code.NOT_CODE
EXIT_REFUSED = 2

#: One line per file, by folder in the dataset or file name, when the kit gives none.
DEFAULT_DESCRIPTIONS = (
    ("README.md", "This guide."),
    ("LICENSE-data.md", "The license for this dataset and the terms of its sources."),
    ("data/provenance.csv", "Where each piece of the data came from: the source address, "
     + "when it was fetched, its checksum, and its license."),
    ("data/snapshots/", "A dated snapshot, kept because the source does not keep its history."),
    ("documentation/data-dictionary.md", "What each column means, its units, and the known "
     + "limits of the data. Read this first."),
    ("documentation/survey-notes.md", "Notes on how the source works, written while studying it."),
    ("documentation/variables.csv", "A profile of every column: type, missing values, range."),
    ("documentation/filter-pivot-recipes.md", "Worked examples: how to filter and reshape the "
     + "main table."),
    ("documentation/recipes.md", "Worked examples of common questions."),
    ("documentation/reference-tables/sources.yaml", "The list of sources the pipeline reads."),
    ("documentation/reference-tables/concepts.yaml", "Definitions of the measurements and "
     + "their caveats."),
    ("documentation/reference-tables/manifest.csv", "Where each reference table came from, "
     + "with its checksum."),
    ("documentation/reference-tables/", "A reference table the data joins to."),
    ("documentation/", "More documentation about the data."),
    ("quality/summary-latest.md", "The summary of this version's quality checks."),
    ("quality/raw-profile-", "A profile of the raw files as they were downloaded."),
    ("quality/summary-", "A profile of the main table: rows, columns, missing values."),
    ("quality/coverage-", "Which stations or series have data, and for which years."),
    ("quality/", "Evidence from this version's quality checks."),
    ("data/", "A data table."),
)


class NotReproducible(RuntimeError):
    """A real deposit would not say how to rebuild it (unknown commit or uncommitted changes)."""


@dataclass(frozen=True)
class DepositFile:
    key: str        # folder/name in the dataset
    path: Path      # the local file
    category: str   # Data or Documentation


@dataclass
class GitState:
    sha: str | None
    source: str                      # "GITHUB_SHA", "git" or "unknown"
    prefix: str                      # the pipeline folder in the repository
    dirty: list[str] = field(default_factory=list)
    allow_dirty: bool = False


# ── git ──────────────────────────────────────────────────────────────────────


def _git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8", "replace")


def git_state(root: Path, env: Mapping[str, str], extra: Sequence[str] = ()) -> GitState:
    """The commit to record and the uncommitted changes that would make it a lie: in the
    pipeline, ``pipelines/_core``, the kit's ``code_extra`` folders and the repository's
    ``LICENSE`` (everything ``code/`` holds)."""
    root = Path(root).resolve()
    sha = (env.get("GITHUB_SHA") or "").strip()
    source = "GITHUB_SHA" if sha else "git"
    if not sha:
        sha = (_git(root, "rev-parse", "HEAD") or "").strip()
    if not sha:
        source = "unknown"
    git_prefix = (_git(root, "rev-parse", "--show-prefix") or "").strip()  # "" at the top
    prefix = git_prefix.rstrip("/") or f"pipelines/{root.name}"
    paths = ["."]
    if (root.parent / "_core").is_dir() and (root.parent / "_core") != root:
        paths.append("../_core")
    paths += [f"../{e}" for e in extra if (root.parent / e).exists()]
    cdup = (_git(root, "rev-parse", "--show-cdup") or "").strip()
    if git_prefix and (root / cdup / "LICENSE").is_file():
        paths.append(f"{cdup}LICENSE")
    status = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *paths)
    dirty: list[str] = []
    if status:
        entries = status.split("\0")
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if len(entry) < 4:
                continue
            if {"R", "C"} & set(entry[:2]):  # a rename's source path follows as its own entry
                i += 1
            path = entry[3:]
            rel = path[len(git_prefix):] if path.startswith(git_prefix) else None
            if rel is not None and rel.startswith(NOT_CODE):
                continue
            dirty.append(path)
    return GitState(sha or None, source, prefix, sorted(dirty),
                    allow_dirty=env.get("DATAVERSE_ALLOW_DIRTY", "0") == "1")


def check_reproducible(state: GitState, dry_run: bool) -> list[str]:
    """Raise :class:`NotReproducible` for a real deposit that could not be rebuilt from a
    commit; return warnings to print otherwise."""
    warnings = []
    if state.sha is None:
        msg = ("cannot tell which commit built this version (no GITHUB_SHA and no git "
               "checkout), so the README could not say how to rebuild it")
        if not dry_run:
            raise NotReproducible(msg + ". Deposit from a git checkout of the repository.")
        warnings.append(msg)
    if state.dirty:
        listed = ", ".join(state.dirty[:10]) + (" ..." if len(state.dirty) > 10 else "")
        msg = (f"{len(state.dirty)} uncommitted change(s) in the pipeline or pipelines/_core "
               f"({listed}); commit {state.sha} would not rebuild this version exactly, "
               "and code/ would not match it")
        if not dry_run and not state.allow_dirty:
            raise NotReproducible(msg + ". Commit and push first, or set "
                                  "DATAVERSE_ALLOW_DIRTY=1 to deposit anyway (the README "
                                  "will say so).")
        warnings.append(msg)
    return warnings


# ── inputs ───────────────────────────────────────────────────────────────────


def load_config(kit_dir: Path) -> dict:
    path = Path(kit_dir) / CONFIG_FILE
    if not path.is_file():
        raise ValueError(f"missing {path} (the inputs to the deposit README)")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg.get("main_table"), str) or not cfg.get("commands"):
        raise ValueError(f"{path}: needs main_table and commands")
    return cfg


def _citation(doc: Mapping) -> dict:
    return {f["typeName"]: f for f in doc["datasetVersion"]["metadataBlocks"]["citation"]["fields"]}


def _plain(text: str) -> str:
    text = re.sub(r"<br\s*/?>|</p>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def describe(key: str, overrides: Mapping[str, str]) -> str:
    for prefix, text in [*overrides.items(), *DEFAULT_DESCRIPTIONS]:
        if key == prefix or (prefix.endswith(("/", "-")) and key.startswith(prefix)):
            return text
    return "A file of this dataset."


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def count_rows(path: Path) -> int | None:
    """Data rows of a CSV (the header is not counted; quoted line breaks are handled)."""
    if Path(path).suffix.lower() != ".csv":
        return None
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    with Path(path).open(newline="", encoding="utf-8", errors="replace") as fh:
        n = sum(1 for _ in csv.reader(fh))
    return max(n - 1, 0)


def _order(key: str) -> tuple:
    top = key.split("/", 1)[0] if "/" in key else ""
    rank = {"": 0, "data": 1, "documentation": 2, "quality": 3, "code": 4}.get(top, 5)
    return (rank, GENERATED.index(key) if key in GENERATED else 9, key)


def _md(text: str) -> str:
    return text.replace("|", "\\|")


# ── the two files ────────────────────────────────────────────────────────────


def _p(*sentences: str) -> str:
    """One paragraph from short sentences."""
    return " ".join(sentences)


def render(kit_dir: Path, files: Sequence[DepositFile], state: GitState) -> dict[str, str]:
    """Return ``{"README.md": text, "LICENSE-data.md": text}`` for this deposit."""
    kit_dir = Path(kit_dir)
    doc = json.loads((kit_dir / "dataset.json").read_text(encoding="utf-8"))
    cfg = load_config(kit_dir)
    fields = _citation(doc)
    title = fields["title"]["value"]
    descriptions = [_plain(d["dsDescriptionValue"]["value"])
                    for d in fields.get("dsDescription", {}).get("value", [])]
    colorado = disclaimer.contains("\n".join(descriptions))
    descriptions = [d for d in descriptions if not disclaimer.contains(d)]
    lic = doc["datasetVersion"].get("license") or {
        "name": "CC BY 4.0", "uri": "http://creativecommons.org/licenses/by/4.0/"}
    overrides = cfg.get("files", {})
    main = cfg["main_table"]
    code = sorted((f for f in files if f.category == deposit_code.CATEGORY), key=lambda f: f.key)
    keys = sorted({f.key for f in files if f.category != deposit_code.CATEGORY} | set(GENERATED),
                  key=lambda k: (_order(k)[:2], k != main, k))
    pipeline = Path(kit_dir).resolve().parent.name
    code_rows = _code_rows(code, pipeline)
    code_license = deposit_code.license_name((f.key, f.path) for f in code) or "MIT License"
    data_files = sorted((f for f in files if f.category == "Data"),
                        key=lambda f: (f.key != main, _order(f.key)))
    sha = state.sha or "UNKNOWN"
    code_url = f"{REPO_URL}/tree/{sha}/{state.prefix}"

    r: list[str] = [f"# {title}", ""]
    for d in descriptions:
        r += [d, ""]
    r += [_p("This file was written by the deposit script for this version.",
             "It is not edited by hand."), ""]

    r += ["## How to cite", "",
          _p("Use the citation shown on this dataset's page.",
             "It has the DOI and the version number.",
             "Cite the version you used, because the data change from one version to the next.",
             "Please also credit the original sources (see `LICENSE-data.md`)."), ""]

    r += ["## What is in this dataset", "",
          "The files keep their folders when you download the whole dataset.", "",
          "| File | What it is |", "| --- | --- |"]
    for key in keys:
        text = describe(key, overrides)
        if key == main and key not in overrides:
            text = "The main table."
        r.append(f"| `{_md(key)}` | {_md(text)} |")
    r += [f"| `{_md(key)}` | {_md(text)} |" for key, text in code_rows]
    r.append("")

    r += ["## Load the main table", "",
          f"The main table is `{main}`. In Python, with pandas:", "",
          "```python", "import pandas as pd", "",
          f'df = pd.read_csv("{main}", low_memory=False)', "```", "",
          "In R:", "", "```r", f'df <- read.csv("{main}")', "```", "",
          _p("Change the path to where you saved the file.",
             "Some ID columns have leading zeros.",
             "The data dictionary says which ones; read them as text to keep the zeros."), ""]

    r += ["## Before you use the data", "",
          _p("Read `documentation/data-dictionary.md` first.",
             "It explains each column and its units, and it lists the known limits of the data.",
             "The `quality/` folder has the results of the checks run on this version."), ""]

    r += ["## Data files in this version", "",
          _p("Check a download against these SHA-256 checksums.",
             "Rows do not count the header line."), "",
          "| File | Rows | SHA-256 |", "| --- | --: | --- |"]
    for f in data_files:
        n = count_rows(f.path)
        rows = "" if n is None else f"{n:,}"
        r.append(f"| `{_md(f.key)}` | {rows} | `{sha256(f.path)}` |")
    if not data_files:
        r.append("| (none) | | |")
    r.append("")

    if code:
        folders = [k for k, _ in code_rows if k.endswith("/")]
        r += ["## The code", "",
              _p("`code/` holds the code that built this version, exactly as git tracks it",
                 f"at commit `{sha}`:",
                 f"the pipeline (`code/{pipeline}/`) and the shared library it is built on",
                 f"(`code/{deposit_code.CORE}/`), side by side as in the project's repository,",
                 "so the pipeline's link to the library works in a download.",
                 *(["It also holds the files of other folders the code reads:",
                    ", ".join(f"`{k}`" for k in folders
                              if k not in (f"code/{pipeline}/", f"code/{deposit_code.CORE}/"))
                    + "."]
                   if len(folders) > 2 else []),
                 "The pipeline's outputs are not repeated there: they are `data/` and",
                 "`quality/`."), "",
              _p(f"The code is under the {code_license} (`code/LICENSE`).",
                 *([f"This dataset's {lic['name']} license covers the data and the",
                    "documentation, not the code."]
                   if lic["name"] not in code_license else [])), ""]
    r += ["## How to rebuild this version", ""]
    if state.sha is None:
        r += ["**Warning:** the commit was not known when this version was deposited.", ""]
    if state.dirty:
        r += [_p("**Warning:** this version was deposited from a copy of the code with changes",
                 "that were not committed, so the commit below may not rebuild it exactly.",
                 "Changed files:"), ""]
        r += [f"- `{_md(p)}`" for p in state.dirty] + [""]
    if code:
        r += [_p("You need uv (https://docs.astral.sh/uv/).",
                 "Download the whole dataset, so the folders are kept, then run:"), "",
              "```bash",
              f"cd code/{pipeline}",
              "uv sync --locked --extra dev",
              "uv run pytest -q",
              *cfg["commands"],
              "```", ""]
        if cfg.get("key"):
            r += [cfg["key"], ""]
        r += [_p(f"The rebuilt files land in `code/{pipeline}/`:",
                 "`data/` here is `data/processed/` there, `documentation/` is `docs/`,",
                 "`documentation/reference-tables/` is `data/lookups/`, and `quality/` is",
                 "`data/audit/`."), "",
              "The same code is in the project's repository:", ""]
    else:
        r += [_p("The code is not in this dataset.",
                 f"It is in the project's repository, under the {code_license}."), ""]
    r += [f"- Commit: `{sha}`",
          f"- The pipeline at that commit: {code_url}", "",
          ("To rebuild from there instead, you need git and uv:" if code else
           "You need git and uv (https://docs.astral.sh/uv/). Then run:"), "", "```bash",
          f"git clone {REPO_URL}.git",
          "cd co-water-data",
          f"git checkout {sha}",
          f"cd {state.prefix}",
          "uv sync --locked",
          *cfg["commands"],
          "```", ""]
    if not code:
        if cfg.get("key"):
            r += [cfg["key"], ""]
        r += [_p("The rebuilt files land in the repository's folders:",
                 "`data/` here is `data/processed/` there, `documentation/` is `docs/`,",
                 "`documentation/reference-tables/` is `data/lookups/`, and `quality/` is",
                 "`data/audit/`."), ""]
    r += [_p("The sources revise their data.",
             "A rebuild on a later day can differ from this version.",
             "The checksums above tell you whether a file is the same."), ""]

    lines: list[str] = [
        "# License and terms of use", "",
        f"## This dataset: {lic['name']}", "",
        _p("The files in this dataset" + (", except those in `code/`," if code else ""),
           f"are released under {lic['name']} ({lic.get('uri', '')}).",
           "You may share and adapt them for any purpose if you give credit.",
           "Cite this dataset (see the citation on its page) and the original sources."), "",
        _p("This license covers our compilation: the selection, cleaning, documentation and",
           "checks. It does not take away any rights or duties that come with the source data,",
           "described below."), "",
        "## The source data", ""]
    pd_sources = cfg.get("public_domain_sources", [])
    if pd_sources:
        lines += ["Data from these U.S. federal agencies are in the U.S. public domain:", ""]
        lines += [f"- {s}" for s in pd_sources] + [""]
    if colorado:
        lines += [_p("Data from the State of Colorado (the Colorado Division of Water Resources,",
                     "the Colorado Decision Support Systems, and data.colorado.gov) are published",
                     f"under the State's Terms of Service ({disclaimer.TERMS_URL}).",
                     "The terms require this disclaimer, quoted word for word:"), "",
                  disclaimer.as_markdown(), ""]
    for note in cfg.get("license_notes", []):
        lines += [note, ""]
    lines += ["`data/provenance.csv` records the source and license of each piece of the data.",
              "", "## The code", ""]
    if code:
        lines += [_p(f"The code in `code/` is not covered by {lic['name']}.",
                     f"It is under the {code_license}; the full text is `code/LICENSE`.",
                     f"The same code is in the project's repository: {code_url}"), ""]
    else:
        lines += [_p("The code that builds this dataset is not part of it.",
                     f"It is in the project's repository under the {code_license}: {code_url}"),
                  ""]
    return {README: "\n".join(r), LICENSE: "\n".join(lines)}


def _code_rows(code: Sequence[DepositFile], pipeline: str) -> list[tuple[str, str]]:
    """The file-list rows for ``code/``: one per folder (with its file count), not per file."""
    counts: dict[str, int] = {}
    for f in code:
        parts = f.key.split("/")
        group = f.key if len(parts) == 2 else f"{parts[0]}/{parts[1]}/"
        counts[group] = counts.get(group, 0) + 1
    rows = []
    for group in sorted(counts, key=lambda g: (g != f"code/{pipeline}/",
                                               g != f"code/{deposit_code.CORE}/", g)):
        n = f"{counts[group]:,} file{'s' if counts[group] != 1 else ''}"
        if group == f"{deposit_code.LABEL}/LICENSE":
            text = "The license for the code in `code/`."
        elif group == f"code/{pipeline}/":
            text = (f"The pipeline's code at this version's commit ({n}): source, tests, "
                    "notebooks, `pyproject.toml`, `uv.lock`, and its README.")
        elif group == f"code/{deposit_code.CORE}/":
            text = f"The shared library the pipeline is built on ({n})."
        else:
            text = f"Files from the project's `pipelines/{group[5:-1]}/` that the code reads ({n})."
        rows.append((group, text))
    return rows


def write(kit_dir: Path, files: Iterable[DepositFile], out_dir: Path, *, dry_run: bool,
          env: Mapping[str, str] | None = None) -> tuple[list[DepositFile], list[str]]:
    """Check the commit, write README.md and LICENSE-data.md to ``out_dir`` and return them
    as deposit files (at the dataset's top level) with any warnings."""
    env = os.environ if env is None else env
    files = list(files)
    kit_dir = Path(kit_dir)
    state = git_state(kit_dir.parent, env, deposit_code.code_extra(kit_dir))
    warnings = check_reproducible(state, dry_run)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for name, text in render(kit_dir, files, state).items():
        path = out_dir / name
        path.write_bytes(text.encode("utf-8"))
        made.append(DepositFile(name, path, "Documentation"))
    return made, warnings


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    kit_dir = out_dir = None
    dry_run = False
    while argv:
        arg = argv.pop(0)
        if arg == "--kit-dir":
            kit_dir = Path(argv.pop(0))
        elif arg == "--out":
            out_dir = Path(argv.pop(0))
        elif arg == "--dry-run":
            dry_run = True
        else:
            print(f"unknown argument: {arg}", file=sys.stderr)
            return EXIT_REFUSED
    if kit_dir is None or out_dir is None:
        print("usage: deposit_readme.py --kit-dir DIR --out DIR [--dry-run] < files.tsv",
              file=sys.stderr)
        return EXIT_REFUSED
    files = []
    for line in sys.stdin.read().splitlines():
        if line.strip():
            key, path, category = line.split("\t")[:3]
            files.append(DepositFile(key, Path(path), category))
    try:
        _, warnings = write(kit_dir, files, out_dir, dry_run=dry_run)
    except NotReproducible as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
