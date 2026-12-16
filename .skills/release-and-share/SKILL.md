---
name: release-and-share
description: >-
  Read before packaging, publishing, or sharing any output from the Colorado Water Data Hub. Covers
  exporting processed data in open, version-stamped formats with a defined export, applying the access tier from
  GOVERNANCE.md, routing anything touching sensitive traces through the escalation rules, and completing the
  bulletproofing and data-quality checks first. Trigger on "publish," "release," "share data," "export,"
  "Dataverse," "deposit," or "send this out."
---

# Release and share

Package and publish outputs so others can find, trust, and reuse them — and so nothing sensitive or unverified leaves by accident. Get the checks done before anything goes out the door.

Verify before you publish. Complete the `data-bulletproofing-checklist.md` so the numbers reconcile against the source's own totals and surprising results have been double-checked, and run the `data-quality-checklist.md` where the data warrants it. The reservoir pipeline's reconciliation spot-check against each agency's current-storage page is exactly this discipline; shipping unverified figures is how a project loses its credibility in one release.

Package in open, version-stamped formats with a defined export. Release processed outputs in plain-text, version-controllable formats (CSV/Parquet, Markdown, text-based pipeline definitions), stamp each release with a version and date, and provide a defined, scriptable export rather than a hand-assembled snapshot. The shared artifact is the **re-runnable pipeline**, not a one-off cleaned file: anything a hosted tool (Datasette, R2, Quarto) produces must be exportable, and no vendor-locked artifact should be a required dependency. Ship the relevant `DATA-DICTIONARY.md` (and the Data Card) alongside the data so a reader can interpret it.

Apply the access tier and respect the escalation rules. Before publishing, apply the access tier from `GOVERNANCE.md` — the catalog and the person-free liberated datasets are **public**; interim outputs and unredacted agency records with personal columns are **restricted** and never redistributed — and confirm the openness and license you are releasing under (open; MIT).

Deposit for a citable archive. To make a liberated dataset findable and citable, deposit its processed data and documentation to **Harvard Dataverse** for a DOI — each pipeline ships its own kit (e.g. `pipelines/reservoir-storage/dataverse/DEPOSIT.md`), wired into the monthly CI refresh as **draft-only**. Try a `DRY_RUN=1` deposit against `demo.dataverse.org` first; CI never mints a DOI unattended — a deposit stops at a reviewable draft and only publishes when a person runs it with `--publish` (refused in CI), after the bulletproofing checks pass, because a DOI is permanent. Each pipeline has **one** dataset and DOI, recorded in its `dataverse/persistent-id.txt` by a person's first `--create` run; every later deposit adds a **new version** to it, never a new dataset (#200; `pipelines/_core/README.md`). A dataset holds the data, its documentation and the code that built it, in one reader-first layout (`README.md`, `LICENSE-data.md`, `data/`, `documentation/`, `quality/`, #79; and `code/`, #234: the files git tracks in the pipeline and `pipelines/_core` at the deposited commit, side by side, so `cd code/<pipeline> && uv sync --locked --extra dev && uv run pytest -q` works in a download). One DOI and one version history cover both. The code is MIT (`code/LICENSE`), not the dataset's CC BY 4.0. The generated README names the commit and the commands that rebuild the version, and a deposit from uncommitted code is refused, so deposit from committed, pushed code.

Public agency records can name private people. Nothing touching personal information is published on your own authority: route it through the access tiers and the remedy/escalation rules in `GOVERNANCE.md` first, confirm the release carries person-free columns and generalized well coordinates only, and complete the `responsible-data-checklist.md`. Releasing an affordance without its governance is exactly the theater this project refuses to ship.
