#!/usr/bin/env python3
"""The script of the compiler's test of itself, with a small script in the compiler's place."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import tests  # noqa: E402

SCRIPT = ROOT / "rattle/compiler/cli/verified/tests/compiles_itself.sh"
LEVELS = ("baseline", "default", "O3")
# It "compiles" itself to a copy that knows its level. Before each thing that it does, it runs what the file `faults` has for that.
COMPILER = """#!/usr/bin/env bash
made_at=program
cat > /dev/null
case "$*" in
  mir*) doing="$made_at mir" ;;
  *--baseline) level=baseline ;;
  *"-O3 --whole-program") level=O3 ;;
  *--unproved) level=default ;;
esac
[ -z "${level-}" ] || doing="$made_at compiles at $level"
echo "$doing" >> done
while IFS='|' read -r when what; do [ "$when" != "$doing" ] || eval "$what"; done < faults
if [ -z "${level-}" ]; then echo "the MIR"; else sed "s/^made_at=.*/made_at=$level/" "$0"; fi
"""
# GNU's, as far as the script uses it.
TIME = """#!/usr/bin/env bash
file=/dev/stderr
while true; do
  case $1 in -a) shift ;; -o) file=$2; shift 2 ;; -f) format=$2; shift 2 ;; *) break ;; esac
