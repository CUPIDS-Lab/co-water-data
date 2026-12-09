# Access & scopes for tracking `CUPIDS-Lab/co-water-data` on GitHub

This is the checklist for giving people and automation enough access to track this project's work on GitHub. Plans live in issues, and the org Project board mirrors them (`docs/planning/PROJECT-MANAGEMENT.md`). Read it before scripting against the board, because the most common failure — Projects living at org scope, not repo scope — is invisible until a step silently can't run. Nothing here is destructive; granting more access only unlocks more of the chain (issues -> issues + Project board).

> The `seed-github.sh` script and its `engagement-sync.json` manifest, which projected a `ROADMAP.md` checklist onto issues, were retired on 2026-12-09 (#90): issues are now the source of truth, so there is nothing to project. The board is kept current by the `project-board-sync` workflow (`.github/workflows/README.md`).

> **Status for this repo (2026-12-09):** Issues and Projects are **enabled**. The wiki is a **generated mirror** of the README (#88): docs live in the repository, and the `wiki-sync` workflow overwrites the wiki's pages (it needs the `WIKI_TOKEN` secret). The `gh` token in use has `repo` (issues, labels, milestones) but **not** `project`/`read:project`, so Project board steps need the one-time refresh below.

## Repo settings (do these in the `CUPIDS-Lab/co-water-data` UI)

Enable **Issues** under Settings -> Features, because issues are where this project's plans live. **Wikis** can stay on: the wiki is a generated mirror of the README (#88), and the docs live in the repository. To stop it, turn Wikis off and disable `wiki-sync.yml`. For CI automation, set Settings -> Actions -> General -> Workflow permissions to **Read and write** and tick **Allow GitHub Actions to create and approve pull requests**, so a workflow-driven sync can open issues and PRs.

## `gh` CLI scopes (the simplest path)

Authenticate once, then add the Projects scope, because a fresh `gh auth login` does not include it and the Project steps will be skipped without it:

```bash
gh auth login
gh auth refresh -s project,read:project,repo
gh auth status   # verify: the line "Token scopes:" should list project, read:project, repo
```

A `repo`-scoped classic token created through `gh` covers issues, labels and milestones; the Project board needs the `project` scope on top.

## The Projects-v2 gotcha (most common failure)

Projects v2 live at **organization or user scope, not repository scope**. That single fact is why a token that can create issues all day still cannot touch a board. Whatever credential you use, the Project steps need an explicit org/user Projects grant on top of repo access; when it is absent the script notices it during preflight, prints the fix, and continues at the issues-only tier.

## Choosing a credential

Pick the credential that matches how the automation runs — locally by a person, or in CI:

- **Classic PAT** — needs `repo` (covers issues and wiki) **plus `project`** for Projects, and add `workflow` if it must edit files under `.github/workflows/`. A classic PAT *can* push the wiki.
- **Fine-grained PAT** — needs repository permissions **Issues: Read and write**, **Contents: Read and write**, **Pull requests: Read and write**, and **Metadata: Read**, **plus the organization permission "Projects: Read and write"** for org Projects. Note the sharp edge: **fine-grained PATs cannot push wikis** — use a classic PAT or your `gh` credentials for wiki edits.
- **GitHub App** — needs **Issues / Contents / Pull requests: Read and write** and **Organization Projects: Read and write**, installed on `CUPIDS-Lab/co-water-data` (or its org). Best for shared automation that should not be tied to one person.

## Running automation inside GitHub Actions

The Actions default token can open issues and PRs when the workflow declares a `permissions:` block, but it **cannot modify org Projects v2 and cannot push the wiki**. For those steps, store a classic PAT or GitHub App token as the `PROJECT_TOKEN` repository secret (the name `project-board-sync.yml` reads) (Settings -> Secrets and variables -> Actions) and pass it to the relevant step's environment using the standard `secrets.` Actions reference — written in the workflow's `env:` as a reference to that secret, not inlined here, so this document is never mistaken for an unfilled template token. Use the default token for issue/PR steps and `PROJECT_TOKEN` only for the Project/wiki steps.

## Preflight you can run now

Run this before scripting against issues or the board; it tells you which steps your credential can reach:

```bash
gh auth status                                                   # is the 'project' scope present?
gh repo view CUPIDS-Lab/co-water-data --json hasIssuesEnabled,hasWikiEnabled # are the features on?
gh project list --owner CUPIDS-Lab                                # can you see/create Projects?
```

If any line fails, the sections above give the exact grant to add.

## Wiki (a generated mirror)

The wiki is a **read-only mirror of `README.md`** (#88). Its Home, Pipelines and _Sidebar pages are generated by `.github/scripts/build_wiki.py` and pushed by the `wiki-sync` workflow on every change to the README; anything edited by hand in the wiki is overwritten. Write documentation in the repository instead.

The wiki is a **separate git repo** (`https://github.com/CUPIDS-Lab/co-water-data.wiki.git`) that only a classic PAT or `gh` credential can push (fine-grained PATs and the Actions default token cannot). Store a classic PAT with `repo` scope as the `WIKI_TOKEN` repository secret (Settings -> Secrets and variables -> Actions); until it exists, the workflow only uploads the pages as an artifact.

## Project-specific notes

The `Colorado Water Data Hub` Project is created at the owner `CUPIDS-Lab` scope, so the credential needs the org/user Projects grant described above even though the issues live in the repo. The `project-board-sync` workflow adds every issue and PR to the board and sets **Status**; it is a no-op until the `PROJECT_TOKEN` secret exists. **Priority, Size and Level** are set by hand on the board by someone with the Projects grant. See `PROJECT-MANAGEMENT.md` for the fields and views.
