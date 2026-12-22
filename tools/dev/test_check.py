#!/usr/bin/env python3
"""Plants one fault for each rule of check.py's, and sees that this rule turns red."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(folder, *arguments):
    return subprocess.run(["git", *arguments], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


class PlantedFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.copy = Path(cls.scratch.name) / "copy"
        git(HERE, "worktree", "add", "--detach", str(cls.copy), "HEAD")
        cls.start = git(cls.copy, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        git(HERE, "worktree", "remove", "--force", str(cls.copy))
        cls.scratch.cleanup()

    def tearDown(self):
        git(self.copy, "reset", "--hard", self.start)
        git(self.copy, "clean", "-fd")

    def check(self):
        command = [sys.executable, "-B", str(HERE / "check.py"), str(self.copy)]
        return subprocess.run(command, capture_output=True, text=True).stdout.splitlines()[0]

    def append(self, file, text):
        with open(self.copy / file, "a", encoding="utf-8") as opened:
            opened.write(text)

    def problem(self, id, pattern, replacement):
        file = self.copy / "docs/known-problems.csv"
        text, count = re.subn(rf"(?m)^{id},(.*){pattern}$", rf"{id},\1{replacement}", file.read_text(encoding="utf-8"))
        self.assertEqual(count, 1)
        file.write_text(text, encoding="utf-8")

    def test_nothing_planted(self):
        self.assertTrue(self.check().startswith("PASS"))

    def test_python(self):
        self.append("tools/ci/measure.py", "import os\n")
        self.assertEqual(self.check(), "FAIL python")

    def test_shell(self):
        self.append("tools/ci/compiler-inputs", "echo $undefined_thing\n")
        self.assertEqual(self.check(), "FAIL shell")

    def test_workflows(self):
        self.append(".github/workflows/compiler.yml", "      - run: echo ${{ nope.x }}\n")
        self.assertEqual(self.check(), "FAIL workflows")

    def test_link_to_no_file(self):
        self.append("SECURITY.md", "[x](nowhere.md)\n")
        self.assertEqual(self.check(), "FAIL links")

    def test_link_to_no_heading(self):
        self.append("SECURITY.md", "[x](ROADMAP.md#nope)\n")
        self.assertEqual(self.check(), "FAIL links")

    def test_page_that_moved(self):
        git(self.copy, "mv", "rattle/docs/GUIDE.md", "rattle/docs/MOVED.md")
        self.assertEqual(self.check(), "FAIL links")

    def test_fixed_with_no_test(self):
        self.problem("CT1", "open,", "fixed,")
        self.assertEqual(self.check(), "FAIL problems")

    def test_open_with_no_phase(self):
        self.problem("CT2", ",3,open,", ",,open,")
        self.assertEqual(self.check(), "FAIL problems")

    def test_changed_with_no_notice(self):
        self.append("antt/lib/src/Algebra.antt", "-- x\n")
        self.assertEqual(self.check(), "FAIL notices")

    def test_intent(self):
        self.append("INTENT.md", "x\n")
        self.assertEqual(self.check(), "FAIL owner")

    def test_long_guide(self):
        self.append("AGENTS.md", "line\n" * 60)
        self.assertEqual(self.check(), "FAIL short")

    def test_home_folder(self):
        self.append("ROADMAP.md", "/" + "Users/someone\n")
        self.assertEqual(self.check(), "FAIL private")

    def test_address_in_a_commit(self):
        person = ["-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false"]
        git(self.copy, *person, "commit", "--allow-empty", "--message", "x")
        self.assertEqual(self.check(), "FAIL private")

    def test_broken_crate(self):
        # Changed, with a notice, and no longer what rustfmt writes.
        self.append("antt/crates/antt-bytes/src/lib.rs", "// Changed by the Rattled project.\nfn  spaces() {}\n")
        self.assertEqual(self.check(), "FAIL crates")


if __name__ == "__main__":
    unittest.main()
