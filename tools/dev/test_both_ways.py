# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A run that asks AnTT both ways is red unless each step was compared, or is one of the few that needn't be."""

import contextlib
import io
import json
import os
import re
import shutil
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
import earlier  # noqa: E402
import shared_library  # noqa: E402
import shares  # noqa: E402
import tests  # noqa: E402

BIN = "bazel-out/k8-fastbuild/bin"
CAN_BE_EMPTY = ("library/core/core.tests.theorem", "tests/run/run_io_harness.theorem", "tests/run/run_io_harness.verdict")
CORE = "library/core/core.theorem"
FIRST, LAST = "both, by the bytes first", "both, by the bytes last"


def answer(**others):
    """What a step keeps, each part with a sum of its own."""
    parts = dict.fromkeys(("interface", "record", "computed", "described", "files"), "0")
    return " ".join(["answer", *(f"{name}={digit * 16}" for name, digit in (parts | others).items())])


OPENED = f"opened 812 files of checked folders, {'0' * 64}"
ASKED = f"sums folders={'0' * 16} has_few_mounts={'1' * 16}\n{OPENED}\n{answer()}"
# What a step on Linux writes.
NUMBERS = f"""question-us 1500000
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
compared 156000000 bytes of a checked folder in 200000 us
{ASKED}"""


def listed(name, attempt, conclusion="success", began=True, later=0):
    """A job as GitHub lists it. If it isn't started again, it stands there for later attempts too, with the same times. The step
    that asks has no conclusion if its machine was lost, and no time if the job didn't get that far."""
    target, _, loads = name.rpartition("-")
    time = f"2027-01-01T{attempt + 10}:00:00Z"
    asks = {"name": "Test" if name.isdigit() else "Prove", "conclusion": conclusion, "started_at": time if began else None}
    steps = [{"name": "Get the commit", "conclusion": "success", "started_at": time}, asks]
    name = f"test ({name})" if name.isdigit() else f"arm64 ({target}, {loads} loads)" if name in arm64_shares.JOBS else name
    return {"name": name, "run_attempt": attempt + later, "started_at": time, "steps": steps}


def last_job(*jobs):
    """What the last job says, and its last words. GitHub lists each attempt that left a report, and then these jobs."""
    there = (it.name.removeprefix("both-").rpartition("-") for it in Path("reports").iterdir())
    jobs = [*(listed(name, int(attempt)) for name, _, attempt in there), *jobs]

    def get(path):
        assert path == "runs/13/jobs?filter=all&per_page=100", path
        return json.dumps({"total_count": len(jobs), "jobs": [it | {"id": number} for number, it in enumerate(jobs)]})

    said = io.StringIO()
    with (
        contextlib.redirect_stdout(said),
        mock.patch.object(earlier, "get", get),
        mock.patch.dict(os.environ, GITHUB_RUN_ID="13"),
    ):
        try:
            both_ways.compare("reports", "found")
        except SystemExit as why:
            return said.getvalue(), str(why)
    return said.getvalue(), ""


class Marks(unittest.TestCase):
    """What the steps of a job leave."""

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

    def mark(self, step, how=LAST, more=ASKED, name="a" * 64, ended=".ended", place=None):
        """What one check in it leaves."""
        self.count += 1
        file = self.rattle / both_ways.MARKS / f"{name}.{self.count:08x}{ended}"
        file.write_text("".join(f"{line}\n" for line in (place or f"{BIN}/{step}.cache", how, more)))
        return file

    def cut(self, file, count):
        """The process ended within a write, or before the first."""
        file.write_bytes(file.read_bytes()[: -count - 1])

    def compared(self, step, how=LAST, **more):
        self.step(step, **more)
        return self.mark(step, how, NUMBERS)


