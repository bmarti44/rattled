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


# The jobs on a Mac that start no compiler of ours, and each script that they start, with its mode. Nothing here looks into the
# scripts. Each other job on a Mac has to keep the compiler's reports. So a new one fails until it has a line here or in KEEP.
WITHOUT = {
    "arm-model.yml compare": "AnTT and programs of C: planted.py, compare.py, sail_cases.py record",
    "macos-numbers.yml compare": "programs of C: headers.py",
    "macos.yml assumed": "programs of C: run.sh",
    "macos.yml antt": "AnTT's tests",
    "macos.yml antt-build": "builds AnTT's tests: antt.sh build",
    "macos.yml antt-tests": "AnTT's tests: antt.sh run",
    "macos.yml compile-antt": "builds AnTT from Rust: kept_antt.py find, kept_antt.py make",
    "macos.yml library": "builds the compiler's library from Rust: compiler-inputs wide, earlier.py, whole.sh library",
    "macos.yml same-library": "builds the compiler's library from Rust: whole.sh library",
    "macos.yml run": "programs that Linux made: check.py run, start.py, crashes.py",
    "macos.yml run-foreign": "programs that Linux made: foreign.sh run, run.py, crashes.py",
    "macos.yml run-proved": "programs that Linux made: $file.sh, crashes.py",
    "macos.yml run-threads": "programs that Linux made: threads.py run, crashes.py",
}
# The others, and what each calls its reports. Two machines of one job can't upload to the same name.
KEEP = {
    "macos.yml pack-macos": "pack-macos-${{ matrix.machine }}",
    "macos.yml itself": "itself",
    "macos.yml check-compiler": "check-compiler",
    "macos.yml tests": "${{ env.NAME }}",
    "release.yml try": "try-${{ matrix.system }}",
}
SCRIPT = "rattle/targets/aarch64-macos/tests/crashes.py"
# The first step, since the script passes over each report that is older than its own file. Then where the script is, and when
# it can run.
CHECKOUT = "uses: actions/checkout\n        with:\n          persist-credentials: false"
FIRST = {
    CHECKOUT: (SCRIPT, "failure()"),
    f"{CHECKOUT}\n          fetch-depth: 0": (SCRIPT, "failure()"),
    f"id: reporter\n        if: runner.os == 'macOS'\n        {CHECKOUT}\n          sparse-checkout: {SCRIPT}\n"
    "          sparse-checkout-cone-mode: false\n          path: own": (
        f"own/{SCRIPT}",
        "failure() && steps.reporter.outcome == 'success'",
    ),
}
COLLECT = """if: %s
        run: '"$CRASHES" "$RUNNER_TEMP/crashes"'"""
UPLOAD = """if: %s
        uses: actions/upload-artifact
        with:
          name: mac-crashes-%s
          path: ${{ runner.temp }}/crashes
          if-no-files-found: ignore"""
LABEL = r"(?:ubuntu|macos)-[\w.-]+"
# The label of a machine of our own, which has Linux (tools/ci/own-machine).
OWN = ("${{ inputs.machine }}", "${{ inputs.machine || 'ubuntu-24.04' }}")
# The library's job puts the compiler in its place, and starts nothing with that.
PLACED = "install rattle/build/whole/rattle rattle/build/rattle\n"
COMPILER = r"(?<![\w.-])rattle(\.ordered)?(?![\w./-])|\brattle-run\b|\bbazelisk\b"


def labels(head):
    """The machines that a job names, or None if it says so in a form that isn't known here."""
    said = re.findall(r"(?m)^    runs-on: (.+)$", head)
    if len(said) != 1:
        return None
    if said[0] in OWN:
        return []
    if key := re.fullmatch(r"\$\{\{ matrix\.(?:\w+\.)?(\w+) \}\}", said[0]):
        matrix = head.partition("    strategy:\n")[2]
        said = re.findall(rf"(?m)^ +(?:- )?{key[1]}: (.+)$", matrix)
        if re.search(r"(matrix|include): *\S", matrix) or len(said) != len(re.findall(rf"\b{key[1]}[\"']?:", matrix)):
            return None
        said = [label for value in said for label in re.sub(r"^\[(.*)\]$", r"\1", value).split(", ")]
    return said if said and all(re.fullmatch(LABEL, label, re.I) for label in said) else None


def jobs_on_macs(workflows):
    """The name and the text of each, and the text before its workflow's jobs. Of a job that can't be read, only the name."""
    for file, text in workflows.items():
        before, _, jobs = re.sub(r"(?m)^ *#.*\n| +#.*$|(?<=uses: )(actions/[\w-]+)@\w+", r"\1", text).partition("\njobs:\n")
        parts = re.split(r"(?m)^ {0,2}(?! )(.+)\n", jobs)
        if not parts[1::2]:
            yield f"{file} jobs", None, before
        for job, body in zip(parts[1::2], parts[2::2]):
            name, head = f"{file} {job.removesuffix(':')}", body.partition("\n    steps:\n")[0]
            if re.fullmatch(r"[\w-]+:", job) and re.search(r"(?m)^    uses: \./\.github/workflows/", head):
                continue  # which is read by itself
            found = labels(head) if re.fullmatch(r"[\w-]+:", job) else None
            if found is None or any(label.lower().startswith("macos") for label in found):
                yield name, None if found is None else body, before


