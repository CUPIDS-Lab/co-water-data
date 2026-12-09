#!/usr/bin/env python3
"""Keep the CUPIDS-Lab org Project board in step with this repo's issues and PRs.

Run by .github/workflows/project-board-sync.yml. Stdlib only (no install step).

Rules (the board's Status field; option names are matched case-insensitively,
so "Todo"/"To do"/"Backlog" etc. all work):

- every issue and PR in the repo is on the board;
- a closed issue or a closed/merged PR is Done;
- an open PR is In review (or In progress if the board has no review column);
- an open issue that an open PR names with Closes/Fixes/Resolves/Refs #N is
  In progress, unless a person already moved it to a later column;
- any other open issue with no Status gets Todo; a reopened issue that was Done
  goes back to Todo. A Status a person set by hand is otherwise left alone.

Env: PROJECT_TOKEN (classic PAT with `project` + `repo` scopes, or a fine-grained
token with org Projects read/write and repo Issues/PRs read), GITHUB_REPOSITORY,
PROJECT_OWNER (default: the repo owner), PROJECT_NUMBER (default 1).
Args: --all (reconcile every issue and PR) or --number N (one item);
--dry-run prints the changes without writing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

API = "https://api.github.com"
LINK_RE = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?)\b:?\s+#(\d+)", re.IGNORECASE)

STATUS_ALIASES = {
    "todo": ["todo", "to do", "backlog", "ready", "new"],
    "in_progress": ["in progress", "doing", "in-progress", "active"],
    "in_review": ["in review", "review", "in-review"],
    "done": ["done", "closed", "complete", "completed"],
}


def linked_issue_numbers(text: str | None) -> set[int]:
    """Issue numbers a PR body/title names with Closes/Fixes/Resolves/Refs #N."""
    return {int(n) for n in LINK_RE.findall(text or "")}


def resolve_options(options: dict[str, str]) -> dict[str, str]:
    """Map our canonical states to the board's option ids by name."""
    by_name = {name.strip().lower(): oid for name, oid in options.items()}
    out = {}
    for state, aliases in STATUS_ALIASES.items():
        for a in aliases:
            if a in by_name:
                out[state] = by_name[a]
                break
    if "in_review" not in out and "in_progress" in out:
        out["in_review"] = out["in_progress"]
    return out


def canonical(name: str | None) -> str | None:
    if not name:
        return None
    n = name.strip().lower()
    for state, aliases in STATUS_ALIASES.items():
        if n in aliases:
            return state
    return "custom"


def desired_status(item: dict, current: str | None, in_progress: set[int]) -> str | None:
    """The state an item should move to, or None to leave it alone.

    ``item`` has keys: number, is_pr, state ("open"/"closed").
    ``current`` is the board's current Status option name (or None).
    """
    cur = canonical(current)
    if item["state"] == "closed":
        return None if cur == "done" else "done"
    if item["is_pr"]:
        return None if cur in ("in_review", "custom") else "in_review"
    if cur == "done":                      # reopened
        return "todo"
    if item["number"] in in_progress:
        if cur in (None, "todo"):
            return "in_progress"
        return None
    if cur is None:
        return "todo"
    return None


# ----- HTTP ---------------------------------------------------------------------
def _req(method: str, url: str, token: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "co-water-data-project-sync",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"null")


def graphql(token: str, query: str, **variables):
    out = _req("POST", f"{API}/graphql", token, {"query": query, "variables": variables})
    if out.get("errors"):
        raise RuntimeError(json.dumps(out["errors"])[:1000])
    return out["data"]


def rest_pages(token: str, path: str):
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        rows = _req("GET", f"{API}/{path}{sep}per_page=100&page={page}", token)
        if not rows:
            return
        yield from rows
        if len(rows) < 100:
            return
        page += 1


PROJECT_Q = """
query($owner:String!, $number:Int!) {
  organization(login:$owner) { projectV2(number:$number) {
    id title
    field(name:"Status") { ... on ProjectV2SingleSelectField { id options { id name } } }
  } }
}"""
ADD_M = """
mutation($project:ID!, $content:ID!) {
  addProjectV2ItemById(input:{projectId:$project, contentId:$content}) {
    item { id fieldValueByName(name:"Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } } }
  }
}"""
SET_M = """
mutation($project:ID!, $item:ID!, $field:ID!, $option:String!) {
  updateProjectV2ItemFieldValue(input:{projectId:$project, itemId:$item, fieldId:$field,
                                       value:{singleSelectOptionId:$option}}) { projectV2Item { id } }
}"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true")
    g.add_argument("--number", type=int)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    token = os.environ.get("PROJECT_TOKEN", "").strip()
    repo = os.environ["GITHUB_REPOSITORY"]
    if not token:
        print("::notice::No CUPIDS_TOKEN / PROJECT_TOKEN secret; skipping the Project board sync. "
              "See .github/workflows/README.md (Project board sync).")
        return 0
    owner = os.environ.get("PROJECT_OWNER") or repo.split("/")[0]
    number = int(os.environ.get("PROJECT_NUMBER") or 1)

    proj = graphql(token, PROJECT_Q, owner=owner, number=number)["organization"]["projectV2"]
    field = proj["field"]
    opts = resolve_options({o["name"]: o["id"] for o in field["options"]})
    print(f"Project '{proj['title']}': Status options mapped {sorted(opts)}")

    # Issues the open PRs are working on.
    in_progress: set[int] = set()
    for pr in rest_pages(token, f"repos/{repo}/pulls?state=open"):
        in_progress |= linked_issue_numbers(f"{pr.get('title')}\n{pr.get('body')}")

    if args.all:
        items = list(rest_pages(token, f"repos/{repo}/issues?state=all"))
    else:
        items = [_req("GET", f"{API}/repos/{repo}/issues/{args.number}", token)]
        # An event on a PR also moves the issues it names.
        if items[0].get("pull_request"):
            pr = _req("GET", f"{API}/repos/{repo}/pulls/{args.number}", token)
            for n in linked_issue_numbers(f"{pr.get('title')}\n{pr.get('body')}"):
                items.append(_req("GET", f"{API}/repos/{repo}/issues/{n}", token))

    changed = 0
    for it in items:
        is_pr = bool(it.get("pull_request"))
        node_id = it["node_id"]
        if is_pr and not node_id.startswith("PR_"):
            node_id = _req("GET", f"{API}/repos/{repo}/pulls/{it['number']}", token)["node_id"]
        row = {"number": it["number"], "is_pr": is_pr, "state": it["state"]}
        if args.dry_run:
            print(f"would add #{it['number']} ({'PR' if is_pr else 'issue'}, {it['state']})")
            continue
        added = graphql(token, ADD_M, project=proj["id"], content=node_id)["addProjectV2ItemById"]["item"]
        current = (added.get("fieldValueByName") or {}).get("name")
        want = desired_status(row, current, in_progress)
        if want and want in opts:
            graphql(token, SET_M, project=proj["id"], item=added["id"], field=field["id"], option=opts[want])
            print(f"#{it['number']}: {current or '(none)'} -> {want}")
            changed += 1
    print(f"done: {len(items)} item(s) checked, {changed} status change(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
