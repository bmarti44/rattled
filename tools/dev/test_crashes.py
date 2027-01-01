# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a failed job on a Mac says of crashes: the compiler's own come first and whole, however many other programs crashed.

And that each job that runs the compiler there keeps its reports: that part catches what somebody forgets or writes in a usual way,
and not a disguise. It reads what the workflows declare, their commands and the names of their scripts, and not what those do.
"""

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


# The jobs on a Mac that start no compiler of ours, and the scripts that they start, with their mode. Nothing here looks into the
# scripts. Each other job on a Mac has to keep the compiler's reports. So a new one fails until it has a line here or in KEEP.
WITHOUT = {
    "arm-model.yml compare": {"planted.py", "compare.py", "sail_cases.py record"},  # AnTT and programs of C
    "macos-numbers.yml compare": {"headers.py"},  # programs of C
    "macos.yml assumed": {"run.sh"},  # programs of C
    "macos.yml antt": set(),  # AnTT's tests
    "macos.yml antt-build": {"antt.sh build"},  # the same
    "macos.yml antt-tests": {"antt.sh run"},  # the same
    "macos.yml compile-antt": {"kept_antt.py find", "kept_antt.py make"},  # builds AnTT from Rust
    "macos.yml library": {"compiler-inputs wide", "earlier.py", "whole.sh library"},  # builds the compiler's library from Rust
    "macos.yml same-library": {"whole.sh library"},  # the same
    "macos.yml run": {"check.py run", "start.py", "crashes.py"},  # programs that Linux made
    "macos.yml run-foreign": {"foreign.sh run", "run.py", "crashes.py"},  # the same
    "macos.yml run-proved": {"$file.sh", "crashes.py"},  # the same
    "macos.yml run-threads": {"threads.py run", "crashes.py"},  # the same
}
# The others, and what each calls its reports. Two machines of one job can't upload to the same name.
KEEP = {
    "macos.yml pack-macos": "pack-macos-${{ matrix.machine }}",
    "macos.yml itself": "itself",
    "macos.yml check-compiler": "check-compiler",
    "macos.yml tests": "${{ env.NAME }}",
    "release.yml try": "try-${{ matrix.system }}",
}
# The lines of one step that make NAME differ from machine to machine.
NAME = {"          PART: ${{ matrix.part }}", """          echo "NAME=${PART//[ \\/]/-}" >> "$GITHUB_ENV\""""}
# Where all steps of a job see it: the env of the workflow or of the job. Blank lines say nothing.
DECLARED = r"(?m)^(?:env:\n(?:  .+\n|\n)*?  |    env:\n(?:      .+\n|\n)*?      )CRASHES: (\S+)$"
# These can run on a machine of our own, which has Linux (tools/ci/own-machine).
OWN = {"antt.yml checks", "release.yml recheck", *(f"tests.yml {job}" for job in ("trial", "compiler", "test", "model"))}
SCRIPT = "rattle/targets/aarch64-macos/tests/crashes.py"
# The first step, since the script passes over each report that is older than its own file. Then where the script is, and when
# it can run.
CHECKOUT = "uses: actions/checkout\n        with:\n          persist-credentials: false"
SPARSE = f"""id: reporter
        if: runner.os == 'macOS'
        {CHECKOUT}
          sparse-checkout: {SCRIPT}
          sparse-checkout-cone-mode: false
          path: own"""
FIRST = {
    CHECKOUT: (SCRIPT, "failure()"),
    f"{CHECKOUT}\n          fetch-depth: 0": (SCRIPT, "failure()"),
    SPARSE: (f"own/{SCRIPT}", "failure() && steps.reporter.outcome == 'success'"),
}
COLLECT = """if: %s
        run: '"$CRASHES" "$RUNNER_TEMP/crashes"'"""
UPLOAD = """if: %s
        uses: actions/upload-artifact
        with:
          name: mac-crashes-%s
          path: ${{ runner.temp }}/crashes
          if-no-files-found: ignore"""
FALLBACK = "name: Get AnTT as one job compiled it\n"  # Without it the job compiles AnTT.
# The library's job puts the compiler in its place, and starts nothing with that.
PLACED = "install rattle/build/whole/rattle rattle/build/rattle\n"
COMPILER = r"(?<![\w.-])rattle(\.ordered)?(?![\w./-])|\brattle-run\b|\bbazelisk\b"