def starts(body, before):
    """What a job without the compiler starts: whether that is the compiler after all, and its scripts."""
    commands = re.findall(r"(?ms)^(?:      - |        )run: (.*?)(?=^ {,8}[\w-]|\Z)", body)
    values = dict(re.findall(r"(?m)^ +([A-Z]+): (\S+)$", before + body))
    text = re.sub(r"\$([A-Z]+)\b", lambda it: values.get(it[1], it[0]), "\n".join(commands))
    text = re.sub(r"HEAD:\S+", "", text.replace(PLACED, ""))
    scripts = re.findall(r"""([\w$-]+\.(?:py|sh)|(?<=tools/ci/)[\w-]+|\./dev)\b(?!\.)["']*( [a-z]+(?=\s|$))?""", text)
    return re.search(COMPILER, text), {"".join(script) for script in scripts}


def faults(workflows):
    """What is wrong with the jobs on a Mac."""
    found = {name: (body, before) for name, body, before in jobs_on_macs(workflows)}
    wrong = [f"{name}: there is no such job on a Mac" for name in (*WITHOUT, *KEEP) if name not in found]
    for name, (body, before) in found.items():
        if body is None:
            wrong.append(f"{name}: this test can't tell whether it runs on a Mac")
            continue
        if name in WITHOUT:
            compiler, scripts = starts(body, before)
            if compiler:
                wrong.append(f"{name}: it starts the compiler")
            if scripts != set(filter(None, WITHOUT[name].partition(": ")[2].split(", "))):
                wrong.append(f"{name}: it starts {', '.join(sorted(scripts))}, and WITHOUT names others")
            continue
        if name not in KEEP:
            wrong.append(f"{name}: it has to keep the compiler's crash reports, as the job tests of macos.yml does")
            continue
        head, _, text = body.partition("\n    steps:\n")
        steps = [step.rstrip() for step in re.split(r"(?m)^      - ", text)[1:]]
        place, when = FIRST.get(steps[0] if steps else "", (None, None))
        if not place:
            wrong.append(f"{name}: the script isn't there before the first program starts")
            continue
        named = re.search(r"(?m)^      CRASHES: (.+)", head) or re.search(r"(?m)^  CRASHES: (.+)", before)
        if not named or named[1] != place or "working-directory:" in before + head:
            wrong.append(f"{name}: CRASHES doesn't name the script")
        asks = COLLECT % when
        if asks not in steps:
            wrong.append(f"{name}: it doesn't ask for the compiler's crash reports when it has failed")
            continue
        after = steps[steps.index(asks) + 1 :]
        if after[:1] != [UPLOAD % (when, KEEP[name])]:
            wrong.append(f"{name}: it doesn't upload the reports next, by the name in KEEP")
        if "matrix:" in head and "${{" not in KEEP[name]:
            wrong.append(f"{name}: two of its machines would upload to one name")
        if any("uses: actions/upload-artifact\n" not in step for step in after[1:]):
            wrong.append(f"{name}: something runs after the reports were asked for")
    return wrong


