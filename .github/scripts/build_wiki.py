"""Generate the GitHub wiki's pages from the repository's README (#88).

The wiki is a read-only mirror: the repository is the source of truth. This script
writes Home.md, Pipelines.md and _Sidebar.md into an output folder, taking the
pipeline table and the "Where things stand" section from README.md and turning
relative links into absolute GitHub links. `wiki-sync.yml` runs it on every push
to main that touches the README and pushes the pages to the wiki; repo-hygiene
runs it on every PR so a README change that breaks it fails early.

    python3 .github/scripts/build_wiki.py OUT_DIR

Standard library only. Exits 1 if a README section it needs is missing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = "https://github.com/CUPIDS-Lab/co-water-data"
BOARD = "https://github.com/orgs/CUPIDS-Lab/projects/1"
ROOT = Path(__file__).resolve().parents[2]

OVERVIEW_ALT = (
    "Diagram: public agencies (Colorado Division of Water Resources, USGS, NRCS, "
    "Reclamation, data.colorado.gov) feed three groups of pipelines: water supply, "
    "weather and water governance. Shared reference tables translate DWR codes for "
    "all three. All three produce tidy tables with provenance and quality checks, "
    "bound for Harvard Dataverse."
)
PIPELINES_ALT = (
    "Diagram of every pipeline and the agency it downloads from, with dotted lines "
    "where a pipeline looks up codes in the shared DWR reference tables."
)


def absolute_links(markdown: str) -> str:
    """Rewrite repo-relative Markdown links as absolute GitHub links."""

    def fix(match: re.Match[str]) -> str:
        text, url = match.group(1), match.group(2)
        if url.startswith(("http://", "https://", "#", "mailto:")):
            return match.group(0)
        kind = "tree" if url.endswith("/") else "blob"
        return f"[{text}]({REPO}/{kind}/main/{url})"

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", fix, markdown)


def section(readme: str, start: str, end: str) -> str:
    """The README text from the line starting with `start` up to `end`."""
    i = readme.find(start)
    if i < 0:
        raise SystemExit(f"build_wiki: README.md has no {start!r}; update build_wiki.py")
    j = readme.find(end, i + len(start))
    if j < 0:
        raise SystemExit(f"build_wiki: README.md has no {end!r} after {start!r}")
    return readme[i:j].strip()


def build(readme: str) -> dict[str, str]:
    status = absolute_links(section(readme, "## Where things stand", "\n## "))
    table = absolute_links(section(readme, "| Pipeline | What it measures", "\n\n"))
    note = (
        f"> **This wiki is a mirror. The [repository]({REPO}) is the source of truth.** "
        "These pages are generated from its README by `.github/scripts/build_wiki.py`; "
        "edits made here are overwritten. Plans and next steps live in the "
        f"[issues]({REPO}/issues) and on the [project board]({BOARD})."
    )
    home = f"""# Colorado Water Data Hub

{note}

Colorado's water data is scattered across state and federal websites, and some of it is disappearing. This project collects it into clean, documented tables and keeps them up to date every month. Every number keeps a record of exactly where it came from, so anyone can check it against the original.

It covers three areas: **water supply** (river flow, snowpack, reservoirs, groundwater, drought index), **weather** (temperature, precipitation, snowfall, wind) and **water governance** (water rights, calls, diversions, wells, dams, irrigated land). It also keeps a hand-checked [source catalog]({REPO}/blob/main/catalog/README.md), each source rated for how likely it is to disappear or end up behind a login or paywall.

![{OVERVIEW_ALT}]({REPO}/raw/main/docs/diagrams/overview.svg)

{status}

## Start here

- [README]({REPO}#readme): what the project is, how to get the data, how to run a pipeline.
- [Pipelines](Pipelines): the datasets, one line each.
- [CONTRIBUTING]({REPO}/blob/main/CONTRIBUTING.md) and [AGENTS.md]({REPO}/blob/main/AGENTS.md): how to work here and the rules that never bend.
- [Glossary]({REPO}/blob/main/docs/reference/GLOSSARY.md): DWR, CDSS, SWE, WDID and the rest.
- [docs/]({REPO}/tree/main/docs): governance, data dictionary, decision log, responsible-data checklists and dated QA records.
"""
    pipelines = f"""# Pipelines

{note}

Each pipeline downloads one kind of Colorado water data from a public agency, keeps the raw copy unchanged, cleans it into a tidy table that records where every row came from, and checks the result. They share one library, [`pipelines/_core/`]({REPO}/blob/main/pipelines/_core/README.md), and a scheduled job reruns them every month. Each pipeline's own README in the repository is the authoritative description of its columns, caveats and how to run it.

{table}

DWR is the Colorado Division of Water Resources; CDSS is its data system. Longer descriptions are in [`pipelines/README.md`]({REPO}/blob/main/pipelines/README.md).

![{PIPELINES_ALT}]({REPO}/raw/main/docs/diagrams/pipelines.svg)
"""
    sidebar = f"""**Colorado Water Data Hub**

This wiki mirrors the repository, which is the source of truth.

- [Home](Home)
- [Pipelines](Pipelines)
- [Repository README]({REPO}#readme)
- [Issues]({REPO}/issues)
- [Project board]({BOARD})
- [Glossary]({REPO}/blob/main/docs/reference/GLOSSARY.md)
- [All docs]({REPO}/tree/main/docs)
"""
    return {"Home.md": home, "Pipelines.md": pipelines, "_Sidebar.md": sidebar}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-3], file=sys.stderr)
        return 2
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, text in build(readme).items():
        (out / name).write_text(text, encoding="utf-8")
        print(f"wrote {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