class BothWays(Marks):
    def looked_at(self, *once):
        """And at the end what wasn't compared, what differed, and what nobody knows the end of."""
        checks, questions, *lasting = both_ways.told(self.rattle)
        found, numbers, errors = both_ways.looked_at(self.rattle, checks, set(once), both_ways.with_axioms())
        return found, numbers, questions, errors, *lasting

    def test_a_step_counts_if_each_of_its_checks_went_both_ways(self):
        self.compared(CORE, record="0" * 64 + ".tar")
        self.mark(CORE, FIRST, NUMBERS)
        self.compared("tests/a/a.verdict")
        found, numbers, _, *wrong = self.looked_at()
        self.assertEqual((found, wrong), ({"both": {CORE: ["0" * 64], "tests/a/a.verdict": [""]}}, [[], [], []]))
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
        self.assertEqual(self.looked_at()[3][0], "bazel/checked_logic.logic ran, and no check of it left a mark")
        self.mark("", place=f"{BIN}/bazel/checked_logic.logic")
        found, _, _, *wrong = self.looked_at()
        self.assertEqual((found, wrong), ({"both": {"bazel/checked_logic.logic": [""]}}, [[], [], []]))

    def test_a_step_that_was_not_compared_makes_the_job_red(self):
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
        ]
        for number, (expected, leave) in enumerate(cases):
            with self.subTest(expected, number=number):
                self.setUp()
                self.compared("library/std/std.typing")
                self.step(CORE)
                leave()
                found, _, _, *wrong = self.looked_at("//library/std:std")
                self.assertEqual((wrong, list(found["wrong"])), ([[f"{CORE} {expected}"], [], []], [CORE]))
                lines, fault = both_ways.report(self.rattle, 3, "0")
                self.assertEqual(fault, f"error: {CORE} {expected}")
                self.assertIn(f"- NOT COMPARED: {CORE} {expected}", lines)

    def test_a_step_with_an_unfinished_check_was_not_compared_even_if_it_ended(self):
        """And nothing is said twice."""
        self.compared("library/std/std.typing")
        self.step(CORE)
        self.mark(CORE)
        self.mark(CORE, more="unnamed this", ended="")
        found, _, _, *wrong = self.looked_at()
        unfinished = f"{CORE}: {both_ways.UNFINISHED}"
        self.assertEqual((wrong, list(found["wrong"])), ([[], [], [unfinished]], [CORE]))
        lines, fault = both_ways.report(self.rattle, 3, "0")
        self.assertEqual(fault, f"error: {unfinished}")
        self.assertIn(f"- NOT FINISHED: {unfinished}", lines)
        self.assertEqual(json.loads(Path("both-3.json").read_text())["unfinished"], [unfinished])

    def test_a_step_whose_two_ways_differ_says_so(self):
        """It doesn't end, so Bazel leaves nothing of it. Its mark is all that shows that this was no lack of memory."""
        self.compared("library/std/std.typing")
        why = "antt answers a check and the bytes of its question differently: it accepts both, with other interface"
        file = self.mark(CORE, more=f"question-us 7\nfault {why}")
        found, _, _, *wrong = self.looked_at()
        self.assertEqual((list(found), wrong), (["both"], [[], [f"{CORE}: {why}"], []]))
        kept = Path(both_ways.DIFFERS, file.name.removesuffix(".ended"))
        (file.parent / kept).mkdir(parents=True)
        self.step("tests/a/a.verdict")  # which wasn't compared, and that matters less
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            lines, fault = both_ways.report(self.rattle, 3, "0")
        differs = f"{CORE}: {why}, with both outputs in {kept}"
        self.assertEqual(fault, f"error: {differs}, and 1 more")
        self.assertIn(f"- DIFFERENT: {differs}", lines)
        self.assertEqual(said.getvalue(), f"::error title=AnTT gave one question two answers::{differs}\n")
        self.assertEqual(json.loads(Path("both-3.json").read_text())["differed"], [differs])

    def test_marks_that_nobody_understands_make_the_job_red(self):
        cases = {
            "belongs to no step that ended": lambda: self.mark("library/gone/gone.theorem"),
            "unknown mark": lambda: self.mark(CORE, name="other"),
            "no step writes in '/home'": lambda: self.mark(CORE, place="/home"),
            "no step writes in ''": lambda: self.mark(CORE, place="\n"),
            "no end of the line 'answer n'": lambda: self.cut(self.mark(CORE, more="answer no"), 1),
            "unknown line": lambda: self.mark(CORE, more="bytes many"),
            "doesn't say how the check was answered": lambda: self.mark(CORE, "today"),
            "but 'both'": lambda: self.mark(CORE, "both"),
            "doesn't say what was asked, or what the step keeps": lambda: self.mark(CORE, more="bytes 7"),
            "or what the step keeps of the answer": lambda: self.mark(CORE, more=ASKED.rpartition("\n")[0]),
            "unknown line 'answer yes'": lambda: self.mark(CORE, more="answer yes"),
            "unknown line 'opened all'": lambda: self.mark(CORE, more="opened all"),
            "unknown line 'sums folders=0'": lambda: self.mark(CORE, more="sums folders=0"),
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
        for step in CAN_BE_EMPTY:
            self.step(step, content="")
        self.step("compiler/cli/rattle/rattle.linked-theorem")
        self.mark("compiler/cli/rattle/rattle.linked-theorem", "today", f"why {both_ways.AXIOM}", "none")
        found, _, _, *wrong = self.looked_at("//compiler/types:types")
        self.assertEqual(wrong, [[], [], []])
        expected = {
            "taken": {"library/core/core.typing": ["1" * 64]},
            "once": {"compiler/types/types.theorem": ["2" * 64]},
            "nothing": {step: [""] for step in CAN_BE_EMPTY},
            "axiom": {"compiler/cli/rattle/rattle.linked-theorem": [""]},
        }
        self.assertEqual(found, expected)
        # Without another job that compares the rest, nothing was compared at all.
        self.assertIn("no step went both ways", self.looked_at()[3])

    def test_an_empty_output_says_nothing_of_any_other_step(self):
        """A sliced crate's typing step writes `passed`, and nobody reads that. So nobody else would miss its check."""
        others = (
            "library/global/global.typing",
            "library/global/global.contracts",
            "library/global/global.theorem",
            "library/global/global.tests.contracts",
            "library/global/global.tests.linked-theorem",
            "tests/run/run_harness.theorem",
            "tests/run/run_harness.verdict",
            "tests/run/run_io.verdict",
        )
        for step in (*others, *CAN_BE_EMPTY):  # and nothing but that excuses these
            with self.subTest(step):
                self.setUp()
                self.compared(CORE)
                self.step(step, content="" if step in others else "proof")
                found, _, _, *wrong = self.looked_at()
                expected = [f"{step} ran, and no check of it left a mark"]
                self.assertEqual((found, wrong), ({"both": {CORE: [""]}, "wrong": {step: [""]}}, [expected, [], []]))

    def test_a_question_with_two_answers_in_one_job_is_red_and_both_outputs_are_kept(self):
        """Nothing differed inside either step, and neither says so."""
        typing = "library/core/core.typing"
        for number, name in enumerate("abcd"):
            for step, its in ((CORE, {}), (typing, {"computed": "2", "files": "3"})):
                folder = f"{number}/{step}"
                self.step(folder, content=step)
                (self.rattle / BIN / f"{folder}.cache/Own.oantt").write_text("checked")
                self.mark(folder, more=ASKED.replace(answer(), answer(**its)), name=name * 64)
        self.mark(f"0/{CORE}", name="none")  # which stands for nothing
        found, _, questions, *wrong = self.looked_at()
        self.assertEqual((list(found), [name for name, *_ in questions[f"0/{CORE}"]]), (["both"], ["a" * 64, "none"]))
        words = "got 2 answers, with other computed and files:"
        where = [f"{number}/{CORE} in this job, and {number}/{typing} in this job" for number in range(4)]
        kept = [f"{both_ways.DIFFERS}/{name * 64}-answers" for name in "abc"]
        expected = [f"the question {name * 64} {words} {its}" for name, its in zip("abcd", where)]
        expected[:3] = [f"{line}, with both outputs in {folder}" for line, folder in zip(expected, kept)]
        self.assertEqual(wrong, [[], expected, []])
        for folder in kept:
            files = {str(it.relative_to(self.rattle / both_ways.MARKS / folder)): it.read_text() for it in self.files_in(folder)}
            theirs = {f"{n}/{Path(it).name}": it for n, it in ((1, CORE), (2, typing))}
            self.assertEqual(files, theirs | {f"{it}.cache/Own.oantt": "checked" for it in theirs})
        # Another look keeps no more, and a mark for these isn't one of a check.
        self.assertEqual(len(self.looked_at()[4]), 4)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIn(f"{words} {where[0]}", both_ways.report(self.rattle, 3, "0")[1])
        # A full disk doesn't hide what was found.
        shutil.rmtree(self.rattle / both_ways.MARKS / both_ways.DIFFERS)
        with mock.patch.object(shutil, "copy2", side_effect=OSError("no space")):
            self.assertEqual(
                self.looked_at()[4][0],
                f"{expected[0].partition(', with both')[0]}, and its outputs can't be kept: OSError('no space')",
            )

    def test_a_refusal_counts_though_bazel_has_thrown_away_what_its_step_made(self):
        gone, kept = "library/gone/gone.theorem", f"{both_ways.DIFFERS}/{'a' * 64}-answers"
        self.compared(CORE)
        self.mark(gone, more=ASKED.replace(answer(), "answer no"))
        *_, errors, differed, unfinished = self.looked_at()
        words = f"the question {'a' * 64} got 2 answers, one of them no: {CORE} in this job, and {gone} in this job"
        self.assertEqual(differed, [f"{words}, with what is left of them in {kept}"])
        self.assertEqual([it.name for it in self.files_in(kept)], ["core.theorem"])
        self.assertEqual((errors, unfinished), ([f"a check in {BIN}/{gone}.cache belongs to no step that ended: both"], []))
        # Nor does it need anything of the other.
        self.setUp()
        self.mark(CORE)
        self.mark(gone, more=ASKED.replace(answer(), "answer no"))
        self.assertEqual(self.looked_at()[4], [words])
        self.assertFalse((self.rattle / both_ways.MARKS / both_ways.DIFFERS).exists())

    def files_in(self, folder):
        return [it for it in (self.rattle / both_ways.MARKS / folder).rglob("*") if it.is_file()]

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

    def test_a_full_run_that_asks_both_ways_needs_a_branch_that_never_merges(self):
        """Once its commit is in main, main would take it for a red run of all tests (test_merge.py)."""
        for name, asked, starts in (
            ("trial/both", "0", True),
            ("work", "1", False),
            ("on-trial/both", "0", False),
            ("work", "", True),
        ):
            with mock.patch.dict(os.environ, GITHUB_REF_TYPE="branch", GITHUB_REF_NAME=name, BOTH_WAYS=asked):
                if starts:
                    both_ways.start()
                else:
                    with self.assertRaisesRegex(SystemExit, "from a commit of its own on a branch trial/"):
                        both_ways.start()
        with mock.patch.dict(os.environ, GITHUB_REF_TYPE="tag", GITHUB_REF_NAME="trial/both", BOTH_WAYS="0"):
            self.assertRaises(SystemExit, both_ways.start)
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        compiler = workflow.partition("\n  compiler:\n")[2].partition("\n  compile-antt:\n")[0]
        before, _, after = compiler.partition("\n          python3 tools/ci/both_ways.py start\n")
        self.assertIn("          BOTH_WAYS: ${{ inputs.both_ways }}\n", before)
        self.assertIn("          tools/ci/get-compiler . ", after)  # which may take 20 minutes
        # It says how, and a whole run is what it speaks of.
        text = (ROOT / "docs/BUILD_TIMES.md").read_text(encoding="utf-8")
        self.assertIn("git switch -c trial/both-ways && git commit --allow-empty", text)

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


class StartedAgain(Marks):
    """A job whose first attempt found something, and whose second one finds nothing."""

    def attempt(self, number):
        """Keeps what the job says, as the workflow does, and begins anew on another machine."""
        with contextlib.redirect_stdout(io.StringIO()):
            _, fault = both_ways.report(self.rattle, "1", "0")
        folder = Path("reports", f"both-1-{number}")
        folder.mkdir(parents=True)
        Path("both-1.json").rename(folder / "both-1.json")
        shutil.rmtree(self.rattle)
        (self.rattle / both_ways.MARKS).mkdir(parents=True)
        return fault

    def last_job(self):
        """Its last words, after a second attempt of part 1 and one of each other job."""
        self.compared(CORE)
        self.assertEqual(self.attempt(2), "")
        Path("found").mkdir()
        Path("found/results-1-of-1.json").write_text("{}")
        others = {name: {} for name in ("steps", "numbers", "questions")}
        others |= {name: [] for name in ("errors", "differed", "unfinished")}
        for name in ("macos-std", *arm64_shares.JOBS):
            Path("reports", f"both-{name}-1").mkdir()
            Path("reports", f"both-{name}-1", "both-1.json").write_text(json.dumps({"turn": "0"} | others))
        return last_job()[1]

    def test_what_a_clean_second_attempt_can_not_hide(self):
        """Bazel has thrown away all outputs of these steps."""
        why = "antt answers a check and the bytes of its question differently: it accepts both, with other interface"
        refused = ASKED.replace(answer(), "answer no")

        def killed_while_it_kept_both_outputs():
            file = self.mark(CORE, more=f"unnamed {both_ways.AXIOM}", ended="")
            (file.parent / both_ways.DIFFERS / file.name).mkdir(parents=True)

        cases = {
            # It has said no to both ways, and a later attempt says yes to the same question.
            "got 2 answers, one of them no": lambda: self.mark(CORE, more=refused),
            "got 2 answers, one of them no:": lambda: self.mark(CORE, more=refused, ended=""),
            f"{CORE}: a check of it began and didn't end": lambda: self.mark(CORE, more="unnamed this", ended=""),
            # The mark had all its lines, and the process ended before it could give it its last name.
            f"{CORE}: {why}": lambda: self.mark(CORE, more=f"question-us 7\nfault {why}\nunkept no space", ended=""),
            f"{CORE}: {why[:40]}": lambda: self.cut(self.mark(CORE, more=f"question-us 7\nfault {why}", ended=""), len(why) - 40),
            f"{CORE}: its two ways differ": killed_while_it_kept_both_outputs,
            "an unknown step: a check of it began and didn't end": lambda: self.cut(self.mark(CORE, name="new", ended=""), 10**6),
            "unknown line 'bytes many'": lambda: self.mark(CORE, more="bytes many"),
            "unknown mark": lambda: self.mark(CORE, name="other"),
            "no step writes in '/home'": lambda: self.mark(CORE, place="/home", ended=""),
            "nobody can read the marks of this job": lambda: shutil.rmtree(self.rattle / both_ways.MARKS),
        }
        for expected, leave in cases.items():
            with self.subTest(expected):
                self.setUp()
                self.compared("library/std/std.typing")
                leave()
                self.assertNotEqual(self.attempt(1), "")
                self.assertIn(expected, self.last_job())

    def test_what_differed_outlasts_a_fault_of_the_job_itself(self):
        """Nobody can say then which steps went both ways, but each mark still says what its check found."""
        for broken in ("with_axioms", "steps", "key_of"):
            with self.subTest(broken):
                self.setUp()
                self.compared("library/std/std.typing")
                self.mark(CORE, more="fault they differ")
                with mock.patch.object(both_ways, broken, side_effect=subprocess.CalledProcessError(1, "bazelisk")):
                    self.assertIn(f"error: {CORE}: they differ, and 1 more", self.attempt(1))
                self.assertIn(f"{CORE}: they differ", self.last_job())

    def test_a_clean_second_attempt_mends_all_else(self):
        """Then each step was compared after all, and no check said anything else."""
        self.step(CORE)
        self.assertEqual(self.attempt(1), f"error: {CORE} ran, and no check of it left a mark, and 1 more")
        self.assertEqual(self.last_job(), "")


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
            # By these the last job knows which attempts asked. To list the targets, nobody asks AnTT.
            asks = [
                step.partition("\n")[0]
                for step in steps.split("      - name: ")
                if re.search(r"tools/ci/(\w*shares\.py prove|tests\.py(?! list)) ", step)
            ]
            if name in proving:
                self.assertTrue(asks and set(asks) <= set(both_ways.ASKING), asks)
        # A day is enough for the other jobs. If two jobs get different answers, whoever looks for the reason needs longer.
        longer = "\n          retention-days: ${{ inputs.both_ways && 14 || 1 }}\n"
        handed = [
            re.search(r"\n          name: (\w+)-", before)[1]
            for before in re.split(r"\n      - name: ", workflow)
            if longer in before
        ]
        self.assertEqual(handed, ["steps", "given"])
        self.assertNotIn("\n          retention-days: 1\n", workflow)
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
        compares = ["shares.py compare found", "arm64_shares.py compare loads", "both_ways.py compare both found"]
        commands = ['shared_library.py settled "$SINCE"', *compares]
        self.assertEqual(re.findall(r"\n        run: python3 tools/ci/(.*)", last), commands)
        self.assertEqual(last.count("          GH_TOKEN: ${{ github.token }}\n"), 2)  # for the first of these and the last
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

    def test_the_document_says_which_jobs_of_such_a_run_still_test(self):
        """A part only builds, and a job that names its targets runs their tests, as the two tests above show."""
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        proving = workflow.partition("\n  test:\n")[2].partition("\n  all-tests:\n")[0]
        calls = re.findall(r"tools/ci/measure\.py (\S+) tools/ci/tests\.py (?!list )(\S+ \S+)", proving)
        self.assertEqual(calls, [('"part-$PART"', '"$PART" "$PARTS"'), ("macos-std", "1 1"), ("arm64", "1 1")])
        text = (ROOT / "docs/BUILD_TIMES.md").read_text(encoding="utf-8")
        text = text.split("\n### Asking AnTT both ways\n")[1].split("\n#")[0]
        parts = json.loads(re.search(r"'(\[1, 2, [^']*\])'", proving)[1])
        self.assertIn(
            f"the {len(parts)} numbered jobs only build, while `macos-std` and the four ARM64 jobs still run the tests", text
        )
        self.assertEqual(len(arm64_shares.JOBS), 4)

    def test_a_disagreement_of_two_jobs_outlasts_a_second_attempt_even_if_other_runs_go_on_sharing(self):
        """Other runs go on if a step wasn't compared, since a fault of the new way alone says nothing of them."""
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  both-ways:\n")[2]
        [step] = [it for it in workflow.split("\n      - name: ") if "          path: library-disagreement.txt\n" in it]
        failed = "(steps.shares.outcome == 'failure' || steps.loads.outcome == 'failure')"
        self.assertIn(f"\n        if: ${{{{ failure() && {failed} }}}}\n", step)
        [[stops, stays]] = re.findall(
            r"\n          name: \$\{\{ steps.both.outcome == 'success' && '(\S+)' \|\| '(\S+)' \}\}\n", step
        )
        self.assertEqual([name in shared_library.STOPS for name in (stops, stays)], [True, False])
        began = {"run_started_at": "2027-01-01T12:00:00Z"}
        for name in (stops, stays, "both-3-1"):
            kept = [{"id": 1, "name": name, "created_at": "2027-01-01T14:00:00Z"}]
            answers = [json.dumps(it) for it in (began, {"total_count": 1, "artifacts": kept})]
            with (
                self.subTest(name),
                mock.patch.object(earlier, "get", side_effect=answers),
                mock.patch.dict(os.environ, GITHUB_RUN_ID="13"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                if name == "both-3-1":
                    shared_library.settled("1")
                else:
                    with self.assertRaisesRegex(ValueError, f"an earlier attempt left {name}"):
                        shared_library.settled("1")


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
        numbers = {CORE: Counter(checks=1)}
        faults = {"errors": [], "differed": [], "unfinished": []}
        return {"turn": "1", "steps": steps, "numbers": numbers, "questions": {}} | faults

    def asks(self, name, answer, step=CORE, job="1"):
        """A check that a job's report tells of."""
        self.reports[job]["questions"].setdefault(step, []).append([name * 64, "folders=0", OPENED, answer])

    def attempt(self, number, name, data):
        folder = Path("reports", f"both-{name}-{number}")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "both-1.json").write_text(json.dumps(data))

    def compare(self, *jobs, expected=""):
        for name, data in self.reports.items():
            self.attempt(1, name, data)
        said, words = last_job(*jobs)
        self.assertEqual(words, expected)
        return said

    def is_red(self, expected, *jobs):
        for name, data in self.reports.items():
            self.attempt(1, name, data)
        self.assertIn(expected, last_job(*jobs)[1])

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

    def test_an_attempt_that_asked_and_left_no_report_stays_red(self):
        """Like four of run 53013757558, whose machines were lost while they proved. Nobody knows what their checks found."""
        for name in ("2", "macos-std", "aarch64-linux-plain"):
            with self.subTest(name):
                self.setUp()
                self.attempt(2, name, self.reports.pop(name))
                why = f"{name} asked AnTT in attempt 1 and left no report"
                self.assertIn(f"- NOT FINISHED: {why}\n", self.compare(listed(name, 1, None), expected=f"error: {why}"))
        # Another job with such a step counts too, by whatever name.
        self.is_red("error: trial asked AnTT in attempt 1 and left no report", listed("trial", 1))

    def test_an_attempt_that_did_not_get_that_far_says_nothing(self):
        self.attempt(2, "2", self.reports.pop("2"))
        for jobs in (
            [listed("2", 1, "skipped")],  # since a step before it failed
            [listed("2", 1, None, began=False)],  # since its machine was lost by then
            [listed("2", 1) | {"steps": []}],
            # Nor does an attempt in which others were started again. GitHub lists this one there too.
            [listed("1", 1, later=1), listed("1", 1, later=2)],
        ):
            self.compare(*jobs)
        self.attempt(3, "1", self.data())
        self.compare()

    def test_the_last_job_has_to_know_which_jobs_asked(self):
        """Else a step or a job with a new name would go unseen."""
        self.reports["1"]["differed"] = ["a step: they differ"]
        with mock.patch.object(both_ways, "ASKING", ("Prove",)):
            self.is_red("error: a step: they differ (in the artifact differs-1-1), and 2 more")
            self.assertIn("- NOT COMPARED: GitHub doesn't list that 2 asked AnTT in attempt 1\n", last_job()[0])
        with mock.patch.object(earlier, "listing", side_effect=KeyError("jobs")):
            self.is_red("error: a step: they differ (in the artifact differs-1-1), and 1 more")
            self.assertIn("- NOT COMPARED: GitHub doesn't say which attempts asked AnTT. KeyError('jobs')\n", last_job()[0])

    def test_a_question_with_another_answer_in_another_job_is_red(self):
        yes, std, plain = answer().removeprefix("answer "), "library/std/std.theorem", "aarch64-linux-plain"
        cases = (
            (answer(interface="1").removeprefix("answer "), "with other interface"),
            (answer(record="1", described="2").removeprefix("answer "), "with other record and described"),
            ("no", "one of them no"),
        )
        for other, what in cases:
            for first, second in ((yes, other), (other, yes)):
                self.setUp()
                self.asks("a", first)
                self.asks("a", second, std, plain)
                self.is_red(f"error: the question {'a' * 64} got 2 answers, {what}: {CORE} in 1, and {std} in {plain}")
                # Neither a question without a name nor another question says anything of this one.
                for name in ("none", "b" * 64):
                    self.reports[plain]["questions"][std][0][0] = name
                    if name == "none":
                        self.reports["1"]["questions"][CORE][0][0] = name
                    self.compare()

    def test_a_job_that_is_started_again_can_not_hide_another_answer(self):
        self.asks("a", "no")
        self.attempt(1, "1", self.reports["1"])
        self.reports["1"] = self.data()
        self.asks("a", answer().removeprefix("answer "))
        self.attempt(2, "1", self.reports.pop("1"))
        self.is_red(f"got 2 answers, one of them no: {CORE} in 1, and {CORE} in 1, attempt 2")

    def test_what_one_job_found_alone_is_told_once(self):
        self.asks("a", "no")
        self.asks("a", answer().removeprefix("answer "), "library/std/std.theorem")
        self.reports["1"]["differed"] = [f"the question {'a' * 64} got 2 answers"]
        self.compare(expected=f"error: the question {'a' * 64} got 2 answers (in the artifact differs-1-1)")

    def test_the_report_says_how_many_questions_were_asked_in_several_jobs(self):
        yes = answer().removeprefix("answer ")
        self.assertIn("0 of 0 questions were asked in more than one job", self.compare())
        for name in "abc":
            self.asks(name, yes)
        self.asks("a", yes, "library/std/std.theorem")  # of the same job
        self.asks("b", yes, "library/std/std.typing", "2")
        said = self.compare()
        few = "These are so few that they say little about whether a question gets the same answer everywhere"
        self.assertIn("1 of 3 questions were asked in more than one job, and 1 of them got the same answer in each\n", said)
        self.assertIn(f"1 of these were asked by a step of the kind theorem\n{few}\n", said)
        with mock.patch.object(both_ways, "FEW", 1):
            self.assertNotIn(few, self.compare())

    def test_the_report_names_steps_whose_question_is_another_in_another_job(self):
        """Nothing is wrong with these, but none of them could take the other's answer."""
        yes, plain, ordered = answer().removeprefix("answer "), "aarch64-linux-plain", "aarch64-linux-ordered"
        several = "steps were asked both ways in more than one job of a target, and"
        self.asks("a", yes)
        self.asks("b", yes, job=plain)  # the same path, for another target
        self.assertIn(f"0 {several} 0 of them had another question\n", self.compare())
        self.asks("a", yes, job="2")
        self.asks("b", yes, job=ordered)
        self.assertIn(f"2 {several} 0 of them had another question\n", self.compare())
        self.reports[ordered]["questions"][CORE][0][:2] = ["c" * 64, "folders=1"]
        self.asks("b", yes, job="2")
        said = self.compare()
        self.assertIn(f"2 {several} 2 of them had another question\n", said)
        self.assertIn(f"- ANOTHER QUESTION: {CORE} in {ordered} and {plain}, with other folders\n", said)
        self.assertIn(f"- ANOTHER QUESTION: {CORE} in 1 and 2, with other number of checks\n", said)


if __name__ == "__main__":
    unittest.main()
