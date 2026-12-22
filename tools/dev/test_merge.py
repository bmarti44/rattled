#!/usr/bin/env python3
"""A pull request is refused for each rule that it breaks, and for no other reason."""

import unittest

from merge import refusals

COMMIT = "0123456789abcdef0123456789abcdef01234567"
INTENT = "Intent: yes, goal 2 (012345678)"
JUDGE = "Judge: Astra, it only adds a rule (012345678)"


def refused(files=("docs/x.md",), comments=(INTENT,), contains_main=True, main_has_checks=True, checks=("SUCCESS",), **changes):
    pull = {
        "headRefOid": COMMIT,
        "state": "OPEN",
        "isDraft": False,
        "baseRefName": "main",
        "files": [{"path": file} for file in files],
        "statusCheckRollup": [{"conclusion": conclusion} for conclusion in checks],
        **changes,
    }
    return " ".join(refusals(pull, comments, contains_main, main_has_checks))


class Refusals(unittest.TestCase):
    def test_a_good_one(self):
        self.assertEqual(refused(), "")

    def test_not_open(self):
        self.assertIn("open pull request", refused(isDraft=True))
        self.assertIn("open pull request", refused(state="MERGED"))

    def test_behind_main(self):
        self.assertIn("newest main", refused(contains_main=False))

    def test_intent_file(self):
        self.assertIn("only the owner", refused(files=["INTENT.md"], comments=[INTENT, JUDGE]))

    def test_no_word_on_its_intent(self):
        self.assertIn("Intent", refused(comments=[]))
        self.assertIn("Intent", refused(comments=["Intent: no, question 3 (012345678)"]))

    def test_word_on_another_commit(self):
        self.assertIn("Intent", refused(comments=["Intent: yes, goal 2 (fedcba987)"]))

    def test_checks_need_a_judge(self):
        for file in ("dev", "tools/dev/check.py", ".github/workflows/check.yml"):
            self.assertIn("Judge", refused(files=[file]))
            self.assertEqual(refused(files=[file], comments=[INTENT, JUDGE]), "")

    def test_github_has_to_pass(self):
        self.assertIn("FAILURE", refused(checks=["SUCCESS", "FAILURE"]))
        self.assertIn("PENDING", refused(checks=[None]))
        self.assertIn("nothing", refused(checks=[]))


if __name__ == "__main__":
    unittest.main()
