#!/usr/bin/env python3
"""The scripts that only GitHub's machines run, as far as they can be tested without one."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
import diff  # noqa: E402
import measure  # noqa: E402


class Scripts(unittest.TestCase):
    def test_a_part_that_ends_before_the_next_look(self):
        with mock.patch.object(measure, "used_gib", side_effect=[3.0, 5.0, 4.0]):
            meter = measure.Meter()
            meter.start("short")
            meter.start("last")
            meter.sample()
        seen = [(part["part"], part["memory_gib"]) for part in meter.parts]
        self.assertEqual(seen, [("before the first part", 3.0), ("short", 5.0), ("last", 4.0)])

    def test_the_largest_process(self):
        with tempfile.TemporaryDirectory() as proc:
            for number, (kept, swapped, words) in enumerate([(2, 0, "a"), (1, 4, "rattle\0build\0"), (3, 1, "b")], 1):
                Path(proc, str(number)).mkdir()
                status = f"Name:\tx\nVmPeak:\t99999999 kB\nVmRSS:\t{kept << 20} kB\nVmSwap:\t{swapped << 20} kB\n"
                Path(proc, str(number), "status").write_text(status)
                Path(proc, str(number), "cmdline").write_text(words)
            Path(proc, "4").mkdir()  # it ends while we look
            self.assertEqual(measure.largest(proc), "5.0 GiB: rattle build")

    def test_one_hash_under_any_settings_of_git(self):
        def printed(quoting):
            settings = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": quoting}
            return subprocess.run(
                [CI / "compiler-inputs"], env={**os.environ, **settings}, cwd=CI, check=True, capture_output=True
            ).stdout

        self.assertEqual(printed("true"), printed("false"))

    def test_an_edit_behind_a_link_makes_another_image(self):
        hashes = set()
        with tempfile.TemporaryDirectory() as folder:
            link, file = Path(folder, "rattle/bootstrap/image/memory.rs"), Path(folder, "rattle/third_party/x/memory.rs")
            for path in (link, file):
                path.parent.mkdir(parents=True)
            link.symlink_to("../../third_party/x/memory.rs")
            git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "--quiet"], cwd=folder, check=True)
            for text in ("old", "new"):
                file.write_text(text)
                subprocess.run([*git, "add", "."], cwd=folder, check=True)
                subprocess.run([*git, "commit", "--quiet", "--message", text], cwd=folder, check=True)
                command = [CI / "compiler-inputs", "image"]
                hashes.add(subprocess.run(command, cwd=folder, check=True, capture_output=True).stdout)
        self.assertEqual(len(hashes), 2)

    def test_what_differs(self):
        old = "fn a::f\n  body:\n    Exit(0)\nfn a::g\n  body:\nfn main\n  1\nfn main\n  2\nfn same\n  body:\n"
        new = old.replace("Exit(0)", "Exit(1)").replace("fn a::g", "fn a::h").replace("  2\n", "  3\n")
        lines = diff.summary("//a", *diff.differences(old, new))
        self.assertEqual(lines[:5], ["4 of 5 functions differ in //a and all below it", "  a::f", "  a::h", "  main", "  a::g"])
        self.assertEqual(lines[5:8], ["== a::f", "--- main", "+++ edited"])
        self.assertEqual(lines[8:], ["@@ -1,2 +1,2 @@", "   body:", "-    Exit(0)", "+    Exit(1)"])
        long = "".join(f"fn f{number}\n" + "  x\n" * 50 for number in range(20))
        self.assertEqual(len(diff.summary("//a", *diff.differences("", long))), 36)
        self.assertIn("Something else", diff.summary("//a", *diff.differences(old, old))[1])


if __name__ == "__main__":
    unittest.main()
