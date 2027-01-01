# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a failed job on a Mac says of crashes: the compiler's own come first and whole, however many other programs crashed."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rattle/targets/aarch64-macos/tests"))
import crashes  # noqa: E402


def report(path, threads=1, crashed=0, frames=1):
    said = {
        "procPath": path,
        "exception": {"type": "EXC_BAD_ACCESS", "signal": "SIGSEGV", "subtype": "KERN_INVALID_ADDRESS at 0x10"},
        "vmRegionInfo": "0x10 is not in any region.",
        "faultingThread": crashed,
        "usedImages": [{"name": path.rpartition("/")[2]}],
        "threads": [
            {"frames": [{"imageIndex": 0, "imageOffset": 1000 * number + 7 + frame} for frame in range(frames)]}
            for number in range(threads)
        ],
    }
    said["threads"][crashed]["threadState"] = {"far": {"value": 16}}
    return json.dumps({"app_name": path.rpartition("/")[2]}) + "\n" + json.dumps(said, indent=1)


class CrashesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.reports, self.kept = Path(folder.name) / "reports", Path(folder.name) / "kept/here"
        self.reports.mkdir()

    def add(self, name, content, age=0):
        path = self.reports / name
        path.write_text(content, encoding="utf-8")
        at = Path(crashes.__file__).stat().st_mtime + 60 - age
        os.utime(path, (at, at))
        return path

    def said(self, *folder):
        said = io.StringIO()
        with (
            mock.patch.object(crashes, "FOLDERS", (self.reports,)),
            mock.patch.object(crashes.time, "sleep"),
            contextlib.redirect_stdout(said),
        ):
            crashes.main(*folder)
        return said.getvalue()

    def add_others(self):
        """What run 53007285221 had: 30 reports of other programs, whose names all come before the compiler's."""
        for number in range(18):
            self.add(f"overflow-2026-12-31-1000{number:02}.ips", report("/private/var/folders/x/overflow"))
        for number in range(12):
            self.add(f"bash-2026-12-31-1000{number:02}.ips", report("/bin/bash"))

    def test_the_compiler_is_first_and_whole_behind_thirty_others(self):
        self.add_others()
        own = self.add("rattle-2026-12-31-100100.ips", report("/Users/runner/*/rattle", threads=11, crashed=4, frames=40))
        said = self.said(str(self.kept))  # as from the command line
        self.assertTrue(
            said.startswith("31 reports of crashes in this job\n== rattle-2026-12-31-100100.ips, the compiler itself\n"), said[:200]
        )
        own_part = said.split("\n== ")[1]
        for part in ("KERN_INVALID_ADDRESS at 0x10", "is not in any region", "registers: {'far': {'value': 16}}"):
            self.assertIn(part, own_part)
        self.assertEqual(re.findall(r"^thread (\d+)", own_part, re.M), ["4", "0", "1", "2", "3", "5", "6", "7", "8", "9", "10"])
        self.assertIn("thread 4, which crashed\n  rattle  +4007\n", own_part)
        self.assertEqual(own_part.count("\n  rattle  +"), 11 * 40)
        self.assertEqual([it.name for it in self.kept.iterdir()], [own.name])
        self.assertEqual((self.kept / own.name).read_bytes(), own.read_bytes())

    def test_the_others_still_come_in_their_order_and_number(self):
        self.add_others()
        for second in range(14):  # more of the compiler's than there may be of others
            self.add(f"rattle-2026-12-31-1001{second:02}.ips", report("/Users/runner/*/rattle"))
        said = self.said(str(self.kept))
        self.assertEqual(said.count(", the compiler itself"), 14)
        self.assertEqual(len(list(self.kept.iterdir())), 14)
        self.assertEqual(said.count("\n== bash-"), 12)
        self.assertNotIn("== overflow-", said)
        self.assertTrue(said.endswith("and 18 of /private/var/folders/x/overflow\n"), said[-200:])

    def test_a_damaged_report_of_the_compiler_is_kept(self):
        own = self.add("rattle-2026-12-31-100100.ips", report("/Users/runner/*/rattle")[:300])
        said = self.said(self.kept)
        self.assertIn(f"{own.name}: can't be read", said)
        self.assertEqual([it.name for it in self.kept.iterdir()], [own.name])

    def test_each_form_of_name_is_the_compilers(self):
        # A Mac gives these to several reports of one second.
        names = [f"rattle-2026-12-31-{it}.ips" for it in ("100100", "100100.000", "100100.0002", "100100.00010", "1001004")]
        for name in names:
            self.add(name, report("/Users/runner/*/rattle"))
        self.assertEqual(self.said(self.kept).count(", the compiler itself"), 5)
        self.assertEqual(sorted(it.name for it in self.kept.iterdir()), sorted(names))

    def test_a_report_that_is_no_object_does_not_hide_the_next(self):
        for second, body in enumerate(("null", "[]", "3", '"procPath threads"')):
            self.add(f"rattle-2026-12-31-10010{second}.ips", '{"app_name": "rattle"}\n' + body)
        own = self.add("rattle-2026-12-31-100200.ips", report("/Users/runner/*/rattle"))
        said = self.said(self.kept)
        self.assertEqual(said.count("can't be read"), 4)
        self.assertIn(f"== {own.name}, the compiler itself\n", said)
        self.assertEqual(len(list(self.kept.iterdir())), 5)

    def test_a_report_of_another_form_does_not_hide_the_next(self):
        path, forms = "/Users/runner/*/rattle", 0
        for program in ("bash", "rattle"):
            for change in (
                {"procPath": None},
                {"procPath": ["a", "list"]},
                {"threads": []},
                {"threads": None},
                {"threads": [None]},
                {"threads": [{"frames": None}]},
                {"usedImages": []},
                {"usedImages": [None]},
                {"faultingThread": 7},
                {"faultingThread": "0"},
            ):
                head, _, body = report(path).partition("\n")
                self.add(f"{program}-2026-12-31-1001{forms:02}.ips", f"{head}\n{json.dumps(json.loads(body) | change)}")
                forms += 1
        own = self.add("rattle-2026-12-31-100200.ips", report(path))
        said = self.said(self.kept)
        self.assertTrue(said.startswith(f"{forms + 1} reports of crashes in this job\n"), said[:200])
        # Only the path may be wrong in a report that is still shown whole.
        self.assertEqual(said.count("has another form, so this is not all of it"), forms - 2 * 2, said)
        self.assertIn("thread 0, which crashed\n  rattle  +7\n", said.partition(f"== {own.name}, the compiler itself\n")[2])
        self.assertEqual(len(list(self.kept.iterdir())), forms // 2 + 1)

    def test_a_report_that_cannot_be_copied_is_still_read(self):
        self.add("rattle-2026-12-31-100100.ips", report("/Users/runner/*/rattle"))
        with mock.patch.object(crashes.shutil, "copy", side_effect=OSError(28, "No space left on device")):
            said = self.said(str(self.kept))
        self.assertIn("can't be kept: [Errno 28]", said)
        self.assertIn("rattle-2026-12-31-100100.ips, the compiler itself", said)

    def test_an_older_report_and_other_programs_are_not_kept(self):
        self.add("rattle-2026-12-30-100100.ips", report("/Users/runner/*/rattle"), age=3600)
        for name in ("rattled", "rattle-helper", "rattle-2"):
            self.add(f"{name}-2026-12-31-100100.ips", report(f"/Users/runner/*/{name}"))
        said = self.said(self.kept)
        self.assertTrue(said.startswith("3 reports"), said[:100])
        self.assertNotIn("the compiler itself", said)
        self.assertFalse(self.kept.exists())

    def test_a_report_with_a_digit_more_is_the_compilers_too(self):
        # Run 52751803506 had chosen_reserve-2026-12-30-1537144.ips.
        own = self.add("rattle-2026-12-30-1537144.ips", report("/Users/runner/*/rattle"))
        for name in ("rattle-helper-2026-12-30-1537144", "rattle-1537144", "chosen_reserve-2026-12-30-1537144"):
            self.add(f"{name}.ips", report(f"/Users/runner/*/{name.partition('-2')[0]}"))
        # These programs have names that begin like the name of a report.
        for program in ("rattle-2026-12-30-1537144-helper", "rattle-2026-12-30-153714.0004"):
            self.add(f"{program}-2026-12-30-153715.ips", report(f"/Users/runner/*/{program}"))
        said = self.said(self.kept)
        self.assertTrue(said.startswith(f"6 reports of crashes in this job\n== {own.name}, the compiler itself\n"), said[:200])
        self.assertEqual(said.count(", the compiler itself"), 1)
        self.assertEqual([it.name for it in self.kept.iterdir()], [own.name])

    def test_each_job_that_runs_the_compiler_on_a_mac_uploads_its_reports(self):
        workflow = (ROOT / ".github/workflows/macos.yml").read_text(encoding="utf-8")
        jobs = dict(re.findall(r"^  ([a-z-]+):\n((?:    .*\n|\n|  #.*\n)+)", workflow, re.M))
        for job, name in (
            ("pack-macos", "pack-macos-${{ matrix.machine }}"),
            ("itself", "itself"),
            ("check-compiler", "check-compiler"),
            ("tests", "${{ env.NAME }}"),
        ):
            with self.subTest(job=job):
                steps = jobs[job].split("\n      - ")
                at = next(number for number, step in enumerate(steps) if '"$CRASHES" "$RUNNER_TEMP/crashes"' in step)
                self.assertTrue(steps[at].startswith("if: failure()\n"), steps[at])
                for wanted in (
                    "if: failure()\n",
                    f"name: mac-crashes-{name}\n",
                    "uses: actions/upload-artifact@",
                    "path: ${{ runner.temp }}/crashes\n",
                    "if-no-files-found: ignore",
                ):
                    self.assertIn(wanted, steps[at + 1])


if __name__ == "__main__":
    unittest.main()
