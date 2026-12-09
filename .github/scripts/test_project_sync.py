"""Offline tests for project_sync.py's status rules (run by project-board-sync.yml)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_sync as ps


def issue(n=1, state="open"):
    return {"number": n, "is_pr": False, "state": state}


class Rules(unittest.TestCase):
    def test_linked_issue_numbers(self):
        body = "Closes #92\nFixes: #7, refs #104. resolved #5; see #3"
        self.assertEqual(ps.linked_issue_numbers(body), {92, 7, 104, 5})

    def test_option_names_match_loosely_and_review_falls_back(self):
        opts = ps.resolve_options({"Todo": "a", "In Progress": "b", "Done": "c"})
        self.assertEqual(opts, {"todo": "a", "in_progress": "b", "in_review": "b", "done": "c"})

    def test_closed_goes_done_once(self):
        self.assertEqual(ps.desired_status(issue(state="closed"), "In progress", set()), "done")
        self.assertIsNone(ps.desired_status(issue(state="closed"), "Done", set()))

    def test_open_issue_rules(self):
        self.assertEqual(ps.desired_status(issue(), None, set()), "todo")
        self.assertEqual(ps.desired_status(issue(), "Todo", {1}), "in_progress")
        self.assertEqual(ps.desired_status(issue(), "Done", set()), "todo")       # reopened
        self.assertIsNone(ps.desired_status(issue(), "Todo", set()))
        self.assertIsNone(ps.desired_status(issue(), "Blocked", {1}))            # hand-set column kept

    def test_open_pr_is_in_review(self):
        pr = {"number": 9, "is_pr": True, "state": "open"}
        self.assertEqual(ps.desired_status(pr, None, set()), "in_review")
        self.assertIsNone(ps.desired_status(pr, "In review", set()))


if __name__ == "__main__":
    unittest.main()
