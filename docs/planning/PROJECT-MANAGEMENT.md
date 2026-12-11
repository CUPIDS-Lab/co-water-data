# Project management — how we track work on Colorado Water Data Hub

This document explains how the Hub tracks its work, so anyone joining can see what is planned, what is in flight, and who owns it. The short answer: **plans, roadmaps and next steps live in [GitHub issues](https://github.com/CUPIDS-Lab/co-water-data/issues), and the org [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1) is the view across them.** There is no roadmap or next-steps file.

## Issues are the source of truth

Until 2026-12-09 the plan lived in `docs/planning/ROADMAP.md` and `NEXT-STEPS.md`, and a script (`.github/seed-github.sh`) projected that checklist onto issues. The two copies drifted, and the Markdown copy could not be assigned, discussed, linked from a PR, or closed by one. So the direction is now reversed ([#90](https://github.com/CUPIDS-Lab/co-water-data/issues/90); decision log, 2026-12-09):

- **Every plan, roadmap item, next step and follow-up is an issue.** One issue per actionable item, with a definition of done that a reviewer can check.
- **Markdown keeps two kinds of thing only:** *living documentation* (how things work: READMEs, data dictionaries, governance, checklists) and *dated records* (what happened: `docs/audits/`, `CHANGELOG.md`, `docs/reference/decision-log.md`). A dated record is not rewritten to track progress; its footer links the issues that track or resolved its findings.
- **The source-inventory audit in `docs/context/`** stays as a design document. Its open work points to issues.
- **Agents and contributors file issues rather than writing planning docs.** If you find work you won't do now, search open and closed issues, then open one (see "Filing an issue" below). Do not add a "Roadmap", "Next steps" or TODO section to a README.

The retired files are in git history if you need them (`git log --all -- docs/planning/ROADMAP.md`). The `seed-github.sh` script and its `engagement-sync.json` manifest were retired with them, because re-running the script would overwrite issue bodies from a file that no longer exists.

## The flow: issue → milestone → board

Each task is one issue, because an issue is the smallest unit a person can be assigned and held accountable for. Large efforts are **epics** whose pieces are linked as GitHub sub-issues (for example #7 for the water pipelines, #104 for DWR data liberation, #89 for the L5 publication layer, #77 for Spring 2027 course readiness).

Issues for one batch of work share a **milestone**, so "what does this batch still owe" is one click away and closing the milestone marks it done. The [milestone list](https://github.com/CUPIDS-Lab/co-water-data/milestones) is current; at the time of writing the open ones are *L1-L2: catalog hardening & pipeline*, *L3-L4: collaboration & responsible-data*, *Spring 2027 course readiness (INFO 4871/5871)* and *DWR data liberation*. *Water data liberation* and *Climate data liberation* are closed.

Issues then surface on the **Colorado Water Data Hub** [Project board](https://github.com/orgs/CUPIDS-Lab/projects/1), where the team plans across views rather than reading raw issue lists.

## Filing an issue

1. Search [open and closed issues](https://github.com/CUPIDS-Lab/co-water-data/issues?q=is%3Aissue) first, so you don't file a duplicate.
2. Use the **Task** form (`.github/ISSUE_TEMPLATE/task.yml`) for work, or the **Data issue** form for a problem in a dataset. Student lane work has its own forms: **Adopt a gage or station**, **Adopt a source** and **Reproduce a story** (see `CONTRIBUTING.md`, "Students start here").
3. Give it one `type:*` label (plus `blocking`, `good-first-issue` or `help-wanted` where they apply) and a milestone.
4. Link where it came from: the parent epic, the audit or memo that found it, the PR that surfaced it.
5. Close it from the PR that finishes it (`Closes #N`). If a PR does only part of the work, use `Refs #N` and say on the issue what remains.

## Label taxonomy

Labels are kept deliberately few so an issue's chips read at a glance: they carry only *what kind of work* it is plus a couple of at-a-glance flags. Urgency is carried by the `blocking` label and the milestone, not by separate priority, size or level metadata. The set is declared in [`.github/labels.yml`](../../.github/labels.yml).

- `type:*` (`type:data`, `type:docs`, `type:pipeline`, `type:governance`, `type:infra`): the kind of work, so a specialist can find the issues that need their skills.
- `blocking`: this task gates a real action (publishing a dataset, ingesting records with personal columns, or climbing a level). A `blocking` issue must be closed, or its risk explicitly accepted in writing, before the project does the thing it guards.
- `good-first-issue`: well-scoped and approachable; the pool for incoming undergraduate contributors.
- `help-wanted`: maintainers are actively seeking help on this.

Priority, Size and Level were retired as labels on 2026-06-23 and as board fields on 2026-12-09 (#90): nothing kept them current, so they drifted. Don't re-add them as labels or fields.

## The board

The `Colorado Water Data Hub` Project has these fields. Each value is tracked in exactly one place, which is what stops metadata drift:

- **Status** (Todo / In progress / In review / Done): set automatically by the [`project-board-sync`](../../.github/workflows/README.md#project-board-sync) workflow from issue and PR events, with a daily full reconcile. A column a person sets by hand (for example *Blocked*) is left alone.
- Priority, Size and Level are **not** board fields (retired 2026-12-09, #90). Sort by milestone and the `blocking` label instead.
- **Iteration**: week-by-week cadence, once the team works in iterations.

Assignees, labels, milestone and linked PRs are **not** duplicated as custom fields; the board reads them from the issue.

Three saved views cover the common reads: **Board by Status** (day-to-day flow), **Table by Milestone** (planning a milestone's scope, bulk edits), and **Roadmap** (timeline over target dates). On the table view, set one cell and copy/paste it across a selection to bulk-edit a field. Setting a single-select field from a script needs the Project, field and option node IDs (the `gh project item-edit --field NAME --value VAL` shorthand silently does nothing).

## Access and scopes

Projects v2 live at org scope, not repo scope, so a token that can file issues still cannot touch the board. The `project-board-sync` workflow reads the `CUPIDS_TOKEN` secret (or `PROJECT_TOKEN`) and does nothing until one exists. See [`.github/ACCESS.md`](../../.github/ACCESS.md) for the exact scopes for each credential type.

## Where documentation lives

Front-door documentation is the repository itself: [`README.md`](../../README.md), [`AGENTS.md`](../../AGENTS.md), [`CONTRIBUTING.md`](../../CONTRIBUTING.md) and the `docs/` tree. The GitHub wiki is a read-only mirror of the README ([#88](https://github.com/CUPIDS-Lab/co-water-data/issues/88)): the `wiki-sync` workflow regenerates its pages from `README.md` on every change and overwrites anything edited in the wiki. It was hand-maintained until 2026-12-09 and drifted out of date three times. Put narrative and how-to material in the repo (`README.md` or `docs/`), not the wiki.
