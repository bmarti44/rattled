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


# The jobs on a Mac that start no compiler of ours. Each other one has to keep the compiler's reports. So a new job has to do
# that, or gets a line here.
WITHOUT = {
    "arm-model.yml compare": "AnTT and programs of C",
    "macos-numbers.yml compare": "programs of C",
    "macos.yml assumed": "programs of C",
    "macos.yml antt": "AnTT's tests",
    "macos.yml antt-build": "builds AnTT's tests",
    "macos.yml antt-tests": "AnTT's tests",
    "macos.yml compile-antt": "builds AnTT from Rust",
    "macos.yml library": "builds the compiler's library from Rust",
    "macos.yml same-library": "builds the compiler's library from Rust",
    "macos.yml run": "programs that Linux made",
    "macos.yml run-foreign": "programs that Linux made",
    "macos.yml run-proved": "programs that Linux made",
    "macos.yml run-threads": "programs that Linux made",
}
SCRIPT = "rattle/targets/aarch64-macos/tests/crashes.py"
UPLOAD = "uses: actions/upload-artifact@"
WHEN = ("if: failure()\n", "if: failure() && runner.os == 'macOS'\n")


def jobs_on_macs(workflows):
    """The name and the text of each, and the text before its workflow's jobs."""
    for file, text in workflows.items():
        before, _, jobs = re.sub(r"(?m)^ *#.*\n| +#.*$", "", text).partition("\njobs:\n")
        parts = re.split(r"(?m)^  ([\w-]+):\n", jobs)
        for job, body in zip(parts[1::2], parts[2::2]):
            head = body.partition("\n    steps:\n")[0]
            machine = re.search(r"(?m)^ *runs-on: (.*)", head)
            if machine and re.search(r"macos-\w", head if "matrix." in machine[1] else machine[1], re.I):
                yield f"{file} {job}", body, before


def faults(workflows):
    """What is wrong with the jobs on a Mac."""
    found = {name: (body, before) for name, body, before in jobs_on_macs(workflows)}
    wrong = [f"{name}: there is no such job on a Mac" for name in WITHOUT if name not in found]
    for name, (body, before) in found.items():
        if name in WITHOUT:
            if re.search(r"\brattle-run\b|\bbazelisk\b|build/rattle --", body):
                wrong.append(f"{name}: it starts the compiler")
            continue
        head, _, text = body.partition("\n    steps:\n")
        steps = re.split(r"(?m)^      - ", text)[1:]
        at = next((number for number, step in enumerate(steps) if '"$CRASHES" "$RUNNER_TEMP/crashes"' in step), None)
        if at is None or at + 1 == len(steps):
            wrong.append(f"{name}: it doesn't keep the compiler's crash reports, as the job tests of macos.yml does")
            continue
        first, asks, keeps, rest = steps[0], steps[at], steps[at + 1], steps[at + 2 :]
        # The script passes over each report that is older than its own file.
        folder = re.search(r"(?m)^          path: (\S+)", first)
        only = re.search(r"(?m)^          sparse-checkout: (\S+)", first)
        if "uses: actions/checkout@" not in first or (only and only[1] != SCRIPT):
            wrong.append(f"{name}: the script isn't there before the first program starts")
        named = re.search(r"(?m)^ +CRASHES: (\S+)", head) or re.search(r"(?m)^  CRASHES: (\S+)", before)
        if not named or named[1] != (folder[1] + "/" if folder else "") + SCRIPT:
            wrong.append(f"{name}: CRASHES doesn't name the script")
        if not asks.startswith(WHEN) or not keeps.startswith(WHEN):
            wrong.append(f"{name}: it has to ask for the reports, and upload them, if it failed")
        artifact = re.search(r"(?m)^          name: mac-crashes-(.+)", keeps)
        if (
            UPLOAD not in keeps
            or not artifact
            or "path: ${{ runner.temp }}/crashes\n" not in keeps
            or "if-no-files-found: ignore" not in keeps
        ):
            wrong.append(f"{name}: it doesn't upload the reports")
        elif "matrix:" in head and "${{" not in artifact[1]:
            wrong.append(f"{name}: two of its machines would upload to one name")
        if any(UPLOAD not in step for step in rest):
            wrong.append(f"{name}: something runs after the reports were asked for")
    return wrong


class WorkflowsTest(unittest.TestCase):
    def setUp(self):
        folder = ROOT / ".github/workflows"
        self.workflows = {path.name: path.read_text(encoding="utf-8") for path in sorted(folder.glob("*.y*ml"))}

    def planted(self, file, old, new, times=1):
        self.assertEqual(self.workflows[file].count(old), times, old)
        return faults(self.workflows | {file: self.workflows[file].replace(old, new)})

    def test_each_job_that_runs_the_compiler_on_a_mac_keeps_its_reports(self):
        self.assertEqual(faults(self.workflows), [])
        keep = {name for name, _, _ in jobs_on_macs(self.workflows)} - set(WITHOUT)
        known = {"release.yml try", *(f"macos.yml {job}" for job in ("pack-macos", "itself", "check-compiler", "tests"))}
        self.assertLessEqual(known, keep)

    def test_a_job_that_does_not_is_noticed(self):
        asks = """      - if: failure() && runner.os == 'macOS'\n        run: '"$CRASHES" "$RUNNER_TEMP/crashes"'\n"""
        name = "mac-crashes-try-${{ matrix.system }}"
        for old, new, said in (
            (asks, "", "doesn't keep the compiler's crash reports"),
            (f"name: {name}", "name: others", "doesn't upload the reports"),
            (f"name: {name}", "name: mac-crashes-try", "to one name"),
            ("          path: own\n", "", "CRASHES doesn't name the script"),
            (f"sparse-checkout: {SCRIPT}", "sparse-checkout: README.md", "isn't there before"),
            (asks, asks.replace("failure() && ", ""), "if it failed"),
        ):
            with self.subTest(said=said):
                wrong = self.planted("release.yml", old, new)
                self.assertEqual([it for it in wrong if not it.startswith("release.yml try: ")], [])
                self.assertIn(said, "\n".join(wrong))

    def test_a_new_job_on_a_mac_is_noticed(self):
        job = "\n  new:\n    runs-on: macos-26\n    steps:\n      - run: some/script.sh\n"
        text = self.workflows["projects.yml"].rstrip("\n") + "\n" + job
        self.assertEqual(len(faults(self.workflows | {"projects.yml": text})), 1)
        self.assertEqual(len(self.planted("macos.yml", "tests/antt.sh build programs.tar.zst", "x; bazelisk build //a")), 1)


if __name__ == "__main__":
    unittest.main()
