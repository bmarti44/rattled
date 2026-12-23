#!/usr/bin/env python3
"""A reviewer sees the repository, and none of the user's other files or variables."""

import os
import unittest
from pathlib import Path
from unittest import mock

import pinned
import review


class Review(unittest.TestCase):
    def test_no_variable_that_could_be_a_password(self):
        with mock.patch.dict(os.environ, AWS_SECRET_ACCESS_KEY="x", HOME="/me"):
            given = review.environment("/scratch")
        self.assertEqual((given["HOME"], given["TMPDIR"]), ("/me", "/scratch"))
        self.assertLessEqual(set(given), {*review.KEPT, "TERM", "TMPDIR", "GIT_CONFIG_GLOBAL"})

    def test_each_round_reads_only_the_repository_and_tools(self):
        first, later = review.command("Look.", None), review.command("Look again.", "id-1")
        self.assertEqual(later[:4] + later[-2:], ["codex", "--search", "exec", "resume", "id-1", "Look again."])
        for words in (first, later):
            files = next(word for word in words if word.startswith("permissions.review.filesystem="))
            self.assertIn('default_permissions="review"', words)
            self.assertIn(f'"{pinned.state().parent / ".git"}"="read"', files)
            self.assertIn('":tmpdir"="write"', files)  # or each of their commands fails
            for private in (Path.home(), pinned.state(), "/", ":root"):
                self.assertNotIn(f'"{private}"', files)


if __name__ == "__main__":
    unittest.main()