done
"$@"; status=$?
[ $status = 0 ] || echo "Command exited with non-zero status $status" >> "$file"
echo "$format" | sed 's/%e/10.5/; s/%U/20/; s/%S/1/; s/%M/2097152/' >> "$file"
exit $status
"""


def newer_bash():
    """macOS has version 3, which has no mapfile."""
    said = subprocess.run(["bash", "-c", "echo $BASH_VERSINFO"], capture_output=True, text=True)
    return int(said.stdout or 0) >= 4


def has_gnu_time():
    return subprocess.run(["bash", "-c", "command time -f yes true"], capture_output=True, text=True).stderr == "yes\n"


@unittest.skipUnless(newer_bash(), "no bash from version 4 on")
class SelfTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.write("program", COMPILER)
        self.write("bin/tar", "#!/bin/sh\necho sources\n")  # a Mac's lacks the options, and its `paste` wants a file
        self.write("bin/paste", '#!/bin/sh\nexec /usr/bin/paste "$@" -\n')
        self.write("crates", "std=library/std/src/lib.rt\nverified=compiler/main.rt,std\n")
        self.write("paths", "")
        self.runs = 0

    def write(self, name, text):
        file = self.folder / name
        file.parent.mkdir(exist_ok=True)
        file.write_text(text)
        file.chmod(0o755)

    def run_script(self, faults, time=TIME):
        """Each fault is what the compiler is doing, and the shell words that it then runs first."""
        text = SCRIPT.read_text(encoding="utf-8")
        for name in ("crates", "paths", "program"):
            self.assertIn(f"{{{name}}}", text)
            text = text.replace(f"{{{name}}}", f"./{name}")
        self.write("script", text)
        self.write("faults", "".join(f"{when}|{what}\n" for when, what in faults.items()))
        if time:
            self.write("bin/time", time)
        self.runs += 1
        scratch = self.folder / f"scratch-{self.runs}"
        scratch.mkdir()
        (self.folder / "done").unlink(missing_ok=True)
        env = {"PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}", "TEST_TMPDIR": str(scratch)}
        return subprocess.run(["bash", "script"], cwd=self.folder, env=env, capture_output=True, text=True, timeout=60)

    def assert_red(self, done, *levels):
        """Exactly these levels are red, and all others are said to have passed."""
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(re.findall(r"(?m)^(\w+): passed$", done.stdout), [it for it in LEVELS if it not in levels])
        self.assertEqual(re.findall(r"(?m)^(\w+): FAILED with status \d+$", done.stdout), list(levels))
        self.assertEqual(done.stdout.splitlines()[-1], f"error: failed at {' '.join(levels)}")

    def test_a_good_compiler_does_everything_at_each_level(self):
        done = self.run_script({})
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        self.assertEqual(re.findall(r"(?m)^(\w+): passed$", done.stdout), list(LEVELS))
        expected = ["program mir"]
        for level in LEVELS:
            expected += [f"program compiles at {level}", f"{level} mir", f"{level} compiles at {level}"]
        self.assertEqual(sorted((self.folder / "done").read_text().splitlines()), sorted(expected))

    def test_the_levels_run_side_by_side(self):
        wait = 'for _ in {1..200}; do [ "$(ls at-* | wc -l)" -lt 3 ] || break; sleep 0.05; done'
        meet = f'touch "at-$level"; {wait}; ls at-* | wc -l >> met'
        done = self.run_script({f"program compiles at {level}": meet for level in LEVELS})
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual((self.folder / "met").read_text().split(), ["3"] * 3)

    def test_one_fault_makes_its_level_red_by_name(self):
        for level in LEVELS:
            for when, what in {
                f"program compiles at {level}": "exit 3",
                f"{level} mir": "echo other",
                f"{level} compiles at {level}": "echo other",
                f"{level} mir ": "exit 3",
                f"{level} compiles at {level} ": "exit 3",
                f"{level} mir  ": "echo the MIR; exit 3",  # the right bytes, and then it fails
            }.items():
                with self.subTest(when=when, what=what):
                    self.assert_red(self.run_script({when.strip(): what}), level)

    def test_a_level_that_is_killed_is_red_by_name(self):
        for level in LEVELS:
            for when in (f"program compiles at {level}", f"{level} mir", f"{level} compiles at {level}"):
                with self.subTest(when):
                    done = self.run_script({when: "kill -9 $$"})
                    self.assert_red(done, level)
                    # In a pipe `cmp` fails too, and the level has its status. The step's own stands beside the step.
                    self.assertIn("  Command exited with non-zero status 137\n", done.stdout)
            with self.subTest("the shell of the level itself", level=level):
                # Without `time` the compiler's parent is that shell.
                done = self.run_script({f"program compiles at {level}": "kill -9 $PPID"}, time="#!/bin/sh\nexit 1\n")
                self.assert_red(done, level)
                self.assertIn(f"{level}: FAILED with status 137\n", done.stdout)

    def test_two_that_fail_at_once_are_both_red_by_name(self):
        for first, second in (LEVELS[:2], LEVELS[1:], LEVELS[::2]):
            with self.subTest(first=first, second=second):
                self.assert_red(self.run_script({f"{first} mir": "exit 3", f"{second} mir": "kill -9 $$"}), first, second)
        self.assert_red(self.run_script({"program mir": "echo other"}), *LEVELS)

    def test_what_a_level_says_is_whole_and_not_mixed(self):
        says = {
            f"{level} mir": f'for n in {{1..300}}; do echo "{level} says $n" >&2; done; [ {level} = default ] || exit 3'
            for level in LEVELS
        }
        done = self.run_script(says)
        self.assert_red(done, "baseline", "O3")
        self.assertEqual(
            re.findall(r"(?m)^(\w+) says (\d+)$", done.stdout), [(level, str(n)) for level in LEVELS for n in range(1, 301)]
        )
        parts = re.split(r"(?m)^\w+: (?:passed|FAILED.*)\n", done.stdout)[1:]
        self.assertEqual(len(parts), len(LEVELS))
        for level, its in zip(LEVELS, parts):
            self.assertEqual(set(re.findall(r"(?m)^(\w+) says", its)), {level})

    def test_it_is_red_if_the_program_makes_no_mir(self):
        done = self.run_script({"program mir": "exit 3"})
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual((self.folder / "done").read_text(), "program mir\n")

    def test_it_prints_what_each_step_took(self):
        done = self.run_script({"O3 mir": "exit 3"})
        step = "     10.5 s     21.0 processor s   2048 MiB"
        self.assertIn(f"before all levels:\n{step}  the program makes the MIR\n", done.stdout)
        passed = f"{step}  the program compiles\n{step}  its result makes the MIR\n{step}  its result compiles\n"
        total = "     31.5 s     63.0 processor s   2048 MiB at most in one process\n"
        self.assertIn(f"baseline: passed\n{passed}{total}default: passed\n{passed}{total}", done.stdout)
        said = "  Command exited with non-zero status 3\n"
        self.assertIn(
            f"O3: FAILED with status 1\n{step}  the program compiles\n{said}{step}  its result makes the MIR\n", done.stdout
        )

    def test_without_gnu_time_it_is_the_same_test(self):
        for time in ("#!/bin/sh\nexit 1\n", "#!/bin/sh\necho 'time: illegal option -- f' >&2; exit 1\n"):
            done = self.run_script({}, time)
            self.assertEqual(done.stdout, "before all levels:\nbaseline: passed\ndefault: passed\nO3: passed\n")
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assert_red(self.run_script({"O3 compiles at O3": "echo other"}, time), "O3")

    @unittest.skipUnless(has_gnu_time(), "no GNU time")
    def test_gnu_time_gives_the_figures(self):
        done = self.run_script({"default mir": "kill -9 $$"}, time=None)
        self.assert_red(done, "default")
        self.assertEqual(
            len(re.findall(r"(?m)^ +\d+\.\d s +\d+\.\d processor s +\d+ MiB  (?:the program|its result) ", done.stdout)), 9
        )
        self.assertIn("  Command terminated by signal 9\n", done.stdout)


class Steps(unittest.TestCase):
    """What the script prints, in a full run where it passes."""

    def test_a_full_run_keeps_and_prints_them(self):
        rules = (SCRIPT.parent / "BUILD.bazel").read_text(encoding="utf-8")
        self.assertIn(f'name = "{tests.SELF_TEST.partition(":")[2]}"', rules)
        self.assertEqual(tests.SELF_TEST.partition(":")[0], f"//{SCRIPT.parent.relative_to(tests.RATTLE)}")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tests, "RATTLE", Path(folder)):
            # An older run's log, in the place where Bazel usually has the newest one.
            old = Path(folder, "bazel-testlogs/compiler/cli/verified/tests/compiles_itself_test/test.log")
            old.parent.mkdir(parents=True)
            old.write_text("before all levels:\n  99.9 s\n")
            log, events = Path(folder, "its own.log"), Path(folder, "events.json")
            log.write_text("before all levels:\n  10.5 s\n")

            def event(label, status, file, **more):
                output = [{"name": "test.xml", "uri": old.as_uri()}, {"name": "test.log", "uri": file.as_uri()}]
                return json.dumps(
                    {"id": {"testResult": {"label": label}}, "testResult": {"status": status, "testActionOutput": output, **more}}
                )

            def kept(status, *lines):
                each = [(tests.SELF_TEST, status), ("//other:test", "PASSED")]
                ends = [
                    json.dumps({"id": {"testSummary": {"label": label}}, "testSummary": {"overallStatus": its}})
                    for label, its in each
                ]
                events.write_text("".join(line + "\n" for line in (*lines, *ends)))
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    found = tests.results(events, dict.fromkeys(dict(each), "PASSED"), 0)
                self.assertEqual(found["//other:test"], {"status": "PASSED", "seconds": 0.0})
                self.assertEqual(found[tests.SELF_TEST]["status"], status)
                return found[tests.SELF_TEST].get("steps"), printed.getvalue()

            passed = event(tests.SELF_TEST, "PASSED", log)
            around = event(tests.SELF_TEST, "FAILED", old), passed, event("//other:test", "PASSED", old)
            self.assertEqual(
                kept("PASSED", *around), (["before all levels:", "  10.5 s"], f"{tests.SELF_TEST}:\n{log.read_text()}")
            )
            for status in ("FAILED", "NO STATUS"):
                self.assertEqual(kept(status, passed), (None, ""))
            for before in ({"cachedLocally": True}, {"executionInfo": {"cachedRemotely": True}}):
                steps, said = kept("PASSED", event(tests.SELF_TEST, "PASSED", log, **before))
                self.assertIsNone(steps)
                self.assertRegex(said, f"^{tests.SELF_TEST} passed before and didn't run again.*\n$")
            log.unlink()
            for lines in ([passed], [], [around[0], around[2]]):
                steps, said = kept("PASSED", *lines)
                self.assertIsNone(steps)
                self.assertRegex(said, f"^::warning::Can't read the log of {tests.SELF_TEST}, which passed.*\n$")


if __name__ == "__main__":
    unittest.main()
