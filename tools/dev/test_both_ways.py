# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A run that asks AnTT both ways is red unless each step was compared, or is one of the few that needn't be."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import arm64_shares  # noqa: E402
import both_ways  # noqa: E402
import shares  # noqa: E402
import tests  # noqa: E402

BIN = "bazel-out/k8-fastbuild/bin"
CORE = "library/core/core.theorem"
FIRST, LAST = "both, by the bytes first", "both, by the bytes last"
# What a step on Linux writes.
NUMBERS = """question-us 1500000
bytes 2000000000
before-kb 1048576 2097152
question-kb 3145728 3145728
today-us 4000000
today-kb 3145728 8388608
today-read 520000000 bytes of interfaces, read in 100000 us, xxh64 in 50000 us
project-us 700000
project-kb 4194304 8388608
by-bytes-us 5000000
by-bytes-kb 1048576 9437184
by-bytes-read 520000000 bytes of interfaces, read in 100000 us, xxh64 in 50000 us
looked-at 400000000 bytes of interfaces, read in 30000 us, xxh64 in 40000 us
compared 156000000 bytes of a checked folder in 200000 us"""


class BothWays(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.rattle, self.count = Path("rattle"), 0
        (self.rattle / both_ways.MARKS).mkdir(parents=True)
        for patch in (
            mock.patch.object(both_ways, "with_axioms", return_value={"//compiler/cli/rattle:rattle"}),
            mock.patch.dict(os.environ, clear=True),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def step(self, step, content="proof", record="", bin=BIN):
        """What Bazel leaves of a step that ended."""
        output = self.rattle / bin / step
        output.with_name(f"{output.name}.cache").mkdir(parents=True)
        output.write_text(content)
        if record:
            folder = output.with_name(f"{output.name}.record")
            folder.mkdir()
            (folder / record).touch()

    def mark(self, step, how=LAST, more="", name="a" * 64, ended=".ended", place=None):
        """What one check in it leaves."""
        self.count += 1
        file = self.rattle / both_ways.MARKS / f"{name}.{self.count:08x}{ended}"
        file.write_text("\n".join((place or f"{BIN}/{step}.cache", how, more)))
        return file

    def compared(self, step, how=LAST, **more):
        self.step(step, **more)
        return self.mark(step, how, NUMBERS)

    def looked_at(self, *once):
        return both_ways.looked_at(self.rattle, set(once), both_ways.with_axioms())

    def test_a_step_counts_if_each_of_its_checks_went_both_ways(self):
        self.compared(CORE, record="0" * 64 + ".tar")
        self.mark(CORE, FIRST, NUMBERS)
        self.compared("tests/a/a.verdict")
        found, numbers, *wrong = self.looked_at()
        self.assertEqual((found, wrong), ({"both": {CORE: ["0" * 64], "tests/a/a.verdict": [""]}}, [[], []]))
        self.assertEqual({numbers[CORE][name] for name in ("checks", "bytes")}, {2, 4_000_000_000})
        # Both checks are of one process, so its peak isn't the sum.
        self.assertEqual((numbers[CORE]["most-by-bytes-kb"], numbers[CORE]["today-us"]), (9437184, 8_000_000))
        lines, fault = both_ways.report(self.rattle, 3, "0")
        self.assertEqual(fault, "")
        self.assertIn("2 steps asked AnTT both ways, 1 of their 3 checks by the bytes first", lines[0])
        self.assertIn(f"9.0 GiB after both ways, 8.0 after one: {CORE}", lines)
        self.assertEqual(json.loads(Path("both-3.json").read_text())["steps"], found)

    def test_the_folder_of_a_checked_logic_is_a_step(self):
        folder = self.rattle / BIN / "bazel/checked_logic.logic"
        (folder / "records").mkdir(parents=True)
        for name in ("begun", "libraries"):
            (folder / name).touch()
        self.assertEqual(self.looked_at()[2][0], "bazel/checked_logic.logic ran, and no check of it left a mark")
        self.mark("", place=f"{BIN}/bazel/checked_logic.logic")
        self.assertEqual(self.looked_at()[::2], ({"both": {"bazel/checked_logic.logic": [""]}}, []))
        self.assertFalse(self.looked_at()[3])

    def test_a_step_that_was_not_compared_makes_the_job_red(self):
        def begun():
            self.mark(CORE, ended="")

        def beside_another(why):
            self.mark(CORE)
            self.mark(CORE, "today", f"why {why}", "none")

        problem = "it has a problem already"
        cases = [
            ("ran, and no check of it left a mark", lambda: None),
            (f"wasn't compared. {problem}", lambda: self.mark(CORE, "today", f"why {problem}", "none")),
            (f"wasn't compared. {problem}", lambda: beside_another(problem)),
            # Only the list of targets says who may rest on an axiom.
            (f"wasn't compared. {both_ways.AXIOM}", lambda: self.mark(CORE, "today", f"why {both_ways.AXIOM}", "none")),
            ("wasn't compared. an interface is damaged", lambda: self.mark(CORE, more="uncompared an interface is damaged")),
            ("wasn't compared. it began and didn't end", begun),
        ]
        for number, (expected, leave) in enumerate(cases):
            with self.subTest(expected, number=number):
                self.setUp()
                self.compared("library/std/std.typing")
                self.step(CORE)
                leave()
                found, _, errors, differed = self.looked_at("//library/std:std")
                self.assertEqual((errors, differed, list(found["wrong"])), ([f"{CORE} {expected}"], [], [CORE]))
                lines, fault = both_ways.report(self.rattle, 3, "0")
                self.assertEqual(fault, f"error: {CORE} {expected}")
                self.assertIn(f"- NOT COMPARED: {CORE} {expected}", lines)

    def test_a_step_whose_two_ways_differ_says_so(self):
        """It doesn't end, so Bazel leaves nothing of it. Its mark is all that shows that this was no lack of memory."""
        self.compared("library/std/std.typing")
        why = "antt answers a check and the bytes of its question differently: it accepts both, with other interface"
        file = self.mark(CORE, more=f"question-us 7\nfault {why}")
        found, _, *wrong = self.looked_at()
        self.assertEqual((list(found), wrong), (["both"], [[], [f"{CORE}: {why}"]]))
        kept = Path(both_ways.DIFFERS, file.name.removesuffix(".ended"))
        (file.parent / kept).mkdir(parents=True)
        self.step("tests/a/a.verdict")  # which wasn't compared, and that matters less
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            lines, fault = both_ways.report(self.rattle, 3, "0")
        differs = f"{CORE}: {why}, with both outputs in {kept}"
        self.assertEqual(fault, f"error: {differs}, and 1 more")
        self.assertIn(f"- DIFFERENT: {differs}", lines)
        self.assertEqual(said.getvalue(), f"::error title=The two ways of asking AnTT differ::{differs}\n")
        self.assertEqual(json.loads(Path("both-3.json").read_text())["differed"], [differs])

    def test_marks_that_nobody_understands_make_the_job_red(self):
        cases = {
            "belongs to no step that ended": lambda: self.mark("library/gone/gone.theorem"),
            "unknown mark": lambda: self.mark(CORE, name="other"),
            "unknown line": lambda: self.mark(CORE, more="bytes many"),
            "doesn't say how the check was answered": lambda: self.mark(CORE, "today"),
            "but 'both'": lambda: self.mark(CORE, "both"),
        }
        for expected, leave in cases.items():
            with self.subTest(expected):
                self.setUp()
                self.compared(CORE)
                leave()
                lines, fault = both_ways.report(self.rattle, 3, "0")
                self.assertIn(expected, "\n".join(lines))
                self.assertIn(expected, fault)

    def test_these_need_not_be_compared_here(self):
        self.step("library/core/core.typing", record="1" * 64 + ".taken")
        self.step("compiler/types/types.theorem", record="2" * 64 + ".tar")
        self.step("tests/run/run_io.theorem", content="")
        self.step("compiler/cli/rattle/rattle.linked-theorem")
        self.mark("compiler/cli/rattle/rattle.linked-theorem", "today", f"why {both_ways.AXIOM}", "none")
        found, _, *wrong = self.looked_at("//compiler/types:types")
        self.assertEqual(wrong, [[], []])
        expected = {
            "taken": {"library/core/core.typing": ["1" * 64]},
            "once": {"compiler/types/types.theorem": ["2" * 64]},
            "nothing": {"tests/run/run_io.theorem": [""]},
            "axiom": {"compiler/cli/rattle/rattle.linked-theorem": [""]},
        }
        self.assertEqual(found, expected)
        # Without another job that compares the rest, nothing was compared at all.
        self.assertIn("no step went both ways", self.looked_at()[2])

    def test_each_target_that_parts_share_is_compared_by_one_of_its_makers(self):
        for parts in (17, 12):
            plan = shares.plan(shares.table(), parts)
            once = {part: set(both_ways.asked_once(part, str(parts))) for part in plan}
            for label in shares.costs():
                [compares] = [part for part in plan if label not in once[part]]
                self.assertIn(label, plan[compares])
            for label in both_ways.LOGICS:
                self.assertEqual([part for part in plan if label not in once[part]], [1])
            every = len(shares.costs()) + len(both_ways.LOGICS)
            self.assertEqual({len(its) for part, its in once.items() if not plan[part]}, {every})

    def test_no_run_on_main_or_a_tag_asks_both_ways(self):
        self.assertEqual(both_ways.turn(["--define=checked=off"]), "")
        for given in ("0", "1"):
            self.assertEqual(both_ways.turn([f"--define=both_ways={given}"]), given)
            with mock.patch.dict(os.environ, BOTH_WAYS=given, GITHUB_REF_TYPE="branch", GITHUB_REF_NAME="work"):
                self.assertEqual(both_ways.turn(), given)
                self.assertEqual(both_ways.turn(["--define=both_ways=off"]), "")
            for where in ({"GITHUB_REF_NAME": "main"}, {"GITHUB_REF_TYPE": "tag", "GITHUB_REF_NAME": "v1"}):
                with mock.patch.dict(os.environ, where, BOTH_WAYS=given), self.assertRaises(SystemExit):
                    both_ways.turn()
        with mock.patch.dict(os.environ, BOTH_WAYS="yes"), self.assertRaises(SystemExit):
            both_ways.turn()

    def test_only_these_files_know_how_to_ask_both_ways(self):
        """Not verdict.sh, the recheck, a release, or what a program's test runs."""

        def having(pattern, *where):
            words = ["git", "grep", "-lE", pattern, "--", *where, ":!*.md", ":!tools/dev/test_*"]
            return set(subprocess.run(words, cwd=ROOT, check=True, capture_output=True, text=True).stdout.split())

        facade = "rattle/compiler/antt-facade/src/check/question"
        variables = {"rattle/bazel/checked.bzl", "tools/dev/check_kept.py", f"{facade}/both.rs", f"{facade}/marks.rs"}
        self.assertEqual(having("RATTLED_(BOTH_WAYS|QUESTIONS)", "."), variables)
        sources = (f":!*.{ending}" for ending in ("antt", "rs", "rt", "agda", "dump"))
        self.assertEqual(having("both_ways|BOTH_WAYS|both-ways", ".", *sources), KNOW)


class Jobs(unittest.TestCase):
    """What the jobs of such a run ask of Bazel."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        Path("build/checked").mkdir(parents=True)
        labels = ("//a:a_test", tests.VARIANTS, tests.NAMES)
        changed = {"RATTLE": Path(folder.name), "COMPILERS": (), "LONG": (), "features": set}
        changed |= {"compilers_below": lambda _: [], "users": lambda _: {}, "query": lambda *_, **_more: []}
        changed["group_of"] = lambda _labels, _needed, part, *_: [labels[int(part in tests.VARIANTS_PARTS)]]
        rules = {label: {"name": label, "ruleClass": "a_test", "attribute": []} for label in labels}
        changed["all_targets"] = lambda named: {label: rule for label, rule in rules.items() if label in (named or labels)}
        for patch in (
            mock.patch.multiple(tests, **changed),
            mock.patch.object(shares, "RATTLE", Path(folder.name)),
            mock.patch.dict(os.environ, clear=True),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_by(self, action, *arguments):
        """The words for Bazel, and what the action returns."""
        ran = mock.Mock(return_value=mock.Mock(returncode=0))
        with mock.patch.object(subprocess, "run", ran), contextlib.redirect_stdout(io.StringIO()):
            ended = action(*arguments)
        words = ran.call_args.args[0] if ran.called else []
        return words[words.index("bazelisk") + 1 :] if words else [], ended

    def asking(self, words):
        names = ("both_ways", "questions", "asked_once")
        return [word for word in words if word.startswith(tuple(f"--define={name}=" for name in names))]

    def test_a_part_asks_the_same_for_its_share_and_for_all_else(self):
        # Part 4 proves the library itself, for a test that reads its files. Others compare those steps.
        for part in (2, 4):
            os.environ.pop("BOTH_WAYS", None)
            words, _ = self.run_by(tests.main, part, 17, "--define=checked=run")
            self.assertEqual((words[0], self.asking(words)), ("test", []))
            self.assertFalse(Path(f"both-{part}.json").exists())
            os.environ["BOTH_WAYS"] = "1"
            words, _ = self.run_by(tests.main, part, 17, "--define=checked=run")
            folder = Path(both_ways.MARKS).resolve()
            once = ",".join(both_ways.asked_once(part, 17))
            expected = ["--define=both_ways=1", f"--define=questions={folder}", f"--define=asked_once={once}"]
            self.assertEqual((words[0], self.asking(words)), ("build", expected))
            self.assertTrue(Path(f"both-{part}.json").exists())
        with mock.patch.object(tests, "query", lambda *_, **_more: list(shares.costs())):
            words, _ = self.run_by(shares.prove, 2, 17)
        once = ",".join(both_ways.asked_once(2, 17))
        self.assertEqual(self.asking(words), [*expected[:2], f"--define=asked_once={once}"])
        self.assertIn(f"--sandbox_writable_path={folder}", words)

    def test_named_targets_are_tested_and_take_no_earlier_proof(self):
        words, _ = self.run_by(tests.main, 1, 1, "//a:a_test")
        self.assertIn("--define=checked=keep", words)
        words, fault = self.run_by(tests.main, 1, 1, "--define=both_ways=0", "//a:a_test")
        self.assertEqual((words[0], [word for word in words if word.startswith("--define=checked=")]), ("test", []))
        self.assertFalse([word for word in words if word.startswith("--define=asked_once=")])
        # Python writes what `main` returns as the last line, and ends with status 1.
        self.assertEqual(fault, "error: no step went both ways")
        self.assertIn("no step went both ways", Path("both-1.json").read_text())
        words, said = self.run_by(tests.main, 1, 1, "--define=both_ways=0", "--define=checked=keep", "//a:a_test")
        self.assertEqual(
            (words, said.partition("\n")[0]), ([], "error: a run that asks AnTT both ways takes no proof from an earlier one")
        )

    def test_such_a_run_takes_nothing_from_earlier_ones_and_is_no_evidence(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        jobs = dict(zip(*[iter(re.split(r"^  ([\w-]+):\n", workflow.split("\njobs:\n")[1], flags=re.MULTILINE)[1:])] * 2))
        proving = {"test": "${{ matrix.part }}", "macos-std": "macos-std", "arm64": "${{ matrix.target }}-${{ matrix.loads }}"}
        for name, job in jobs.items():
            head, _, steps = job.partition("    steps:\n")
            self.assertEqual("      BOTH_WAYS: ${{ inputs.both_ways }}\n" in head, name in proving, name)
            # Each attempt keeps its own, since a job that found a difference may find none when it is started again.
            keeps = rf"\n          name: both-{re.escape(proving.get(name, ''))}-\$\{{\{{ github.run_attempt \}}\}}( #.*)?\n"
            keeps += r"          path: both-\*\.json\n          if-no-files-found: error\n"
            self.assertEqual(len(re.findall(keeps, steps)), name in proving, name)
            keeps = f"\n          name: {both_ways.DIFFERS}-{proving.get(name, '1')}-${{{{ github.run_attempt }}}}\n"
            keeps += f"          path: rattle/{both_ways.MARKS}/{both_ways.DIFFERS}\n"
            self.assertEqual(steps.count(keeps), name in (*proving, "trial"), name)
        # The last job of all tests lets a merge go on and later runs take the proofs. The one of such a run has another name.
        for name in ("same-compiler", "model", "all-tests"):
            [when] = re.findall(r"^    if: .*$", jobs[name], re.MULTILINE)
            self.assertIn("&& !inputs.both_ways }}", when)
        last = jobs["both-ways"]
        self.assertIn("    name: both ways\n    if: ${{ !cancelled() && !inputs.targets && inputs.both_ways }}\n", last)
        steps = {it.partition("\n")[0]: it for it in last.split("\n      - name: ")[1:]}
        for name in list(steps)[2:-1]:  # after the first one, which looks at the other jobs, and the checkout
            self.assertRegex(
                steps[name], r"\n        if: \$\{\{ !cancelled\(\) && steps.checkout.outcome == 'success'( && .*)? \}\}\n"
            )
        # Whoever opens the last job sees at its end which step differs, and in what.
        commands = ["shares.py compare found", "arm64_shares.py compare loads", "both_ways.py compare both found"]
        self.assertEqual(re.findall(r"\n        run: python3 tools/ci/(.*)", last), commands)
        # The test jobs look for earlier proofs only if they don't share, and then such a run stops at once.
        whether, *others = (
            f"\n      - name: {it}\n"
            for it in (
                "Have the test jobs hand each other proofs, unless two differed lately",
                "Stop a run that asks AnTT both ways if the test jobs don't hand each other proofs",
                "Look for library proofs from a full run of a commit in main",
                "Look for compiler theorems from a full run that reached main",
                "Look for this compiler's target proofs in a full run that reached main",
            )
        )
        self.assertTrue(workflow.split(whether)[1].startswith("        id: sharing\n"))
        self.assertEqual(sorted(others, key=workflow.index), others)
        for step, condition in zip(
            others,
            (
                "inputs.both_ways && !steps.sharing.outputs.sharing",
                "&& !steps.sharing.outputs.sharing",
                "&& !env.SHARING",
                "&& !inputs.both_ways",
            ),
        ):
            self.assertIn(f"{condition} }}}}\n", workflow.split(step)[1].split("\n\n")[0])
        self.assertIn("\n          exit 1\n", workflow.split(others[0])[1].split("      - name:")[0])


# The rules, what a job runs, and what starts it.
KNOW = {
    ".github/workflows/tests.yml",
    "dev",
    "rattle/bazel/checked.bzl",
    "rattle/bazel/proofs.bzl",
    "tools/ci/both_ways.py",
    "tools/ci/shares.py",
    "tools/ci/tests.py",
    "tools/dev/check_kept.py",
    "tools/dev/on_github.py",
}


class LastJob(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        Path("found").mkdir()
        Path("found/results-1-of-2.json").write_text("{}")
        self.reports = {name: self.data() for name in ("1", "2", "macos-std", *arm64_shares.JOBS)}

    def data(self, **steps):
        steps = steps or {"both": {CORE: ["1"]}}
        return {"turn": "1", "errors": [], "differed": [], "steps": steps, "numbers": {CORE: Counter(checks=1)}}

    def attempt(self, number, name, data):
        folder = Path("reports", f"both-{name}-{number}")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "both-1.json").write_text(json.dumps(data))

    def compare(self):
        for name, data in self.reports.items():
            self.attempt(1, name, data)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            both_ways.compare("reports", "found")
        return said.getvalue()

    def is_red(self, expected):
        with self.assertRaises(SystemExit) as why:
            self.compare()
        self.assertIn(expected, str(why.exception))

    def test_what_a_job_left_to_another_was_compared_there(self):
        self.reports["2"] = self.data(once={CORE: ["1"]}, taken={CORE: ["1"]})
        self.assertIn("6 steps asked AnTT both ways", self.compare())
        # The logic doesn't go through checked.sh, so it has no key.
        self.reports["2"] = self.data(once={"bazel/checked_logic.logic": [""]})
        self.reports["1"]["steps"]["both"]["bazel/checked_logic.logic"] = [""]
        self.compare()

    def test_a_step_that_no_job_compared_is_red(self):
        for how in ("once", "taken"):
            self.reports["2"] = self.data(**{how: {"library/std/std.theorem": ["1"]}})
            self.is_red("library/std/std.theorem was left to another job, and none compared it")
            self.reports["2"] = self.data(**{how: {CORE: ["2"]}})
            self.is_red(f"{CORE} was left to another job, and none compared it with the key 2")

    def test_another_targets_step_with_the_same_path_does_not_count(self):
        name, other = "aarch64-linux-ordered", "aarch64-linux-plain"
        self.reports[name] = self.data(taken={CORE: ["1"]})
        self.compare()
        self.reports[other] = self.data(both={"library/std/std.theorem": ["1"]})
        self.is_red(f"{CORE} was left to another job")

    def test_a_job_without_a_report_or_with_a_fault_is_red(self):
        data = self.reports.pop("2")
        self.is_red("no report of 2")
        self.reports["2"] = dict(data, errors=["a step ran, and no check of it left a mark"])
        self.is_red("2: a step ran, and no check of it left a mark")
        self.reports["2"] = dict(data, turn="0")
        self.is_red("different turns")
        self.reports["2"] = data
        self.reports["3"] = data
        self.is_red("an unknown report of 3")

    def test_a_job_that_is_started_again_can_not_hide_a_difference(self):
        self.reports["2"] = dict(self.data(), errors=["the machine was full"])
        self.is_red("2: the machine was full")
        self.attempt(10, "2", self.data())
        self.compare()
        self.attempt(9, "2", dict(self.data(), differed=["a step: it accepts the bytes"]))
        self.reports["1"] = dict(self.data(), errors=["the machine was full"])
        self.is_red("error: a step: it accepts the bytes (in the artifact differs-2-9), and 1 more")


if __name__ == "__main__":
    unittest.main()
