# Access & scopes for tracking `CUPIDS-Lab/co-water-data` on GitHub

This is the checklist for giving people and automation enough access to track this project's work on GitHub. Plans live in issues, and the org Project board mirrors them (`docs/planning/PROJECT-MANAGEMENT.md`). Read it before scripting against the board, because the most common failure — Projects living at org scope, not repo scope — is invisible until a step silently can't run. Nothing here is destructive; granting more access only unlocks more of the chain (issues -> issues+Project -> wiki).

> The `seed-github.sh` script and its `engagement-sync.json` manifest, which projected a `ROADMAP.md` checklist onto issues, were retired on 2026-12-09 (#90): issues are now the source of truth, so there is nothing to project. The board is kept current by the `project-board-sync` workflow (`.github/workflows/README.md`).

> **Status for this repo (2026-06-18):** Issues, Projects, and Wiki are all **enabled**. The `gh` token in use has `repo` (issues, labels, milestones, wiki push) but **not** `project`/`read:project`, so the Project board step needs the one-time refresh below. The wiki is enabled but **empty** — create its first page in the browser before the first push.

## Repo settings (do these in the `CUPIDS-Lab/co-water-data` UI)

Enable **Issues** under Settings -> Features, because issues are where this project's plans live. Enable the **Wiki** under Settings -> Features **and create its first page in the browser** before any `git push`, because `<repo>.wiki.git` does not exist as a pushable repo until that first page initializes it. For CI automation, set Settings -> Actions -> General -> Workflow permissions to **Read and write** and tick **Allow GitHub Actions to create and approve pull requests**, so a workflow-driven sync can open issues and PRs.

## `gh` CLI scopes (the simplest path)

Authenticate once, then add the Projects scope, because a fresh `gh auth login` does not include it and the Project steps will be skipped without it:

```bash
gh auth login
gh auth refresh -s project,read:project,repo
gh auth status   # verify: the line "Token scopes:" should list project, read:project, repo
```

A `repo`-scoped classic token created through `gh` can also push the wiki, which matters because not every token type can (see below).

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

## Wiki-specific notes

The wiki is a **separate git repo** at `https://github.com/CUPIDS-Lab/co-water-data.wiki.git`, editable by repo collaborators only. It must be enabled **and** have its first page created in the UI before a push works, and the pushing credential must be a classic PAT or `gh` (fine-grained PATs cannot push wikis).

## Project-specific notes

The `Colorado Environmental Data Hub` Project is created at the owner `CUPIDS-Lab` scope, so the credential needs the org/user Projects grant described above even though the issues live in the repo. The `project-board-sync` workflow adds every issue and PR to the board and sets **Status**; it is a no-op until the `PROJECT_TOKEN` secret exists. **Priority, Size and Level** are set by hand on the board by someone with the Projects grant. See `PROJECT-MANAGEMENT.md` for the fields and views.