def jobs(workflows):
    """The text of each job, and the text before its workflow's jobs. Comments and the versions of actions are left out."""
    found = {}
    for file, text in workflows.items():
        before, _, text = re.sub(r"(?m)^ *#.*\n| +#.*$|(?<=uses: )(actions/[\w-]+)@\w+", r"\1", text).partition("\njobs:\n")
        parts = re.split(r"(?m)^ {,2}(?! )(.+)\n", text)[1:] or ["jobs", ""]
        found |= {f"{file} {job.removesuffix(':')}": (body, before) for job, body in zip(parts[::2], parts[1::2])}
    return found


def labels(name, head):
    """The machines that a job names, or None if it says so in a form that isn't known here."""
    if "    uses: ./.github/workflows/" in head:
        return []  # That workflow is read by itself.
    said = re.findall(r"(?m)^    runs-on: (.+)$", head) or [""]
    if name in OWN and said[0] in ("${{ inputs.machine }}", "${{ inputs.machine || 'ubuntu-24.04' }}"):
        return []
    if key := re.fullmatch(r"\$\{\{ matrix\.(?:\w+\.)?(\w+) \}\}", said[0]):
        matrix = head.partition("    strategy:\n")[2]
        said = re.findall(rf"(?m)^ +(?:- )?{key[1]}: (.+)$", matrix)
        if re.search(r"(matrix|include): *\S", matrix) or len(said) != len(re.findall(rf"\b{key[1]}[\"']?:", matrix)):
            return None
        said = [label for value in said for label in re.sub(r"^\[(.*)\]$", r"\1", value).split(", ")]
    return said if said and all(re.fullmatch(r"(ubuntu|macos)-[\w.-]+", label, re.I) for label in said) else None


def starts(above, steps, scripts):
    """What is wrong with a job in WITHOUT."""
    commands = "".join(text for step in steps for text in re.findall(r"(?ms)^ *run:(.*?\n)(?= {,8}\w|\Z)", f"{step}\n"))
    text = "\n".join((above, *steps))
    if len(re.findall(r"\bCRASHES[:=]", text)) > 1:
        yield "CRASHES is set a second time"
    values = dict(re.findall(r"(?m)^ +([A-Z]+): (\S+)$", text))
    text = re.sub(r"\$([A-Z]+)\b", lambda it: values.get(it[1], it[0]), commands.replace(PLACED, ""))
    text = re.sub(r"HEAD:\S+", "", text)
    if re.search(COMPILER, text):
        yield "it starts the compiler"
    found = re.findall(r"""([\w$-]+\.(?:py|sh)|(?<=tools/ci/)[\w-]+|\./dev)\b(?!\.)["']*( [a-z]+(?=\s|$))?""", text)
    if (found := {"".join(script) for script in found}) != scripts:
        yield f"it starts {', '.join(sorted(found))}, and WITHOUT names others"


def keeps(above, steps, artifact):
    """What is wrong with a job in KEEP."""
    place, when = FIRST.get(steps[0], ("", ""))
    if not place:
        yield "the script isn't there before the first program starts"
        return
    text = "\n".join((above, *steps))
    said = re.findall(r"\bCRASHES[:=] *(\S+)", text)
    if not said == re.findall(DECLARED, above) == [place] or "working-directory:" in above:
        yield "CRASHES doesn't name the script"
    if any("continue-on-error:" in part and not part.startswith(FALLBACK) for part in (above, *steps)):
        yield "it goes on after an error, so it may not have failed"
    if COLLECT % when not in steps:
        yield "it doesn't ask for the compiler's crash reports when it has failed"
        return
    after = steps[steps.index(COLLECT % when) + 1 :]
    named = "env.NAME" not in artifact or any({*step.split("\n")} >= NAME for step in steps)
    if after[:1] != [UPLOAD % (when, artifact)] or not named:
        yield "it doesn't upload the reports next, by the name in KEEP"
    if "matrix:" in above and "${{" not in artifact:
        yield "two of its machines would upload to one name"
    if any("uses: actions/upload-artifact\n" not in step for step in after[1:]):
        yield "something runs after the reports were asked for"


