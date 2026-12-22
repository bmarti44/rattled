#!/usr/bin/env python3
"""A change is refused for each rule that it breaks, and for no other reason."""

import unittest

import merge
from merge import refusals

INTENT = "Intent: yes, goal 2\nIt keeps the rules from being skipped."
JUDGE = "Judge: yes, Astra, it only adds a rule"


def refused(contains_main=True, files=("docs/x.md",), comments=(INTENT,), checks=(("check", "success"),)):
    return " ".join(refusals(contains_main, files, comments, dict(checks)))


class Refusals(unittest.TestCase):
    def test_a_good_one(self):
        self.assertEqual(refused(), "")

    def test_behind_main(self):
        self.assertIn("newest main", refused(contains_main=False))

    def test_intent_file(self):
        self.assertIn("only the owner", refused(files=["INTENT.md"], comments=[INTENT, JUDGE]))

    def test_no_word_on_its_intent(self):
        self.assertIn("Intent", refused(comments=[]))
        self.assertIn("Intent", refused(comments=["Intent: no, question 3"]))
        self.assertIn("Intent", refused(comments=["I would say Intent: yes, goal 2"]))

    def test_a_command_that_fails_says_why(self):
        with self.assertRaisesRegex(SystemExit, "nonsense"):
            merge.run("git", "nonsense")

    def test_the_last_word_counts(self):
        self.assertIn("Intent", refused(comments=[INTENT, "Intent: no, question 4"]))
        self.assertEqual(refused(comments=["Intent: no, question 4", INTENT]), "")
        self.assertIn("Judge", refused(files=["dev"], comments=[INTENT, JUDGE, "Judge: no, Astra, it drops a rule"]))

    def test_lessons_need_no_judge(self):
        self.assertEqual(refused(files=["tools/dev/lessons.json"]), "")

    def test_checks_need_a_judge(self):
        for file in ("dev", "tools/dev/check.py", "tools/ci/measure.py", ".github/workflows/é.yml"):
            self.assertIn("Judge", refused(files=[file]))
            self.assertEqual(refused(files=[file], comments=[INTENT, JUDGE]), "")

    def test_github_has_to_pass(self):
        self.assertIn("failure", refused(checks=[("check", "failure")]))
        self.assertIn("nothing yet", refused(checks=[("check", None)]))
        self.assertIn("hasn't checked", refused(checks=[]))
        self.assertIn("build", refused(checks=[("check", "success"), ("build", "failure")]))


if __name__ == "__main__":
    unittest.main()