class WorkflowsTest(unittest.TestCase):
    def setUp(self):
        folder = ROOT / ".github/workflows"
        self.workflows = {path.name: path.read_text(encoding="utf-8") for path in sorted(folder.glob("*.y*ml"))}

    def planted(self, file, job, old, new):
        """What is wrong if one place of a job says something else."""
        before, start, body = self.workflows[file].partition(f"\n  {job}:\n")
        body, end, after = re.split(r"(\n(?=  [\w-]+:\n)|\Z)", body, maxsplit=1)
        self.assertEqual(body.count(old), 1, old)
        return faults(self.workflows | {file: before + start + body.replace(old, new) + end + after})

    def test_each_job_that_runs_the_compiler_on_a_mac_keeps_its_reports(self):
        self.assertEqual(faults(self.workflows), [])

    def test_a_job_that_does_not_is_noticed(self):
        asks = COLLECT % "failure()"
        for file, job, old, new, said in (
            ("release.yml", "try", "if: runner.os == 'macOS'", "if: runner.os == 'Linux'", "isn't there before"),
            ("release.yml", "try", f"sparse-checkout: {SCRIPT}", "sparse-checkout: README.md", "isn't there before"),
            ("release.yml", "try", "          path: own\n", "", "isn't there before"),
            ("release.yml", "try", "CRASHES: own/", "CRASHES: ", "doesn't name the script"),
            ("macos.yml", "tests", f"      - {asks}\n", "", "doesn't ask"),
            ("macos.yml", "itself", asks, asks.replace("failure()", "success()"), "doesn't ask"),
            ("macos.yml", "itself", asks, asks.replace("""'"$CRASHES""", """'echo "$CRASHES"""), "doesn't ask"),
            ("macos.yml", "pack-macos", asks, f"{asks}\n        working-directory: rattle", "doesn't ask"),
            (
                "macos.yml",
                "itself",
                "    steps:\n",
                "    defaults: {run: {working-directory: rattle}}\n    steps:\n",
                "name the script",
            ),
            ("macos.yml", "tests", "mac-crashes-${{ env.NAME }}", "mac-crashes-${{ runner.os }}", "by the name in KEEP"),
            ("macos.yml", "itself", "name: mac-crashes-itself", "name: others", "by the name in KEEP"),
            ("macos.yml", "itself", "ignore # the compiler didn't crash\n", "ignore\n      - run: more\n", "something runs after"),
        ):
            with self.subTest(job=job, new=new):
                wrong = self.planted(file, job, old, new)
                self.assertEqual(len(wrong), 1, wrong)
                self.assertTrue(wrong[0].startswith(f"{file} {job}: ") and said in wrong[0], wrong)
        with mock.patch.dict(KEEP, {"macos.yml tests": "tests"}):
            self.assertIn("macos.yml tests: two of its machines would upload to one name", faults(self.workflows))

    def test_a_new_job_is_noticed_in_every_form(self):
        steps = "    steps:\n      - run: some/script.sh\n"
        start, on = "  new:\n    strategy:\n      matrix:", "    runs-on: ${{ matrix.mac }}\n"
        matrix = f"{start}\n        mac: [ubuntu-24.04]\n"
        for head, said in (
            ("  new:\n    runs-on: macos-26\n", "has to keep"),
            ("  new:\n    runs-on: macOS-26 # the newest\n", "has to keep"),
            (f"{start}\n        mac: [ubuntu-24.04, macos-26]\n{on}", "has to keep"),
            ("  new:\n    runs-on:\n      - macos-15\n", "can't tell"),
            ("  new:\n    runs-on: [macos-15]\n", "can't tell"),
            ("  new:\n    runs-on: {group: macs}\n", "can't tell"),
            ("  new:\n    runs-on: our-mini\n", "can't tell"),
            (f"{start}\n        mac:\n          - macos-15\n{on}", "can't tell"),
            (start + " ${{ fromJSON(inputs.macs) }}\n" + on, "can't tell"),
            (f"{matrix}        include: [{{mac: macos-15}}]\n{on}", "can't tell"),
            (f"{matrix}        include:\n          - {{mac: macos-15}}\n{on}", "can't tell"),
            (f"{matrix}        include:\n          - mac: macos-15\n{on}", "has to keep"),
            ("  new:\n    uses: others/workflows/.github/workflows/mac.yml@main\n", "can't tell"),
            ('  "new":\n    runs-on: macos-15\n', "can't tell"),
        ):
            with self.subTest(head=head):
                wrong = faults(self.workflows | {"new.yml": f"on: push\n\njobs:\n{head}{steps}"})
                self.assertEqual(len(wrong), 1, wrong)
                self.assertIn(said, wrong[0])
        self.assertEqual(len(faults(self.workflows | {"new.yml": "on: push\njobs: {new: {runs-on: macos-15}}\n"})), 1)
        self.assertEqual(faults(self.workflows | {"new.yml": f"on: push\n\njobs:\n  new:\n    runs-on: ubuntu-24.04\n{steps}"}), [])

    def test_a_listed_job_that_starts_the_compiler_is_noticed(self):
        library = "time rattle/targets/aarch64-macos/tests/whole.sh library\n"
        for command in (
            "./rattle/build/rattle build --help",
            "rattle/build/rattle",
            "(cd rattle/build && ./rattle --version)",
            '"$PWD/rattle/build/rattle" check',
            "rattle/build/rattle.ordered build",
            "rattle/rattle-run x.rt",
            "bazelisk build //a",
        ):
            with self.subTest(command=command):
                wrong = self.planted("macos.yml", "library", library, f"{library}            {command}\n")
                self.assertEqual(wrong, ["macos.yml library: it starts the compiler"])
        for new in (
            library.replace(" library", " build"),
            library + "            rattle/verdict.sh x\n",
            library + "            ./dev check\n",
        ):
            with self.subTest(new=new):
                wrong = self.planted("macos.yml", "library", library, new)
                self.assertEqual(len(wrong), 1, wrong)
                self.assertIn("WITHOUT names others", wrong[0])


if __name__ == "__main__":
    unittest.main()
