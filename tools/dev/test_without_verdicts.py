#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The change to Bazel's rules with which ARM64's and macOS's tests build programs without verdicts. It looks for lines of the
rules by their text. So whoever rewords such a line learns it here, and not from those machines, hours later."""

import contextlib
import importlib.util
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
SPEC = importlib.util.spec_from_file_location("run_on_arm64", RATTLE / "targets/aarch64-linux/tests/run.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)
# Each line that changes: the function that it's in, and what it says then.
CHANGED = {
    "bazel/rules.bzl": [
        ("_level_options", "pass"),
        ("_program", "checks = ctx.attr.with_tests[ProofInfo].checks if False and ctx.attr.with_tests else [],"),
        ("_program", "proof = _prove(ctx, is_program = True) if False else None,"),
        ("_binary_impl", "if False:"),
    ],
    "tests/defs.bzl": [
        ("program_test", 'errors = "//tests:silent.txt" if kwargs.get("axioms") else None if kwargs.get("proved", True) else said'),
    ],
}


def changed_lines(before, after):
    """The function and the new text of each line that differs. No line may come or go."""
    function = ""
    before, after = before.splitlines(), after.splitlines()
    assert len(before) == len(after)
    for old, new in zip(before, after):
        if old.startswith("def "):
            function = old[4 : old.index("(")]
        if old != new:
            yield function, new.strip()


class WithoutVerdicts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for file in CHANGED:
            (self.folder / file).parent.mkdir()
            shutil.copyfile(RATTLE / file, self.folder / file)
        patch = mock.patch.object(runner, "RATTLE", self.folder)
        patch.start()
        self.addCleanup(patch.stop)

    def test_only_the_lines_that_are_meant(self):
        runner.without_verdicts()
        for file, lines in CHANGED.items():
            before, after = ((folder / file).read_text(encoding="utf-8") for folder in (RATTLE, self.folder))
            self.assertEqual([*changed_lines(before, after)], lines, file)

    def test_a_text_that_is_not_there_once(self):
        file = self.folder / "bazel/rules.bzl"
        for text, times in (("other words", 0), ("two words and two words", 2)):
            file.write_text(text, encoding="utf-8")
            with self.subTest(times), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ended:
                runner.change("bazel/rules.bzl", "two words", "")
            self.assertIn(f"{times} times, not once", str(ended.exception))
            self.assertEqual(file.read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