def faults(jobs):
    """What is wrong with the jobs on a Mac."""
    wrong, seen = [], set()
    for name, (body, before) in jobs.items():
        head, _, text = body.partition("    steps:\n")
        machines = labels(name, head)
        if machines is not None and not any(label.lower().startswith("macos") for label in machines):
            continue
        seen.add(name)
        other, *steps = map(str.rstrip, re.split(r"(?m)^      - +", text))
        if machines is None:
            found = ["this test can't tell whether it runs on a Mac"]
        elif other or not steps or not all(re.search(r"(?m)^ *(run|uses):", step) for step in steps):
            found = ["this test can't read its steps"]
        elif name in WITHOUT:
            found = starts(f"{before}\n{head}", steps, WITHOUT[name])
        elif name in KEEP:
            found = keeps(f"{before}\n{head}", steps, KEEP[name])
        else:
            found = ["it has to keep the compiler's crash reports, as the job tests of macos.yml does"]
        wrong += [f"{name}: {it}" for it in found]
    return wrong + [f"{name}: there is no such job on a Mac" for name in {*WITHOUT, *KEEP} - seen]


class WorkflowsTest(unittest.TestCase):
    def setUp(self):
        folder = ROOT / ".github/workflows"
        self.jobs = jobs({path.name: path.read_text(encoding="utf-8") for path in folder.glob("*.y*ml")})

    def planted(self, name, old, new, said):
        """One place of a job says something else."""
        body, before = self.jobs[name]
        with self.subTest(name=name, new=new):
            self.assertEqual(body.count(old), 1, old)
            self.noticed(name, body.replace(old, new), before, said)

    def noticed(self, name, body, before, said):
        wrong = faults(self.jobs | {name: (body, before)})
        self.assertEqual([it.partition(said)[0] for it in wrong], [f"{name}: "], wrong)

    def test_each_job_that_runs_the_compiler_on_a_mac_keeps_its_reports(self):
        self.assertEqual(faults(self.jobs), [])

    def test_a_job_that_does_not_is_noticed(self):
        asks, edits = COLLECT % "failure()", "name: Edit what the compiler says and check the result\n"
        crashes = f"    env: {{CRASHES: own/{SCRIPT}}}\n    steps:\n"
        folder = "    defaults: {run: {working-directory: rattle}}\n    steps:\n"
        for name, old, new, said in (
            ("release.yml try", "if: runner.os == 'macOS'", "if: runner.os == 'Linux'", "the script isn't there"),
            ("release.yml try", "CRASHES: own/", "CRASHES: ", "CRASHES doesn't name"),
            ("macos.yml itself", "    steps:\n", crashes, "CRASHES doesn't name"),
            ("macos.yml run", "    steps:\n", crashes, "CRASHES is set a second time"),
            ("macos.yml itself", "    steps:\n", folder, "CRASHES doesn't name"),
            ("macos.yml check-compiler", edits, f"{edits}        continue-on-error: true\n", "it goes on after an error"),
            ("macos.yml tests", f"      - {asks}\n", "", "it doesn't ask"),
            ("macos.yml itself", """'"$CRASHES""", """'echo "$CRASHES""", "it doesn't ask"),
            ("macos.yml pack-macos", asks, f"{asks}\n        working-directory: rattle", "it doesn't ask"),
            ("macos.yml tests", "mac-crashes-${{ env.NAME }}", "mac-crashes-${{ runner.os }}", "it doesn't upload"),
            ("macos.yml tests", "NAME=${PART//[ \\/]/-}", "NAME=$PART", "it doesn't upload"),
            ("macos.yml itself", "if-no-files-found: ignore\n", "if-no-files-found: ignore\n      - run: more\n", "something runs"),
        ):
            self.planted(name, old, new, said)
        with mock.patch.dict(KEEP, {"macos.yml tests": "tests"}):
            self.assertIn("macos.yml tests: two of its machines would upload to one name", faults(self.jobs))

    def test_the_declaration_may_stand_anywhere_in_its_env(self):
        """But all steps have to see it, so it can't be an output of the job or belong to one of the steps."""
        body, before = self.jobs["release.yml try"]
        line, step = f"      CRASHES: own/{SCRIPT}\n", "        with:\n          pattern:"
        self.assertEqual((body.count(line), body.count(step)), (1, 1))
        for beside in ("", "\n", "      OTHER: 1\n", "\n      OTHER: 1\n\n"):
            with self.subTest(beside=beside):
                own = body.replace(line, beside + line)
                self.assertEqual(faults(self.jobs | {"release.yml try": (own, before)}), [])
                output = own.replace(line, f"    outputs:\n{line}")
                later = own.replace(line, "").replace(step, f"        env:\n    {line}{step}")
                for wrong in (output, later):
                    self.noticed("release.yml try", wrong, before, "CRASHES doesn't name")
                # On a Mac's own page it is the workflow that declares it.
                shared = {
                    name: (it, re.sub("(?m)^  CRASHES: ", beside.replace("      ", "  ") + r"\g<0>", env))
                    for name, (it, env) in self.jobs.items()
                }
                self.assertEqual(faults(shared), [])

    def test_the_name_may_stand_anywhere_in_its_step(self):
        body, before = self.jobs["macos.yml tests"]
        [echo] = (line for line in NAME if "echo" in line)
        self.assertEqual(body.count(f"\n{echo}\n"), 1)
        for new in (body.replace(echo, f"\n{echo}"), body.replace("          chmod +x rattle/build/rattle\n", "")):
            self.assertEqual(faults(self.jobs | {"macos.yml tests": (new, before)}), [])

    def test_a_new_job_is_noticed_in_every_form(self):
        start, on = "  new:\n    strategy:\n      matrix:", "    runs-on: ${{ matrix.mac }}\n"
        matrix = f"{start}\n        mac: [ubuntu-24.04]\n"
        for head, said in (
            ("  new:\n    runs-on: ubuntu-24.04\n", None),
            ("  new:\n    runs-on: macOS-26 # the newest\n", "has to keep"),
            (f"{start}\n        mac: [ubuntu-24.04, macos-26]\n{on}", "has to keep"),
            (f"{matrix}        include:\n          - mac: macos-15\n{on}", "has to keep"),
            (f"{matrix}        include: [{{mac: macos-15}}]\n{on}", "can't tell"),
            (f"{matrix}        include:\n          - {{mac: macos-15}}\n{on}", "can't tell"),
            (f"{start} ${{{{ fromJSON(inputs.macs) }}}}\n{on}", "can't tell"),
            (f"  new:\n    strategy: {{matrix: {{mac: [macos-15, macos-26]}}}}\n{on}", "can't tell"),
            (on.join(("  new:\n", "")), "can't tell"),
            ("  new:\n    runs-on:\n      - macos-15\n", "can't tell"),
            ("  new:\n    runs-on: [macos-15]\n", "can't tell"),
            ("  new:\n    runs-on: ${{ inputs.machine || 'ubuntu-24.04' }}\n", "can't tell"),
            ("  new:\n    uses: others/workflows/.github/workflows/mac.yml@main\n", "can't tell"),
            ("  new: {runs-on: macos-15}\n", "can't tell"),
        ):
            with self.subTest(head=head):
                new = jobs({"new.yml": f"on: push\n\njobs:\n{head}    steps:\n      - run: some/script.sh\n"})
                wrong = faults(self.jobs | new)
                self.assertEqual(len(wrong), 1 if said else 0, wrong)
                self.assertIn(said or "", "".join(wrong))

    def test_a_listed_job_that_starts_the_compiler_is_noticed(self):
        build = "run: time rattle/targets/aarch64-macos/tests/whole.sh library\n"
        commands = ("./rattle/build/rattle build", '"$PWD/rattle/build/rattle"', "rattle/rattle-run x.rt", "bazelisk build //a")
        for command in commands:
            for form in ("- run: ", "-  run:  ", "- run:\n          ", "- name: More\n        run: |\n          "):
                self.planted("macos.yml same-library", build, f"{build}      {form}{command}\n", "it starts the compiler")
        self.planted("macos.yml same-library", build, f"{build}      - {{run: rattle/build/rattle}}\n", "this test can't read")
        for new in (build.replace(" library", " build"), f"{build}      - run: rattle/verdict.sh x\n"):
            self.planted("macos.yml same-library", build, new, "it starts")


if __name__ == "__main__":
    unittest.main()
