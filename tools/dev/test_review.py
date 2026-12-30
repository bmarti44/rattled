#!/usr/bin/env python3
"""A reviewer sees the repository, and none of the user's other files or variables."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pinned
import review


class Review(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.scratch = folder.name

    def test_no_variable_that_could_be_a_password(self):
        with mock.patch.dict(os.environ, AWS_SECRET_ACCESS_KEY="x", HOME="/me"):
            given = review.environment(self.scratch)
        self.assertEqual((given["HOME"], given["TMPDIR"]), ("/me", self.scratch))
        self.assertLessEqual(set(given), {*review.KEPT, "TERM", "TMPDIR", "ZDOTDIR", "GIT_CONFIG_GLOBAL"})

    def test_any_shell_reads_a_command_like_bash(self):
        command = """at=main two="a b"; echo $at:rattle/x --include=*.none === $two; [[ ab =~ a(.) ]] && echo ${BASH_REMATCH[1]}"""
        for shell in filter(shutil.which, ("bash", "zsh")):
            done = subprocess.run([shell, "-lc", command], env=review.environment(self.scratch), capture_output=True, text=True)
            self.assertEqual((done.stdout, done.stderr), ("main:rattle/x --include=*.none === a b\nb\n", ""), shell)

    def test_each_round_reads_only_the_repository_and_tools(self):
        first, later = review.command("Look.", None), review.command("Look again.", "id-1")
        self.assertEqual(first[:4] + first[-1:], ["codex", "--search", "exec", "--subagents", "Look."])
        self.assertEqual(later[:4] + later[-2:], ["codex", "--search", "exec", "resume", "id-1", "Look again."])
        for words in (first, later):
            self.assertEqual(words[words.index("-m") + 1], "gpt-6.3-astra")
            settings = [value for option, value in zip(words, words[1:]) if option == "-c"]
            self.assertIn('model_reasoning_effort="max"', settings)
            self.assertIn("permissions.review.network.enabled=false", settings)
            files = next(word for word in settings if word.startswith("permissions.review.filesystem="))
            self.assertIn('default_permissions="review"', settings)
            self.assertIn(f'"{pinned.state().parent / ".git"}"="read"', files)
            self.assertIn('":tmpdir"="write"', files)  # or each of their commands fails
            for private in (Path.home(), pinned.state(), "/", ":root"):
                self.assertNotIn(f'"{private}"', files)


if __name__ == "__main__":
    unittest.main()
