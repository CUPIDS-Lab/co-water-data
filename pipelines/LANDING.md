# Landing a pipeline

The ordered, **one-PR** procedure for taking a built data-liberation pipeline from a
working directory to a registered, tested, tracked dataset on `main`. It exists
because the first four pipelines landed four different ways — one was bundled
invisibly into a governance PR (#37), one swept another agent's untracked files
(#45→#46), one registered its CI row before its code and reded `main` (#47→#48). See
`docs/audits/after-action/2026-06-23-pipeline-deployments-aar.md` §4.4–4.5.

Follow this and a pipeline lands as a single, reviewable, correctly-ordered,
issue-closing PR.

## 0. Before you start

- There is a tracking issue for the pipeline (a sub-issue of the water/climate epic
  #7). If not, open one first.
- Work in an **isolated worktree off freshly-fetched `origin/main`** and stage
  **explicit paths** — never `git add -A` (see the repo `AGENTS.md` → *Working in a
  shared tree with other agents*):
  ```bash
  git fetch && git worktree add -b data/<name>-pipeline /tmp/<name> origin/main
  ```

## 1. Build the pipeline (its own directory)

Stamp from the closest sibling under `pipelines/<name>/`:
`src/<module>/` (schema · config · sources · fetch · clean · audit · stations ·
provenance · parsers/ · pipeline CLI) · `tests/` (offline, fixtures from trimmed
real responses) · `data/lookups/` (the committed seed) · `docs/` · `pyproject.toml`
· `README.md` · `AGENTS.md` · `notebooks/` · a `.gitignore` covering
`*.requests-cache.sqlite*`, `dwr_api.json`, `*.api.json`, `.venv/`, `data/{original,processed,audit}/*`.

Verify offline before going further:
```bash
cd pipelines/<name> && uv sync && uv run pytest -q
uv run python -m <module>.pipeline --mode demo --fresh
```

## 2. CI — nothing to edit

The CI matrix is **auto-discovered** from `pipelines/*/pyproject.toml`
(`.github/scripts/discover-pipelines.sh`); a new `pipelines/<name>/` with a
`pyproject.toml` and a `src/<module>/` is tested + monthly-refreshed automatically.
Do **not** hand-edit a matrix row (that ordering hazard is gone). CI also gates the
README test count — keep `N tests` in the README accurate (or omit the number).

## 3. Dataverse kit

Add `pipelines/<name>/dataverse/` (stamp a sibling): `dataset.json` (domain title /
description / keywords), `deposit-readme.json` (the main table, the live rebuild command, the
API-key note, the public-domain sources and license notes for the generated `README.md` and
`LICENSE-data.md`, #79), `DEPOSIT.md`, `deposit-dataverse.sh`, `deposit_dataverse.py`, and
`persistent-id.txt` with **empty** `persistentId:` / `server:` lines. The two scripts are thin
wrappers over `co_pipeline_core.dataverse` and `pipelines/_core/scripts/dataverse-deposit.sh`
(#200), which set the shared layout (data, documentation, and the code under `code/`, #79 and
#234): change them only to exclude a sub-folder or add a folder (`dwr-reference` adds its boundary
archive). If the code or its tests read another pipeline's files (the shared DWR reference tables
through `co_pipeline_core.reference`, a sibling's seed), list those paths under `code_extra` in
`deposit-readme.json`, so `code/` rebuilds on its own (`pipelines/_core/README.md`). Never stamp a sibling's filled-in
`persistent-id.txt`: that would version the sibling's dataset. The first deposit (`--create`) is
a person's step after landing, tracked in its own issue.
Validate: `DRY_RUN=1 uv run python dataverse/deposit_dataverse.py --no-publish` and
`DRY_RUN=1 bash dataverse/deposit-dataverse.sh --no-publish` (CI runs both).

**Republishing State of Colorado data (DWR / CDSS / data.colorado.gov)?** The State's
[Terms of Service](https://dwr.state.co.us/Tools/TermsOfUse.htm) require its disclaimer
**verbatim** (#92). Paste `co_pipeline_core.disclaimer.as_markdown()` into a
`## State of Colorado data disclaimer` section of the README **and** the data dictionary,
add `disclaimer.TEXT` as a second `dsDescription` value in `dataset.json`, and copy
`tests/test_disclaimer.py` from `streamflow` so CI fails if the text is dropped or reworded.

**Records that name people (well permits, wells, structures, water rights, dam safety)?**
Publish person-free columns only (#93, `docs/governance/GOVERNANCE.md` §Personal information
in public agency records). Request columns explicitly (`fields=` on DWR REST, `$select=` on
Socrata) so owner and contact columns never reach `data/original/`; keep authoritative ID numbers
(WDIDs, permit and receipt numbers, well, parcel and site IDs) as the agency publishes them,
not dropped or hashed; keep `structureName` only
for non-well structures; round well coordinates to 0.01° and publish `coord_precision_deg`;
and add the offline test that rule 6 there describes. Never put an unredacted raw file under
`pipelines/<name>/data/`. Use `co_pipeline_core.personal_info` (#115) rather than writing your
own: wrap each fetch column list in `personal_info.check_fields(...)`, call
`generalize_coords(df, exempt=...)` in `clean`, report `single_well_cells(df)` in the audit, and
copy `pipelines/_core/templates/test_personal_info.py` into `tests/`, filling in its marked lines.

## 4. Register the pipeline across the repo docs

Registration is a **projection** — the repo's prose must agree with the built state.
Update each of these (grep the count phrases afterward to confirm none are stale):

- [ ] `README.md` — add a row to the `## The pipelines` table; bump the pipeline count.
- [ ] `pipelines/README.md` — add the pipeline's detailed bullet under *The pipelines in detail*; add its box and source arrows to `docs/diagrams/pipelines.mmd` and re-render `pipelines.svg` (see `docs/diagrams/README.md`).
- [ ] `AGENTS.md` — add to the "N are built" list (Where things are + How we work).
- [ ] **Issues, not a roadmap file** — the PR closes the pipeline's issue (`Closes #NN`), which is a sub-issue of its epic (#7 water, #104 DWR); file each follow-up (first Dataverse publish, crosswalks, cross-checks) as its own issue with a label and milestone. Plans live in issues (`AGENTS.md` §Where plans live), so there is no roadmap file to update.
- [ ] `CHANGELOG.md` — a `### Added` entry.
- [ ] `docs/responsible-data/data-management-plan.md` — the "(N present)" liberated-datasets bullet.
- [ ] `docs/responsible-data/data-card.md` — add it to the Datasets list + Composition.

(Acceptance for the whole set: `grep -rIn "N are built\|N present"` shows the new
count everywhere, and the new pipeline is named in each file.)

## 5. One PR → CI green → merge → verify

```bash
git add pipelines/<name> README.md AGENTS.md CHANGELOG.md \
        docs/responsible-data/data-management-plan.md docs/responsible-data/data-card.md
git commit -m "Add <name> pipeline (#NN)"   # body ends with: Closes #NN
git push -u origin data/<name>-pipeline
gh pr create --base main --title "Add <name> pipeline (#NN)" --body "...Closes #NN"
```

- One concern per PR — the pipeline + its registration only. Never bundle into a
  docs/governance PR.
- Wait for **all** CI jobs green; then **`git fetch` and verify `origin/main`**
  (the ground moves) and squash-merge.
- `Closes #NN` closes the tracking issue on merge (issue rule: *closed when built +
  registered*; the first Dataverse publish is tracked separately by #36).
- Clean up: delete the remote branch and `git worktree remove`.

## 6. After merge

- Confirm `origin/main` shows the pipeline tracked, in CI (the `discover` job lists
  it), and registered (the doc counts match).
- If anything in steps 3–4 was deferred, the tracking issue stays open with the
  residue named — never a silent gap.
