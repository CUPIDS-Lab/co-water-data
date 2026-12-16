# Contributing to Colorado Water Data Hub

Thanks for working on the Colorado Water Data Hub. This guide explains how to make changes here in a way that keeps the project reproducible, legible, and safe for the data it holds. Read `AGENTS.md` for the non-negotiables and `CODE_OF_CONDUCT.md` for community norms before you start. New contributors: the two `good-first-issue` catalog-hardening tasks ([#2](https://github.com/CUPIDS-Lab/co-water-data/issues/2), [#3](https://github.com/CUPIDS-Lab/co-water-data/issues/3)) are a good first landing.

## Students start here (INFO 4871/5871, Spring 2027)

The course plan is tracked in [#77](https://github.com/CUPIDS-Lab/co-water-data/issues/77). The class has fewer than 20 students, so each student or pair owns one pipeline or one issue. In week 1:

1. **Accept the collaborator invitation** to `CUPIDS-Lab/co-water-data`. You will push branches to this repository and open pull requests from them. Do not fork it.
2. **Register your own free CDSS API key** and keep it to yourself (see [Your CDSS API key](#your-cdss-api-key) below). There is no shared course key.
3. **Set up the pipeline you own** ([Environment setup](#environment-setup)) and run its tests. The tests are offline and need no key. The quickest route is a GitHub Codespace (**Code → Codespaces → Create codespace on main**), which comes with Python and uv installed; see [One-command environment](#one-command-environment-codespace-or-dev-container).
4. **Pick up your issue** from the [issue list](https://github.com/CUPIDS-Lab/co-water-data/issues) or the [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1), and make changes on a branch ([Branch, PR, and review workflow](#branch-pr-and-review-workflow)).

Student work runs in three lanes. Each has an issue form that asks for what a reviewer needs and states the lane's rules. The forms label each issue `type:data` and `good-first-issue`, so the [`good-first-issue`](https://github.com/CUPIDS-Lab/co-water-data/labels/good-first-issue) list is the pool of open lane work.

- **[Adopt a gage or station](https://github.com/CUPIDS-Lab/co-water-data/issues/new?template=adopt-station.yml):** check one streamflow station's class, metadata and story use ([#127](https://github.com/CUPIDS-Lab/co-water-data/issues/127)). Decide from the station page, the map location and the full name together, never from the name alone. Record the result as a row in `pipelines/streamflow/data/lookups/station_class_review.csv` and regenerate the seed with `scripts/build_sites_seed.py`; never edit `sites.csv` by hand.
- **[Adopt a source](https://github.com/CUPIDS-Lab/co-water-data/issues/new?template=adopt-source.yml):** verify a `needs_followup` catalog source, add `match_hosts`, fill a thin catalog cell, or record a source's key requirement or rate limit. The catalog JSON is never edited in place: your change goes in a new dated vintage in `catalog/vintages/`.
- **[Reproduce a story](https://github.com/CUPIDS-Lab/co-water-data/issues/new?template=reproduce-story.yml):** compute a number from a published Colorado water story with a pipeline and compare it with the story, in a short notebook. The Palisade low-flow story is the model.

## Environment setup

Reproducibility starts with a pinned environment so that another person — or another agent — gets the same results from the same inputs. The Hub uses **`uv`**, and each liberation pipeline under `pipelines/<name>/` is **self-contained** with its own pinned lockfile. Set up the pipeline you're working on, not the whole repo:

```bash
git clone https://github.com/CUPIDS-Lab/co-water-data.git
cd co-water-data/pipelines/reservoir-storage

uv sync                 # creates .venv from uv.lock — exact pinned versions
uv run pytest           # confirm the package + tests pass in the clean env
```

### One-command environment (Codespace or Dev Container)

The repository has a [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json): the official Dev Containers Python 3.12 image plus a pinned uv (`uv==0.13.14`, installed with `pipx` when the container is created). Open it either way:

- **GitHub Codespace:** on the repository page, **Code → Codespaces → Create codespace on main** (or on your branch).
- **Local Dev Container:** with Docker and VS Code's Dev Containers extension, open the clone and run **Dev Containers: Reopen in Container**.

Creating the container does not install any pipeline (there are fifteen projects, each with its own lockfile). Set up the one you work on, from the repository root:

```bash
cd pipelines/<name> && uv sync --locked --extra dev && uv run pytest -q
```

`<name>` is a folder under `pipelines/`, such as `streamflow` or `_core`. `--locked` stops with an error instead of changing `uv.lock`, and `--extra dev` adds the test tools. The container holds no secrets: to run a live pull, put your own key in the git-ignored `.env` or `dwr_api.json` as described in [Your CDSS API key](#your-cdss-api-key). If Codespaces is not available to your account, use the local Dev Container or the plain uv setup above; the commands are the same.

`uv sync` is the reproducibility contract: it installs the exact versions in `uv.lock`. If you add or upgrade a dependency, run `uv add <pkg>` (or edit `pyproject.toml`) **and commit the updated `uv.lock` in the same change**, so the lock and the code never drift apart. Do not rely on packages that only exist on your machine. The catalog itself needs no environment — it's a JSON file you can read directly.

## Branch, PR, and review workflow

Contributors, students included, are collaborators on this repository: clone it, push your branch to it, and open the pull request from that branch. Forks are not used. A branch in the repository runs the same CI as everyone else's, and a reviewer can check it out without adding a remote.

```bash
git switch main && git pull                         # start from the current main
git switch -c data/<your-slug>                      # one branch per change
# ...edit, then stage the files you changed by name (not `git add .`)...
git add pipelines/<name>/src/<pkg>/clean.py
git commit                                          # say why, not only what
git push -u origin data/<your-slug>                 # then open the PR on GitHub
```

Work on a branch named for the change, following the repo's convention of a kind prefix: `data/<slug>` for dataset work, `docs/<slug>` for documentation, `scaffold/<slug>` for structure, `fix/<slug>` for corrections (e.g. `data/2026-q3-reservoir-refresh`). Never commit directly to `main`. Open a pull request early, even as a draft, so others can see where the work is going before it hardens. `.github/CODEOWNERS` routes each path to the role responsible for it, so request a review from the owner of the files you touched. Merge a PR only when its CI is green. The rule on `main` ("Protect main") blocks deletion and force pushes only: since 2026-12-16 it no longer requires a pull request, so that the scheduled snapshot jobs can commit their daily and monthly files. Pull requests are therefore a convention here, not a lock. Nothing stops a direct push to `main`, so don't make one. Use `.github/PULL_REQUEST_TEMPLATE.md`. Keep PRs small and focused on one concern — a reviewer can reason about a tight change but not a sprawling one. Delete nothing on someone else's branch, and don't push to a branch you didn't create without asking its author.

## Your CDSS API key

Most pipelines read Colorado DWR / CDSS data from the DWR REST API (`https://dwr.state.co.us/Rest/GET/api/v2/`). Without a key, DWR allows about 1,000 requests and 600,000 rows a day per address, and answers HTTP 403 once that is spent. A classroom on one campus network can use that up in minutes, so **each person uses their own key**. There is no shared course key.

- **Get one (free).** Open the DWR REST help page, `https://dwr.state.co.us/Rest/GET/Help`, register for an account and sign in. Your API key is shown on that page once you are signed in.
- **Keep it out of git.** Put it in a `.env` file at the repository root (git-ignored), starting from [`.env.example`](.env.example):

  ```bash
  cp .env.example .env        # then fill in CDSS_API_KEY=... in .env
  set -a; source .env; set +a # load it into this shell before you run a pipeline
  ```

  The pipelines read `CDSS_API_KEY` from the environment. They also accept a git-ignored `dwr_api.json` (`{"CDSS_API_KEY": "..."}`) in the pipeline folder or the repository root. The key travels in an HTTP `Token` header, never in a URL, so it doesn't end up in logs, provenance files or cached responses.
- **Never commit it**, paste it into a notebook cell, an issue, a PR or a chat, or share it with a classmate. Before you push, check `git diff --staged` for it. If a key leaks, regenerate it from your DWR account and tell the instructor.
- **You don't need it for tests.** `uv run pytest` and `--mode demo` are offline, and so are the checks CI runs on a PR. The monthly refresh uses the repository's own secret, not yours.
- **Keep live pulls small.** Your key has its own daily limit. Use a pipeline's sampling options (for example `--sites`, `--water-districts`) while you develop, and leave full statewide pulls to the monthly CI refresh.

## Commit messages explain WHY

Write commit messages that explain the reasoning behind a change, not just the mechanics of it — the diff already shows *what* changed, so the message should capture *why* it changed and what tradeoff was accepted. A future maintainer reading `git log` should understand a filtering rule or a definition choice without having to reconstruct it. For non-obvious design or data decisions, also add a dated entry to `decision-log.md`; the commit explains the change, the decision log explains the project's choices over time.

## The pipeline is the shared artifact

The thing this project shares is the **re-runnable, text-based pipeline**, not a cleaned snapshot of the data. When an upstream source re-releases, sharing only the cleaned output guarantees redoing the work every vintage; sharing the pipeline means the next person regenerates the result — which is exactly how the **monthly CI refresh** works (a full rebuild that self-heals upstream revisions). Keep pipeline definitions legible to the subject-matter experts who need to read them, not only to developers, and treat each pipeline's derived data (its own `data/processed/`) as reproducible output rather than a source of truth.

## Notebooks are thin; logic lives in the package

Notebooks are playgrounds, not products. Each pipeline is **thin notebooks over a tested `src/<pkg>/` package** (`pipelines/reservoir-storage/` is the reference shape): explore in the notebook, then package the reusable parts into the `src/` module at the exploration boundary, so the project's logic lives in code that can be tested and re-run. Notebook outputs are stripped automatically by the repo's `.gitattributes` `nbstripout` filter — run `nbstripout --install` once per clone to activate it (clones without it simply skip stripping, no error), and check that no outputs snuck into the diff before you push.

## Keep secrets and sensitive data out of the repo

Credentials, tokens, and raw sensitive data never belong in version control, including inside notebook cells and their outputs. Read configuration and secrets from the environment or a git-ignored `.env` (or a pipeline's git-ignored `dwr_api.json`), and keep `.env.example` free of real values (API keys like `CDSS_API_KEY` or `DATAVERSE_API_TOKEN` are referenced by name, never inlined). See [Your CDSS API key](#your-cdss-api-key). Public agency records can name private people (well owners, dam owners, State staff): never fetch or commit their personal columns, and follow the access tiers and personal-information rules in `GOVERNANCE.md`.

## Discoverability is a feature

A data portal is poor at connecting people, so the burden of making this project and its contributors findable falls on its documentation. When you add a capability, update `README.md`, the relevant role in `ROLES.md`, and the schema in `DATA-DICTIONARY.md` (and the pipeline's own `docs/data-dictionary.md`) so the next person can find and reuse what you built. Treat documentation that has fallen behind the code as a bug.

## Working together

How the project coordinates the people who work on it (today the PI and the CUPIDS Lab undergraduate team, and any partner organization that joins later) without the coordination becoming heavier than the work. `docs/governance/CHARTER.md` says what we agreed; `docs/governance/GOVERNANCE.md` says who may touch what.

### Joining and leaving

Joining, contributing and leaving should all be deliberate.

- **Joining:** agree what the person or partner will work on, grant the right access tier from `GOVERNANCE.md`, walk them through the shared definitions in `CHARTER.md` and this guide, and name their point of contact.
- **Contributing:** keep the agreed cadence, share results and credit, and raise problems early through the remedy path in `GOVERNANCE.md`.
- **Leaving:** settle data retention (any Restricted-tier copy they hold is deleted per `GOVERNANCE.md`), honor any attribution still owed, and record what survives in `CHARTER.md`.

If a partner organization joins, a short memorandum of understanding should cover: no publishing findings about the partner's domain before joint interpretation (`CHARTER.md`, "Collaborative interpretation"); attribution, agreed before publication; that the catalog and liberated datasets are public while Restricted-tier data is never redistributed; and which access tier, retention terms and license apply to shared data.

### Cadence and coordinator

- **Cadence:** a planning check-in each semester (scope for the term, who takes which tasks). Between meetings, questions and decisions run through GitHub issues, which are the source of truth. A decision that affects a contributor or partner goes to their named contact before it lands.
- **Coordinator:** the project manager in `docs/governance/ROLES.md` owns the working relationships, runs the cadence and decides when something needs deciding. Today that is Brian Keegan, PI (@brianckeegan; contact in the [README](README.md#contact)).

### Inclusive meetings and contribution

Meetings are one way to take part, not the only one, so nobody has to be in the room (or on the call) at a particular hour to count.

- **Materials in advance.** The agenda and anything to be decided (a draft rule, a PR, a data question) go on the relevant issue at least two working days before the meeting.
- **Notes and captions.** Video calls run with live captions. Notes go on the issue within two working days: decisions, who owns what, and open questions. A decision that affects the data is also logged in `docs/reference/decision-log.md`.
- **Written input counts the same.** A comment on the issue or PR before the decision weighs like something said in the meeting. Nothing that changes the data, a shared definition or a partner's commitments is settled in a meeting without a chance to respond in writing afterward.
- **More than one way to speak.** Use the chat and the issue thread alongside voice; the facilitator invites quieter participants before closing a topic.
- **Accessible materials.** Share documents as searchable text a screen reader can read (Markdown or the rendered docs), not images of text; define acronyms on first use or link the [glossary](docs/reference/GLOSSARY.md); give figures alt text.
- **Ask, don't assume.** At the start of each term, the coordinator asks each participant what they need to take part (captions, a different meeting time, another format, more lead time) and adjusts.

**Tell us what you need.** If any part of this project is hard for you to use or take part in, open an issue or write to the coordinator. Email is fine if you'd rather not raise it publicly; requests are handled privately and are never a reason to exclude anyone. Unresolved concerns follow the remedy path in [`GOVERNANCE.md`](docs/governance/GOVERNANCE.md#remedy-and-escalation).

### Reporting from the data

When you publish or report from the data, follow one recipe so the same figure isn't described three incompatible ways: name the dataset and its version (or DOI once deposited), the time window, the stations or basins in scope, and the units, and always pair a number with its caveats. The caveats that travel with any public use: the data **describes and compares; it does not predict or establish causation**; provisional agency values can be revised; administrative records describe how water was administered, not the physical state of a stream; and each pipeline's README lists its own known issues. Joint interpretation comes before publication, so domain context catches misreadings before they reach an audience (`CHARTER.md`, "Collaborative interpretation").

## PR checklist

Before requesting review, confirm:

- [ ] Branched from `main` with a kind-prefixed name; the PR describes the change and *why* it was made.
- [ ] Derived data is regenerable from the pipeline's source APIs; nothing under a pipeline's `data/original/` (raw cache) or `data/lookups/` (committed seed) was edited in place.
- [ ] Reusable logic lives in `src/<pkg>/`; notebooks stay thin with outputs stripped.
- [ ] No secrets or sensitive data in the diff (code, config, or notebook outputs); no personal columns from agency records committed.
- [ ] `uv.lock` updated if dependencies changed; `uv run pytest` passes in a clean `uv sync` environment.
- [ ] Docs updated (`README.md`, the relevant `DATA-DICTIONARY.md`, `decision-log.md`, `CHANGELOG.md`) for any user-visible or non-obvious change.
- [ ] The right `.github/CODEOWNERS` reviewer is requested; the branch is pushed to this repository (not a fork) and CI is green.
