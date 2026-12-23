#!/usr/bin/env python3
"""A change is refused for each rule that it breaks, and for no other reason."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import merge
from merge import refusals

INTENT = "Intent: yes, goal 2\nIt keeps the rules from being skipped."
JUDGE = "Judge: yes, Astra, it only adds a rule"


def refused(contains_main=True, files=("docs/x.md",), comments=(INTENT,), checks=(("check", "success"),)):
    return " ".join(refusals(contains_main, files, comments, checks))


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

    def test_a_skipped_check_is_no_pass(self):
        self.assertIn("skipped", refused(checks=[("check", "skipped")]))
        self.assertEqual(refused(checks=[("check", "success"), ("publish", "skipped")]), "")

    def test_a_failure_beside_a_pass_of_the_same_name(self):
        self.assertIn("failure", refused(checks=[("check", "success"), ("build", "failure"), ("build", "success")]))


class MovingMain(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.remote, self.clone = Path(scratch.name) / "remote", Path(scratch.name) / "clone"
        self.git("init", "--quiet", "--bare", str(self.remote), at=scratch.name)
        self.git("init", "--quiet", str(self.clone), at=scratch.name)
        self.git("remote", "add", "origin", str(self.remote))
        self.first, self.second, self.third = (self.commit(name) for name in ("first", "second", "third"))
        self.git("push", "--quiet", "origin", f"{self.first}:refs/heads/main", f"{self.second}:refs/heads/work")
        self.enterContext(mock.patch.object(merge.pinned, "ROOT", self.clone))

    def git(self, *arguments, at=None):
        who = ["-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        done = subprocess.run(["git", *who, *arguments], cwd=at or self.clone, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(self, message):
        self.git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.git("rev-parse", "HEAD")

    def branches(self):
        found = self.git("for-each-ref", "--format=%(refname:short) %(objectname)", at=self.remote)
        return dict(line.split() for line in found.splitlines())

    def test_main_moves_and_the_branch_goes(self):
        merge.move_main("work", self.second)
        self.assertEqual(self.branches(), {"main": self.second})

    def test_newer_work_on_the_branch_stays(self):
        self.git("push", "--quiet", "origin", f"{self.third}:refs/heads/work")
        with self.assertRaises(SystemExit):
            merge.move_main("work", self.second)
        self.assertEqual(self.branches(), {"main": self.first, "work": self.third})


if __name__ == "__main__":
    unittest.main()
