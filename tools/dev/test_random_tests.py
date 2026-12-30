#!/usr/bin/env python3
"""What could let the random tests take a wrong result for a right one."""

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
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import random_tests
from random_tests import PLAIN, TOPICS, WAYS, Program

CASES = """mod part101 { use support::*;
fn a() {
let x = '{';
b("}");
} }
mod case101 { use support::*; use crate::part101::*; pub fn run() {
a();
} }
pub mod part102 { use support::*;
fn c() {} // twin: fn d() {}
}
mod case102 { use support::*; use crate::part102::*; pub fn run() {
c();
} }
"""


class Pruning(unittest.TestCase):
    def setUp(self):
        self.program = Program.parse(1, "order", CASES)
        self.lines = self.program.crates["cases"]

    def error(self, line):
        number = self.lines.index(line) + 1
        return f"error: no\n --> cases.rt:{number}:1\n  |\n{number} | {line}\n  | ^\n\nfound 1 error"

    def test_rust_builds_support_once_after_accepting_it(self):
        for seed in (1, 4):
            program = Program.parse(seed, "order", CASES.replace(" // twin: fn d() {}", ""))
            asked, left = [], ["a();", 'b("}");']

            def step(command, folder, asked=asked, left=left):
                name = command[command.index("--crate-name") + 1] if command[0] == "rustc" else command[1]
                asked.append(name)
                if name == "cases" and left:
                    line = self.lines.index(left.pop()) + 1
                    span = {"file_name": "cases.rs", "line_start": line, "is_primary": True, "expansion": None}
                    return json.dumps({"level": "error", "message": "no", "spans": [span]})
                return ""

            with tempfile.TemporaryDirectory() as folder, mock.patch.object(random_tests, "step", step):
                random_tests.Compilers(folder).compile(program, Path(folder))
            self.assertEqual(asked[0], "support" if seed == 4 else "build")
            self.assertEqual([asked.count(it) for it in ("support", "library", "cases", "app")], [1, 3, 3, 1])

    def test_a_refusal_of_support_still_counts(self):
        refused = json.dumps({"level": "error", "message": "no", "spans": []})

        def step(command, folder):
            return refused if command[-1] == "support.rs" else ""

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(random_tests, "step", step):
            compilers = random_tests.Compilers(folder)
            self.assertRaisesRegex(random_tests.Stuck, "refused", compilers.compile, self.program, Path(folder))

    def test_only_what_is_refused_goes(self):
        before = list(self.lines)
        random_tests.blank_refused(self.program, self.error('b("}");'))
        self.assertEqual([line for line in before if line not in self.lines], ['b("}");'])
        self.assertEqual(len(self.lines), len(before))

    def test_a_block_goes_whole(self):
        random_tests.blank_refused(self.program, self.error("mod case101 { use support::*; use crate::part101::*; pub fn run() {"))
        self.assertNotIn("a();", self.lines)
        self.assertIn("c();", self.lines)

    def test_an_error_in_a_macro_blames_the_call(self):
        report = "error: no\n --> /core/macros.rt:9:1\nnote: in the macro call at library.rt:7:3\n"
        self.assertEqual(random_tests.refused_lines(report), {("library.rt", 7)})
        call = {"file_name": "cases.rs", "line_start": 4, "is_primary": True, "expansion": None}
        report = json.dumps({"level": "error", "spans": [call | {"line_start": 9, "expansion": {"span": call}}]})
        self.assertEqual(random_tests.refused_lines(report), {("cases.rs", 4)})

    def test_each_reason_counts(self):
        random_tests.blank_refused(self.program, self.error("a();").replace("no", "nothing named `a` is in scope", 1))
        span = {"file_name": "cases.rs", "line_start": self.lines.index("c();") + 1, "is_primary": True, "expansion": None}
        errors = [
            {"level": "error", "message": "use of moved value: `c`", "spans": [span]},
            {"level": "error", "message": "aborting", "spans": []},
        ]
        random_tests.blank_refused(self.program, "\n".join(map(json.dumps, errors)))
        self.assertEqual(self.program.refusals, {"Rattle: nothing named `_` is in scope": 1, "Rust: use of moved value: `_`": 1})

    def test_an_error_that_blames_no_line(self):
        with self.assertRaisesRegex(random_tests.Stuck, "^.'Rattle refused it"):
            random_tests.blank_refused(self.program, self.error(random_tests.DIALECT))
        with self.assertRaisesRegex(random_tests.Stuck, "^.'refused'"):
            random_tests.blank_refused(self.program, '{"level": "error", "spans": []}')

    def test_a_plain_program_may_lose_the_line_that_a_topic_needs(self):
        text = f"pub mod a {{\n{random_tests.USE_LIBRARY}\n}}\nuse library::{{a, base}};\nfn main() {{}}\n"
        program = Program.parse(1, PLAIN, text)
        lines = program.crates["library"]
        number = lines.index(random_tests.USE_LIBRARY) + 1
        random_tests.blank_refused(program, f"error: no\n --> library.rt:{number}:5\n")
        self.assertNotIn(random_tests.USE_LIBRARY, lines)

    def test_what_runs_the_cases_stays(self):
        for line in (random_tests.RUN, random_tests.RUN_END):
            with self.assertRaisesRegex(random_tests.Stuck, "^.'Rattle refused it"):
                random_tests.blank_refused(self.program, self.error(line))
        random_tests.blank_refused(self.program, self.error("101 => case101::run(),"))
        self.assertEqual(self.program.cases(), [102])

    def test_rust_names_the_line_that_rattle_does_not(self):
        report, before = self.error(random_tests.DIALECT), list(self.lines)

        def compile(rust_blames):
            def step(command, folder):
                is_whole = "a();" in Path(folder, "cases.rs").read_text(encoding="utf-8").split("\n")
                if command[0] != "rustc":
                    return report if is_whole else ""
                if not is_whole or not rust_blames or "cases" not in command:
                    return ""
                line = before.index(rust_blames) + 1
                span = {"file_name": "cases.rs", "line_start": line, "is_primary": True, "expansion": None}
                return json.dumps({"level": "error", "message": "no", "spans": [span]})

            with tempfile.TemporaryDirectory() as folder, mock.patch.object(random_tests, "step", step):
                random_tests.Compilers(".").compile(self.program, Path(folder))

        for no_line_that_may_go in ("", random_tests.USE_LIBRARY, random_tests.RUN_END):
            with self.assertRaisesRegex(random_tests.Stuck, "^.'Rattle refused it") as raised:
                compile(no_line_that_may_go)
            self.assertEqual(raised.exception.args[1], report)
            self.assertEqual(self.lines, before)
        compile("a();")
        self.assertEqual([line for line in before if line not in self.lines], ["a();"])

    def test_rust_is_asked_first(self):
        def refusals(seed, text):
            """Why lines went, if Rust refuses `a();`, and Rattle that and `b();`.

            Both refuse `d();` and don't say where. Both refuse `e();`, and only Rattle says where.
            """

            def step(command, folder):
                lines = Path(folder, "cases.rs").read_text(encoding="utf-8").split("\n")
                names = "a" if command[0] == "rustc" else "ab"
                refused = [line for line in lines if re.match(f"[{names}de]\\(\\);", line)]
                if not refused or (command[0] == "rustc" and "cases" not in command):
                    return ""
                nowhere = ("d();", "e();") if command[0] == "rustc" else ("d();",)
                at = lines.index(random_tests.RUN_END if refused[0] in nowhere else refused[0]) + 1
                if command[0] != "rustc":
                    return f"error: no\n --> cases.rt:{at}:1\n"
                span = {"file_name": "cases.rs", "line_start": at, "is_primary": True, "expansion": None}
                return json.dumps({"level": "error", "message": "no", "spans": [span]})

            program = Program.parse(seed, "order", text)
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(random_tests, "step", step):
                random_tests.Compilers(".").compile(program, Path(folder))
            return program.refusals

        text = "mod case1 { pub fn run() {\na();\nb();\nc();\n} }\n"
        self.assertEqual(refusals(4, text), {"Rust: no": 1, "Only Rattle: no": 1})
        self.assertEqual(refusals(5, text), {"Rattle: no": 2})
        text_that_rust_refused = text.replace("b();", "e();\nb();")
        self.assertEqual(refusals(4, text_that_rust_refused), {"Rust: no": 1, "Rattle: no": 1, "Only Rattle: no": 1})
        for seed in (4, 5):
            with self.assertRaisesRegex(random_tests.Stuck, "^.'Rattle refused it"):
                refusals(seed, text.replace("c();", "d();"))
        for another_text_for_rust in ("a(); // twin: c();\n", "// only Rattle\n"):
            self.assertFalse(Program.parse(4, "order", text.replace("c();\n", another_text_for_rust)).rust_first)
        self.assertFalse(Program.parse(4, PLAIN, "").rust_first)

    @unittest.skipUnless(shutil.which("rustc"), "needs Rust")
    def test_rust_refuses_what_its_users_cannot_write(self):
        lines = {
            "let _ = 300u8;": 1,
            "let _ = 255u8 + 1;": 1,
            "let _ = [1u8][2];": 1,
            "let _ = 1 / 0;": 1,
            "let unused = 255u8;": 0,
        }
        for line, status in lines.items():
            with self.subTest(line), tempfile.TemporaryDirectory() as folder:
                Path(folder, "app.rs").write_text(f"fn main() {{\n{line}\n}}\n", encoding="utf-8")
                command = random_tests.Compilers(".").rust("app", [])
                done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)
                self.assertEqual(done.returncode, status, done.stderr)
                self.assertEqual(random_tests.refused_lines(done.stderr), {("app.rs", 2)} if status else set())

    def test_a_line_that_wants_a_proof_stays(self):
        before = list(self.lines)
        report = self.error("a();").replace("no", "nothing proves this crate, so this needs `#[allow(unproved_code)]`", 1)
        with self.assertRaises(random_tests.Stuck):
            random_tests.blank_refused(self.program, report)
        self.assertEqual(self.lines, before)

    def test_each_crate_says_that_nothing_proves_it(self):
        plain = Program.parse(1, PLAIN, "pub fn a() {}\nuse library::{a, base};\nfn main() {}\n")
        topic = (random_tests.RANDOM / "support.rt").read_text(encoding="utf-8").split("\n")
        for lines in [*self.program.crates.values(), *plain.crates.values(), topic]:
            self.assertTrue(any(line in (random_tests.ALLOWED, random_tests.DIALECT) for line in lines))
        self.assertEqual(random_tests.in_rust(random_tests.DIALECT), "")

    def test_other_cases_go(self):
        self.assertEqual(self.program.cases(), [101, 102])
        self.assertEqual(self.program.only([102]).cases(), [102])

    def test_rust_gets_the_twin(self):
        self.assertEqual(random_tests.in_rust("fn c() {} // twin: fn d() {}"), "fn d() {}")
        self.assertEqual(random_tests.in_rust("pub impl Base for P as A { x }"), "impl Base for A { x }")
        self.assertEqual(random_tests.in_rust("pub impl<T: Ord> Ord for T as R { x }"), "impl<T: Ord> Ord for R<T> { x }")

    def test_rust_gets_no_case_that_is_only_for_rattle(self):
        self.assertEqual(self.program.only_rattle, set())
        program = Program.parse(1, "faults", CASES.replace("a();", "a();\n// only Rattle"))
        self.assertEqual(program.only([101]).only_rattle, {101})
        with tempfile.TemporaryDirectory() as folder:
            program.write(Path(folder))
            rattle, rust = (Path(folder, f"cases.{kind}").read_text(encoding="utf-8").split("\n") for kind in ("rt", "rs"))
        self.assertIn("a();", rattle)
        self.assertNotIn("a();", rust)
        self.assertEqual(rattle.index("c();"), rust.index("c();"))


class Ending(unittest.TestCase):
    def test_what_our_programs_say_as_they_run_out(self):
        for name in ("ran_out.txt", "stack_ran_out.txt", "tables_ran_out.txt"):
            said = (Path(__file__).resolve().parents[2] / "rattle/tests" / name).read_bytes()
            ended = subprocess.CompletedProcess([], -5, b"", said)
            with self.subTest(name), mock.patch("subprocess.run", return_value=ended):
                self.assertEqual(random_tests.execute(["program"], ".")[0], "ran out of stack")

    def test_what_a_panic_says(self):
        for said, ending in ((b"panicked: min > max\n", "panicked"), (b"", random_tests.NO_MESSAGE)):
            with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], -4, b"1\n", said)):
                self.assertEqual(random_tests.execute(["program"], "."), (ending, "1\n", said.decode()))


class Reasons(unittest.TestCase):
    def test_the_library_has_each_kind(self):
        index, fit, requirement = random_tests.KINDS
        for reason, kind in {
            "index out of bounds: the len is 3 but the index is 4": index,
            "range out of bounds, or not on a char boundary": index,
            "`at` split index (is 4) should be <= len (is 3)": index,
            "attempt to add with overflow": fit,
            "attempt to cast with loss": fit,
            "a strict operation overflowed": fit,
            "attempt to divide by zero, or with overflow": requirement,
            "called `Result::unwrap()` on an `Err` value: 2": requirement,
            "the radix is out of range": requirement,
            "250 is large": random_tests.OTHER,
            "index of a text that the library lacks": random_tests.OTHER,
        }.items():
            for start in ("panicked: ", "panicked at cases.rt:3:14:\n"):
                with self.subTest(reason, start=start):
                    self.assertEqual(random_tests.kind_of(random_tests.reason_of(f"{start}{reason}\n")), kind)

    def test_a_reason_is_the_same_for_each_number(self):
        for text, reason in {
            "index out of bounds: the len is 3 but the index is 4": "index out of bounds: the len is ",
            "called `Result::unwrap()` on an `Err` value: 2": "called `Result::unwrap()` on an `Err` value",
            "250 is large": "_ is large",
        }.items():
            self.assertEqual(random_tests.reason_of(f"panicked at cases.rt:3:14:\n{text}\n"), reason)


class Judging(unittest.TestCase):
    def judge(self, **changed):
        same = ("returned 0", "1\n0 live\n")
        return random_tests.judge({way: changed.get(way, same) for way in ["unoptimized", *WAYS]})

    def test_a_planted_disagreement(self):
        self.assertEqual(self.judge(), (WAYS, [], []))
        for other in [("returned 0", "2\n0 live\n"), ("panicked", "1\n0 live\n"), ("died of signal 11", "1\n0 live\n")]:
            for way in WAYS:
                self.assertEqual(self.judge(**{way: other}), (WAYS, [way], []))

    def test_what_did_not_end_is_not_compared(self):
        for ending in ("ran out of time", "ran out of stack", "aborted: StackOverflow", "the interpreter ran out of time", ""):
            compared, wrong, others = self.judge(interpreter=(ending, "1\n0 live\n"))
            self.assertEqual((compared, wrong), (["dev", "O3", "unchecked", "Rust"], []))
            self.assertEqual(others, [f"interpreter: {ending}"])
            compared, wrong, others = self.judge(unoptimized=(ending, ""))
            self.assertEqual((compared, wrong), ([], ["unoptimized"]))
            self.assertEqual(others, [f"{way}: unoptimized {ending}" for way in WAYS])

    def test_a_program_that_only_ends_without_optimization(self):
        for ending in ("ran out of time", "ran out of stack"):
            for way in ("dev", "O3", "unchecked"):
                self.assertEqual(self.judge(**{way: (ending, "1\n")})[1], [way])
            self.assertEqual(self.judge(Rust=(ending, "1\n"))[1], [])
            everywhere = dict.fromkeys(["unoptimized", *WAYS], (ending, "1\n"))
            self.assertEqual(self.judge(**everywhere)[:2], ([], []))
            stopped = dict.fromkeys(["unoptimized", "dev", "O3", "interpreter", "Rust"], ("panicked", "1\n"))
            self.assertEqual(self.judge(**stopped, unchecked=(ending, "1\n"))[1], [])

    def test_what_printed_nothing_is_not_compared(self):
        silent = ("returned 0", "0 live\n")
        self.assertEqual(self.judge(**dict.fromkeys(["unoptimized", *WAYS], silent))[0], [])
        self.assertEqual(self.judge(**dict.fromkeys(["unoptimized", *WAYS[:-1]], silent))[1], ["Rust"])

    def test_programs_that_could_not_start_are_not_compared(self):
        failed = dict.fromkeys(["unoptimized", "dev", "O3", "unchecked", "Rust"], ("returned 1", ""))
        self.assertEqual(self.judge(**failed, interpreter=("the interpreter returned 1", ""))[:2], ([], ["interpreter"]))

    def test_a_check_stops_only_what_has_checks(self):
        others = [way for way in WAYS if way != "unchecked"]
        stopped = dict.fromkeys(["unoptimized", *others], ("panicked", "1\n"))
        self.assertEqual(self.judge(**stopped, unchecked=("died of signal 11", "2\n"))[:2], (others, []))

    def test_an_undefined_step_always_counts(self):
        fault = ("faulted: Overflow", "1\n")
        for first in ("returned 0", "panicked", "ran out of time", "ran out of stack"):
            self.assertIn("interpreter", self.judge(unoptimized=(first, "1\n"), interpreter=fault)[1])
        self.assertEqual(self.judge(interpreter=fault), (WAYS, ["interpreter"], []))

    def test_an_interpreter_that_fails_itself(self):
        for ending in ("died of signal 11", "returned 1", "panicked", random_tests.NO_MESSAGE):
            compared, wrong, _ = self.judge(interpreter=(f"the interpreter {ending}", ""))
            self.assertEqual((compared, wrong), (["dev", "O3", "unchecked", "Rust"], ["interpreter"]))

    def test_a_fault_may_only_return_or_panic(self):
        for ending in ("died of signal 11", random_tests.NO_MESSAGE, "ran out of time", "aborted: HeapOverflow", "deadlocked"):
            results = dict.fromkeys(["unoptimized", *WAYS], (ending, "1\n"))
            wrong = random_tests.judge(results, "faults")[1]
            self.assertEqual(set(wrong), {"unoptimized", *WAYS} - {"Rust"})
        for ending in ("returned 0", "panicked"):
            results = dict.fromkeys(["unoptimized", *WAYS], (ending, "1\n"))
            self.assertEqual(random_tests.judge(results, "faults")[1], [])


class Testing(unittest.TestCase):
    """What becomes of a program that a compiler fails on."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def outcome(self, compiling=lambda cases: None, running=lambda case: None):
        """What the test gives if these raise what a compiler would, and the cases of each program that it compiled."""
        same, compiled = dict.fromkeys(["unoptimized", *WAYS], ("returned 0", "1\n")), []

        def compile(program, _):
            compiled.append(program.cases())
            compiling(program.cases())

        def run_case(_, program, case, folder):
            running(case)
            return same

        with mock.patch.object(random_tests, "run_case", run_case), contextlib.redirect_stdout(io.StringIO()):
            result = random_tests.test(mock.Mock(compile=compile), Program.parse(1, "order", CASES))
        return *result, compiled

    def test_a_program_that_only_fails_whole(self):
        def compiling(cases):
            if len(cases) == 2:
                raise random_tests.Stuck("Rattle crashed", "exit status -11")

        compared, others, findings, compiled = self.outcome(compiling)
        self.assertEqual((compared, others["Rattle crashed"], compiled), ({}, 1, [[101, 102]]))
        self.assertEqual([(found["case"], found["what"], found["known"]) for found in findings], [(0, "Rattle crashed", "")])
        kept = Path("random/1-order-from-101")
        self.assertEqual((kept / "report.txt").read_text(), "exit status -11")
        self.assertTrue(all(f"mod case{case} " in (kept / "cases.rt").read_text() for case in (101, 102)))

    def test_two_halves_that_fail(self):
        def compiling(cases):
            raise random_tests.Stuck("Rust crashed" if len(cases) == 2 else "Rattle crashed", "")

        self.assertEqual(len(self.outcome(compiling)[2]), 2)
        self.assertEqual({path.name for path in Path("random").iterdir()}, {"1-order-from-101", "1-order-from-102"})

    def test_a_bug_that_rattle_reports_itself(self):
        bug = "error: a bug in the compiler: a jump has no target\n --> cases.rt:3:1\n\nfound 1 error\n"
        for compiler, report, what in (
            ("rattle", bug, "Rattle reported a bug of its own"),
            ("rattle", "error: no such crate\n", None),
            ("rustc", bug, None),
        ):
            done = mock.Mock(returncode=1, stderr=report)
            with mock.patch.object(random_tests.subprocess, "run", return_value=done):
                if what:
                    with self.assertRaisesRegex(random_tests.Stuck, what):
                        random_tests.step([compiler], ".")
                else:
                    self.assertEqual(random_tests.step([compiler], "."), report + "\n")

    def test_the_cases_before_a_failure_count(self):
        def running(case):
            if case == 102:
                raise random_tests.Stuck("Rattle refused later what it had accepted", "no")

        compared, _, findings, _ = self.outcome(running=running)
        self.assertEqual((compared["O3"], len(findings)), (1, 1))

    def test_a_program_says_why_its_lines_went(self):
        program = Program.parse(1, "order", CASES)
        program.refusals["Rattle: no"] = 2
        with mock.patch.object(random_tests, "run_case", return_value=dict.fromkeys(["unoptimized", *WAYS], ("returned 0", "1\n"))):
            _, others, _ = random_tests.test(mock.Mock(), program)
        self.assertEqual(others[f"{random_tests.REFUSED}Rattle: no"], 2)

    def test_which_cases_a_check_stopped(self):
        reason = "attempt to add with overflow"
        everywhere = dict.fromkeys(["unoptimized", *WAYS], ("panicked", "1\n"))
        returned = ("returned 0", "1\n")
        for topic, results, counted, found in (
            ("faults", everywhere, {random_tests.STOPPED + reason: 2}, 0),
            ("faults", {way: end for way, end in everywhere.items() if way != "Rust"}, {random_tests.STOPPED_ALONE + reason: 2}, 0),
            ("faults", everywhere | {"Rust": ("ran out of time", "")}, {random_tests.STOPPED_ALONE + reason: 2}, 0),
            ("faults", everywhere | {"Rust": returned}, {}, 2),
            ("faults", everywhere | dict.fromkeys(["unoptimized", "dev", "O3", "interpreter"], returned), {}, 2),
            ("faults", dict.fromkeys(everywhere, returned), {}, 0),
            ("order", everywhere, {}, 0),
        ):

            def run_case(_, program, case, folder, results=results):
                program.said[case] = f"panicked at cases.rt:1:2:\n{reason}\n"
                return results

            with (
                self.subTest(topic, results=results),
                mock.patch.object(random_tests, "run_case", run_case),
                mock.patch.object(random_tests, "keep"),
            ):
                _, others, findings = random_tests.test(mock.Mock(), Program.parse(1, topic, CASES))
                self.assertEqual({text: count for text, count in others.items() if text.startswith("stopped")}, counted)
                self.assertEqual(len(findings), found)

    def test_a_case_that_rust_fails_on_costs_no_other(self):
        def compiling(cases):
            if 101 in cases:
                raise random_tests.Stuck("Rust crashed", "")

        compared, others, findings, compiled = self.outcome(compiling)
        self.assertEqual((compared["O3"], others["Rust crashed"], findings), (1, 1, []))
        self.assertEqual(compiled, [[101, 102], [101], [102]])


class Explaining(unittest.TestCase):
    ARRAY = "let [_, _a, _] = [loud(1), loud(2), loud(3)];"
    RATTLE = "returned 0\ndrop #1\ndrop #3\ndrop #2\n"
    RUST = "returned 0\ndrop #3\ndrop #1\ndrop #2\n"

    def setUp(self):
        self.addCleanup(setattr, random_tests, "STANDING", random_tests.STANDING)
        random_tests.STANDING = set(random_tests.KNOWN)

    def test_a_known_problem(self):
        for source in (self.ARRAY, "match x { #[allow(unreachable_patterns)] [_, v, _] if f(&v) => {}"):
            self.assertEqual(random_tests.explain(source, self.RATTLE, self.RUST), "FE40")
        # An operator of `support.rt` logs a call that the program doesn't show.
        self.assertEqual(random_tests.explain(self.ARRAY, "call 1 (2, 1)\n" + self.RATTLE, "call 1 (2, 1)\n" + self.RUST), "FE40")
        both = self.ARRAY + "\nx.strip_prefix(&y);"
        self.assertEqual(random_tests.explain(both, self.RATTLE + "eq #2 #1\n", self.RUST + "eq #1 #2\n"), "FE40 and RT1")

    def test_a_known_problem_hides_no_new_one(self):
        self.assertEqual(random_tests.explain("let a = loud(1);", self.RATTLE, self.RUST), "")
        for new in ("drop #1\n", "eq #1 #2\n", "1: u8\n"):
            self.assertEqual(random_tests.explain(self.ARRAY, self.RATTLE, self.RUST + new), "")

    def only_explains(self, row, source, ours, rust, *others):
        """The row explains the case that was found, and none where ours is one of the others instead."""
        self.assertEqual(random_tests.explain(source, ours, rust), row)
        for other in others:
            self.assertNotEqual(other, ours)
            self.assertEqual(random_tests.explain(source, other, rust), "", other)

    def test_an_iterator_that_compares_its_length_first(self):
        result = "false: bool\nfalse: bool\n10 live\n"
        ours = "new 0#13\nclone #7\nclone #8\neq #1007 #11\ndrop #11\ndrop #12\ndrop #1007\ndrop #1008\ndrop #13\n" + result
        rust = "new 0#13\ndrop #11\ndrop #12\ndrop #13\n" + result
        for call in ("x.eq(vec![(loud(0),loud(1))].into_iter())", "x.ne([loud(0)].into_iter())"):
            self.only_explains(
                "RT7",
                call,
                ours,
                rust,
                ours.replace("drop #1008\n", ""),  # a leak
                ours.replace("drop #1008\n", "drop #1008\ndrop #1008\n"),
                ours.replace("drop #12\n", ""),
                ours.replace("false: bool\n10", "true: bool\n10"),
                ours.replace("new 0#13\n", "new 0#13\nclone #1\ndrop #1001\n1: u8\n"),  # before the call
            )
            # Rust compared elements too, but with the sides swapped.
            self.assertEqual(random_tests.explain(call, ours, ours.replace("#1007 #11", "#11 #1007")), "")
        for call in ("x.eq(&loud(0))", "(&mut x).ne([loud(0)].into_iter())"):
            self.assertEqual(random_tests.explain(call, ours, rust), "")

        # An iterator with a closure, which makes the elements.
        ours = "2: usize\nnew 2#6\ncall 182 1\nnew 0#7\neq #7 #6\ndrop #6\ndrop #7\n" + result
        self.only_explains(
            "RT7",
            "let mut x = (1..=3u8).map(|v| loud(key(182, &v)));\nx.ne(Some(loud(2)).into_iter());",
            ours,
            "2: usize\nnew 2#6\ndrop #6\n" + result,
            ours.replace("drop #7\n", ""),
            ours.replace("drop #7\n", "drop #7\ndrop #7\n"),
            ours.replace("drop #6\n", ""),
            ours.replace("2: usize\n", "call 182 1\n2: usize\n"),  # before the call
            ours.replace("new 2#6\n", "new 3#6\n"),  # the argument
        )
        # Behind a `filter`, Rust knows no length and calls it too.
        call = "let mut x = (1..=3u8).filter(|v| key(182, v) > 0);\nx.ne([1].into_iter());"
        self.assertEqual(random_tests.explain(call, "call 182 1\n" + result, "call 182 1\ncall 182 2\n" + result), "")

    def test_a_comparison_beside_others(self):
        # An `any` before it calls its closure in Rust too. (seed 1281003, case 207)
        source = "x.any(|v| key(212, &v) > 9); x.ne(vec![loud(2),loud(0)].into_iter());"
        result = "false: bool\ntrue: bool\n"
        before = "new 1#1\nnew 1#2\ncall 212 1#1\ndrop #1\nfalse: bool\nfalse: bool\nnew 2#3\nnew 0#4\n"
        ours = before + "eq #2 #3\ndrop #3\ndrop #2\ndrop #4\n" + result
        rust = before + "drop #3\ndrop #4\ndrop #2\n" + result
        self.only_explains(
            "RT7",
            source,
            ours,
            rust,
            ours.replace("drop #2\n", ""),
            ours.replace("call 212 1#1\n", ""),  # by the `any`
            ours.replace("call 212 1#1\n", "call 212 1#1\ncall 212 1#2\n"),
            ours.replace("drop #1\nfalse: bool\nfalse", "drop #1\nfalse: bool\ntrue"),
        )

    def test_values_after_a_comparison(self):
        # The one that only ours made takes a number, so all later ones differ. (seed 1283021, case 194)
        source = "let mut x = std::iter::repeat_with(||loud(3)).take(2); x.ne([loud(1)].into_iter()); show(&loud(2));"
        result = "false: bool\ntrue: bool\n"
        ours = "new 1#1\nnew 3#2\neq #2 #1\ndrop #1\ndrop #2\n" + result + "new 2#3\n2#3\nclone #3\ndrop #1003\ndrop #3\n0 live\n"
        rust = "new 1#1\ndrop #1\n" + result + "new 2#2\n2#2\nclone #2\ndrop #1002\ndrop #2\n0 live\n"
        self.only_explains(
            "RT7",
            source,
            ours,
            rust,
            ours.replace("new 2#3\n2#3\n", "new 2#3\n2#1\n"),  # another value
            ours.replace("drop #1003\n", ""),
            ours.replace("drop #3\n", "drop #1\n"),
            ours.replace("drop #2\n", ""),
            ours.replace("#3", "#4").replace("#1003", "#1004"),  # one more is gone than was made
            # The element that only ours made, in place of the value that then has its number in Rust.
            ours.replace("drop #3\n0 live", "drop #2\n0 live"),
            ours.replace("\n2#3\n", "\n2#2\n"),
            ours.replace("clone #3\ndrop #1003", "clone #2\ndrop #1002"),
        )

    def test_values_between_two_comparisons(self):
        source = "let mut x = std::iter::repeat_with(||loud(3)).take(9); x.eq([1,3].into_iter()); x.ne([5].into_iter());"
        result = "false: bool\nfalse: bool\n"
        first = "new 3#1\nnew 3#2\neq #1 #9\ndrop #1\ndrop #2\n" + result
        ours = first + "new 7#3\n7#3\nnew 3#4\ndrop #4\n" + result + "new 8#5\n8#5\ndrop #5\ndrop #3\n0 live\n"
        rust = result + "new 7#1\n7#1\n" + result + "new 8#2\n8#2\ndrop #2\ndrop #1\n0 live\n"
        self.only_explains(
            "RT7",
            source,
            ours,
            rust,
            *(ours.replace("drop #3\n0 live", f"drop #{other}\n0 live") for other in (1, 2, 4, 5)),
            *(ours.replace("\n8#5\n", f"\n8#{other}\n") for other in (1, 2, 3, 4, 6)),
            # The second comparison uses an element that the first one dropped.
            ours.replace("new 3#4\n", "new 3#4\nclone #2\ndrop #1002\n"),
            ours.replace("new 3#4\ndrop #4\n", "new 3#2\ndrop #2\n"),
        )
        # A single bool isn't the result of a comparison, which `show` follows by a second one.
        self.assertEqual(random_tests.explain(source, "eq #1 #2\nfalse: bool\n5\n", "false: bool\n5\n"), "")

    def test_a_wrong_result_beside_a_comparison(self):
        source = "x.contains(&loud(1)); x.ne([loud(1)].into_iter());"
        events = "new 1#1\nnew 3#2\neq #2 #1\ndrop #1\ndrop #2\n"
        results = ("false: bool\nfalse: bool\n", "false: bool\ntrue: bool\n")
        for before in results:
            ours, rust = before + events + results[1], before + "new 1#1\ndrop #1\n" + results[1]
            self.only_explains("RT7", source, ours, rust, *(other + events + results[1] for other in results if other != before))
            for wrong in ("true: bool\ntrue: bool\n", "false: bool\nfalse: bool\n", '"abc": &str\ntrue: bool\n'):
                self.assertEqual(random_tests.explain(source, ours, before + "new 1#1\ndrop #1\n" + wrong), "", wrong)

    def test_a_closure_that_logs_only_its_call(self):
        result = "false: bool\ntrue: bool\n5\n0 live\n"
        rust = "new 3#3\n7\nnew 3#4\ndrop #4\ndrop #3\n" + result
        ours = rust.replace("new 3#4\n", "new 3#4\ncall 373\neq #3 #4\n")
        source = "let mut x = [loud(3)].into_iter().map(|v| called(373, v)); x.ne(vec![note(7, loud(3))].into_iter()); say(5);"
        self.only_explains(
            "RT7",
            source,
            ours,
            rust,
            ours.replace("call 373", "call 374"),  # which no closure logs
            ours.replace("call 373", "373"),  # what isn't a closure's
            ours.replace("7\n", "7\n7\n", 1),  # a second time
            ours.replace("7\nnew 3#4\n", "new 3#4\n7\n"),  # too late
            ours.replace("new 3#4\n", "new 3#4\n7\n"),
            ours.replace("live", "live\ncall 373"),  # after the comparison
            ours.replace("5\n", "6\n"),
            ours.replace("5\n", ""),
            ours.replace("drop #4\n", ""),
        )
        self.assertEqual(random_tests.explain(source, rust, ours), "")
        self.assertEqual(random_tests.explain(source.replace("x.ne(", "x.lt("), ours, rust), "")
        # Rust asked for elements too.
        asked = rust.replace("new 3#4\n", "new 3#4\neq #4 #3\n")
        self.assertEqual(random_tests.explain(source, ours, asked), "")

    def test_a_character_that_only_rust_looks_at(self):
        source = "drain(x.split_inclusive(|c:char|asked(7,c)<'a').rev());"
        from_both_ends = "{ let mut p = x.split_inclusive(|c:char|asked(7,c)<'a'); show(&(p.next(), p.next_back())); }"
        ours = "asked 7 'x'\nasked 7 'a'\n\"a\": &str\nasked 7 'b'\n\"b\": &str\n0 live\n"
        rust = "asked 7 'x'\nasked 7 'z'\nasked 7 'a'\n\"a\": &str\nasked 7 'b'\n\"b\": &str\n0 live\n"
        others = [ours.replace("'a'", "'c'"), ours.replace("asked 7 'b'\n", ""), ours.replace('"b"', '"c"')]
        for call in (source, from_both_ends):
            self.only_explains("RT5", call, ours, rust, *others)
        for other in (
            rust.replace("asked 7 'z'\n", "asked 7 'z'\nasked 7 'y'\n"),
            rust.replace("asked 7 'a'\n", ""),
            rust + "asked 7 'a'\n",
        ):
            self.assertEqual(random_tests.explain(source, ours, other), "", other)
        for call in ("x.split_inclusive(',').rev()", "x.split_inclusive(|c:char|asked(7,c)<'a')"):
            self.assertEqual(random_tests.explain(call, ours, rust), "")

    def test_a_character_that_ours_looks_at_twice(self):
        source = "{ let mut p = x.split_inclusive(|c:char|asked(7,c)<'a'); show(&(p.next(), p.next_back())); drain(p.clone()); }"
        ours = "asked 7 'x'\nasked 7 'a'\n(..)\nasked 7 'b'\nasked 7 'a'\n\"ba\": &str\n0 live\n"
        rust = "asked 7 'x'\nasked 7 'z'\nasked 7 'a'\n(..)\nasked 7 'b'\n\"ba\": &str\n0 live\n"
        self.only_explains(
            "RT5",
            source,
            ours,
            rust,
            ours.replace("asked 7 'b'\nasked 7 'a'", "asked 7 'b'\nasked 7 'c'"),  # one that it never saw from the back
            ours.replace("asked 7 'b'\n", "asked 7 'b'\nasked 7 'a'\n"),  # a third time
            ours.replace('"ba"', '"b"'),
        )
        self.assertEqual(random_tests.explain(source, ours, rust.replace("asked 7 'z'\n", "")), "")
        # where all characters are the same one, only the count tells
        ours = "asked 7 'a'\n(..): (Option<&str>)\nasked 7 'a'\n\"a\": &str\n0 live\n"
        rust = "asked 7 'a'\nasked 7 'a'\n(..): (Option<&str>)\n\"a\": &str\n0 live\n"
        self.assertEqual(random_tests.explain(source, ours, rust), "RT5")

    def test_a_later_iterator_that_gives_a_character_twice(self):
        source = "drain(x.split_inclusive(|c:char|asked(7,c)<'b').rev()); drain(\"ba\".chars());"
        ours = "asked 7 'a'\n\"a\": &str\n\"a\": &str\n'b': char\n'b': char\n'a': char\n0 live\n"
        rust = "asked 7 'a'\nasked 7 'a'\n\"a\": &str\n\"a\": &str\n'b': char\n'a': char\n0 live\n"
        self.assertEqual(random_tests.explain(source, ours, rust), "")
        self.assertEqual(random_tests.explain(source, ours.replace("'b': char\n'b'", "'b'"), rust), "RT5")

    def test_a_character_that_another_method_asks_about(self):
        ours = "asked 7 'x'\nasked 7 'a'\n\"a\": &str\nasked 8 'b'\n1: usize\n0 live\n"
        rust = ours.replace("asked 8 'b'\n", "asked 8 'z'\nasked 8 'b'\n")
        for other in ("show(&x.find(|c:char|asked(8,c)<'c'));", "drain(x.split_inclusive(|c:char|asked(8,c)<'c'));"):
            source = "drain(x.split_inclusive(|c:char|asked(7,c)<'b').rev());\n" + other
            self.assertEqual(random_tests.explain(source, ours, rust), "")
        both = "drain(x.split_inclusive(|c:char|asked(7,c)<'b').rev());\ndrain(x.split_inclusive(|c:char|asked(8,c)<'c').rev());"
        self.assertEqual(random_tests.explain(both, ours, rust), "RT5")

    def test_a_character_that_another_iterator_loses(self):
        source = 'drain("".split_inclusive(|c:char|asked(7,c)<\'b\').rev()); drain("AZ".chars());'
        ours, rust = "returned 0\n'Z': char\n0 live\n", "returned 0\n'A': char\n'Z': char\n0 live\n"
        self.assertEqual(random_tests.explain(source, ours, rust), "")

    def test_the_generator_marks_what_a_closure_is_asked(self):
        topics = random_tests.RANDOM / "src/topics"
        self.assertIn("|c:char|asked($N,c)<", (topics / "text.rt").read_text(encoding="utf-8"))
        self.assertIn("|v| { $captured_~ called($N, v) }", (topics / "library.rt").read_text(encoding="utf-8"))

    def test_a_step_that_counts_what_is_left(self):
        ours = '"StepBy { iter: 1..5, step_minus_one: 2, first_take: true }": String\n1: u8\n'
        source = 'let mut x = (1..5u8).step_by(3); show(&format!("{x:?}"));'
        self.only_explains("RT4", source, ours, ours.replace("1..5", "1..2"), ours.replace("one: 2", "one: 3"))

    def test_a_heap_that_gives_another_of_equal_elements(self):
        made = "new 2#4\nnew 2#5\nnew 1#6\n"
        ours = made + "cmp #6 #4\nSome(2#4): Option<Loud>\ndrop #4\ndrop #5\ndrop #6\n"
        rust = made + "partial_cmp #4 #6\ncmp #4 #5\nSome(2#5): Option<Loud>\ndrop #5\ndrop #4\ndrop #6\n"
        self.only_explains(
            "RT3",
            "BinaryHeap::from([loud(2),loud(2),loud(1)]).pop()",
            ours,
            rust,
            ours.replace("2#4)", "1#6)"),  # not the largest
            ours.replace("drop #5", "drop #4"),  # one is dropped twice, and one never
            ours.replace("drop #5\ndrop #6", "drop #6\ndrop #5"),  # another order of what isn't equal
        )

    def test_an_iterator_that_keeps_what_has_ended(self):
        ours = 'false: bool\n"(2, Fuse { iter: None })": String\n0 live\n'
        rust = ours.replace("None", "Some(5..=3)")
        self.only_explains(
            "RT11",
            "(3..=3u8).fuse()",
            ours,
            rust,
            ours.replace("None", "Some(4..=3)"),
            ours.replace("2", "3"),
            ours.replace("0 live", "1 live"),
        )
        self.assertEqual(random_tests.explain("(3..=3u8).fuse()", rust, ours), "")

    def test_an_ended_iterator_dropped_before_its_guard(self):
        source = (
            "let mut x = std::iter::repeat_n(loud(2),2).take_while({|v| {  key(175, &v) == 1 } }).fuse();\n"
            "let mut r = Guard(x).next();"
        )
        ours = (
            "returned 0\nnew 2#1\n777: u16\n6\nclone #1\ncall 175 2#1001\ndrop #1001\ndrop #1\n4\n"
            "false: bool\nNone: Option<Loud>\n0 live\n"
        )
        rust = ours.replace("drop #1\n4", "4\ndrop #1")
        self.only_explains(
            "RT11",
            source,
            ours,
            rust,
            ours.replace("drop #1\n", ""),
            ours.replace("drop #1\n", "drop #2\n"),
            ours.replace("drop #1001\ndrop #1", "drop #1\ndrop #1001"),
            ours.replace("2#1001", "3#1001"),
            ours.replace("None", "Some(2#1)"),
            ours.replace("0 live", "1 live"),
        )
        self.assertEqual(random_tests.explain(source, rust, ours), "")
        for word in (".fuse()", "Guard(x).next()", "175", "loud(2)", ",2)"):
            self.assertEqual(random_tests.explain(source.replace(word, ""), ours, rust), "")
        self.assertEqual(random_tests.explain(source.replace("== 1", "== 2"), ours, rust), "")

    def test_clones_that_are_passed_over(self):
        source = "let mut x = std::iter::repeat_n((loud(1),loud(1)),2).cycle().take(7).fuse(); x.count()"
        used = "clone #1001\nclone #1002\n{}drop #2001\ndrop #2002\n6: usize\n"
        ours, rust = used.format("clone #2001\nclone #2002\ndrop #3001\ndrop #3002\n"), used.format("")
        self.only_explains(
            "RT12",
            source,
            ours,
            rust,
            ours.replace("drop #3001\ndrop #3002\n", "drop #3002\ndrop #3001\n"),
            ours.replace("clone #2002\n", ""),
            ours.replace("drop #3002\n", ""),
            ours.replace("6", "5"),
        )
        self.assertEqual(random_tests.explain(source, rust, ours), "")  # ours lacks some
        one = "clone #1\ndrop #1001\n1: usize\n"
        self.only_explains("RT12", "repeat_n(loud(1),2).count()", one, "1: usize\n", one.replace("1001", "1"))
        back = "let mut x = std::iter::repeat_n(loud(1),3).take(2); let mut r = x.next_back();"
        self.assertEqual(random_tests.explain(back, one, "1: usize\n"), "RT12")
        self.assertEqual(random_tests.explain(back.replace(".take(2)", ""), one, "1: usize\n"), "")
        self.assertEqual(random_tests.explain("vec![loud(1)].into_iter().count()", one, "1: usize\n"), "")

    def test_only_the_unspecified_end_of_an_exhausted_inclusive_range(self):
        random_tests.STANDING.add("RT24")
        # Seed 1423026 of library, case 563. A different item or a change anywhere else still fails the night.
        source = """mod case563 { use support::*; use crate::part563::*; pub fn run() {
let mut x = (3..=3u8);
if false { trait Rival: Drop { fn unused(&mut self) -> u16 { 777 } } let mut r = x.next_back(); return; }
{ trait Rival: Drop { fn unused(&mut self) -> u16 { 777 } } let mut r = x.next_back();
show(&Probe(&r).is_reference()); show(&r); drain(r); }
{ trait Rival: Drop { fn unused(&mut self) -> u16 { 777 } } let mut r = x.into_inner();
show(&Probe(&r).is_reference()); show(&r); }
} }"""
        ours = "returned 0\nfalse: bool\nSome(3): Option<u8>\n3: u8\nfalse: bool\n(3, 3): (u8, u8)\n0 live\n"
        rust = ours.replace("(3, 3)", "(3, 2)")
        self.only_explains(
            "RT24",
            source,
            ours,
            rust,
            ours.replace("Some(3)", "Some(2)"),
            ours.replace("3: u8", "4: u8"),
            ours.replace("0 live", "1 live"),
            ours.replace("(3, 3)", "(4, 3)"),
            ours + "more\n",
        )
        for value in (0, 1, 255, 256):
            given = source.replace("3..=3u8", f"{value}..={value}u8")
            result = ours.replace("3", str(value))
            oracle = result.replace(f"({value}, {value})", f"({value}, {value - 1})")
            want = "RT24" if 1 <= value <= 255 else ""
            self.assertEqual(random_tests.explain(given, result, oracle), want)
        for bad in ("2..=3u8", "3..=4u8", "3..3u8"):
            self.assertEqual(random_tests.explain(source.replace("3..=3u8", bad), ours, rust), "")
        for bad in ("x.next()", "x.nth_back(1)", "x.next_back(); x = 1..=3u8"):
            self.assertEqual(random_tests.explain(source.replace("x.next_back()", bad), ours, rust), "")
            dead, _, live = source.rpartition("x.next_back()")
            self.assertEqual(random_tests.explain(dead + bad + live, ours, rust), "")
        self.assertEqual(random_tests.explain(source.replace("into_inner", "clone"), ours, rust), "")
        self.assertEqual(random_tests.explain(source, ours, rust.replace("(3, 2)", "(3, 1)")), "")
        self.assertEqual(random_tests.explain(source, rust, ours), "")
        with mock.patch.object(random_tests, "STANDING", random_tests.STANDING - {"RT24"}):
            self.assertEqual(random_tests.explain(source, ours, rust), "")

    def test_a_fixed_problem_explains_nothing(self):
        random_tests.STANDING.remove("FE40")
        self.assertEqual(random_tests.explain(self.ARRAY, self.RATTLE, self.RUST), "")

    def test_running_out_of_memory_hides_nothing_else(self):
        huge = "x.reserve(usize::MAX);"
        texts = dict.fromkeys(["unoptimized", "dev", "O3"], "ran out of stack\n1\n")
        texts |= {"interpreter": "aborted: HeapOverflow\n1\n", "Rust": "panicked\n1\n"}
        self.assertTrue(random_tests.ran_out_of_memory(huge, texts))
        for call in ("x.repeat(i(usize::MAX)-1)", "Vec::<T>::with_capacity(usize::MAX/2+1)", "vec![x[0].clone(); usize::MAX]"):
            self.assertTrue(random_tests.ran_out_of_memory(call, texts))
        for modest in ("x.reserve(1);", "show(&x[usize::MAX]);", "x.push(1); show(&x.get(usize::MAX));"):
            self.assertFalse(random_tests.ran_out_of_memory(modest, texts))
        for way, text in {
            "dev": "ran out of stack\n2\n",
            "O3": "panicked\n1\n",
            "interpreter": "ran out of stack\n1\n",
            "Rust": "panicked\n2\n",
        }.items():
            self.assertFalse(random_tests.ran_out_of_memory(huge, texts | {way: text}))
        for text in ("returned 0\n1\n", "returned 0\n1\n2\n", "panicked\n1\n2\n"):
            self.assertFalse(random_tests.ran_out_of_memory(huge, texts | {"Rust": text}))


REASONS = ["index out of bounds", "attempt to add with overflow", "min > max"]  # one of each kind
ENOUGH = {random_tests.STOPPED + said: least for said, (_, least) in zip(REASONS, random_tests.KINDS.values())}


class Adding(unittest.TestCase):
    def reasons(self, machines, *findings, without=None, minutes=20, count=5, stopped=None):
        """Why the night fails, if one machine compared everything but this so often, and found these.

        A check stopped so many cases for each reason, or else as many as a night needs.
        """
        stopped = ENOUGH if stopped is None else stopped
        refusals = {random_tests.REFUSED + reason: n for reason, n in (("Rattle: never", 1), ("Rust: no", 5), ("Rattle: no", 3))}
        done = {topic: [way for way in random_tests.ways_to_run(topic) if (topic, way) != without] for topic in [PLAIN, *TOPICS]}
        found = [[topic, dict.fromkeys(ways, count), {}, []] for topic, ways in done.items()]
        found.append(["order", {}, {"refused": 2, **refusals, **stopped}, findings])
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
            (Path(folder) / "random-0").mkdir()
            (Path(folder) / "random-0/result.json").write_text(json.dumps(found), encoding="utf-8")
            with mock.patch.dict(os.environ, MINUTES=str(minutes)):
                failed = random_tests.add_up(machines, folder)
        self.said = out.getvalue()
        self.verdict, *reasons = out.getvalue().split("\n\n")[-2].splitlines()
        self.assertEqual((self.verdict[:5], failed), ("FAIL ", True) if reasons else ("PASS ", False))
        return reasons

    def test_a_disagreement(self):
        self.assertEqual(self.reasons(1), [])
        self.assertIn("\nNot compared: refused 2\n\n", self.said)
        self.assertTrue(self.said.endswith("\n\nErrors that lines went for:\n- 3 Rattle: no\n- 1 Rattle: never\n- 5 Rust: no\n"))
        found = {"seed": 7, "topic": "order", "case": 101, "what": "O3 disagreed", "known": ""}
        self.assertIn("order: O3 disagreed, 2 times. The first is seed 7, case 101", self.reasons(1, found, found | {"seed": 8})[0])

    def test_a_known_one_is_named_and_hides_no_new_one(self):
        known = {"seed": 6, "topic": "order", "case": 101, "what": "Rust disagreed", "known": "FE40"}
        self.assertEqual(self.reasons(1, known), [])
        self.assertIn("Known, FE40. order: Rust disagreed, 1 times. The first is seed 6", self.said)
        self.assertEqual(len(self.reasons(1, known, known | {"known": ""})), 1)

    def test_what_did_not_happen(self):
        self.assertEqual(self.reasons(2), ["- 1 of 2 machines compared anything"])
        self.assertIn("- 0 of 1 machines compared anything", self.reasons(1, count=0))
        for missing in (("order", "O3"), (PLAIN, "unchecked")):
            self.assertEqual(self.reasons(1, without=missing), ["- {}: nothing was compared with {}".format(*missing)])

    def test_a_night_with_too_few(self):
        ways = sum(len(random_tests.ways_to_run(topic)) for topic in [PLAIN, *TOPICS])
        enough = random_tests.NIGHT // ways + 1
        for minutes, count, reasons, verdict in (
            (90, 1, ["- too few comparisons"], f"FAIL {ways} comparisons, and a night needs 300,000"),
            (89, 1, [], f"PASS {ways} comparisons, and a night needs 300,000"),
            (90, enough, [], f"PASS {enough * ways:,} comparisons"),
        ):
            self.assertEqual((self.reasons(1, minutes=minutes, count=count), self.verdict), (reasons, verdict))

    def test_a_night_without_a_kind_of_fault(self):
        for (kind, (_, least)), reason in zip(random_tests.KINDS.items(), ENOUGH):
            alone = reason.replace(random_tests.STOPPED, random_tests.STOPPED_ALONE)
            for changed in ({reason: least - 1}, {reason: 0, alone: least}):
                stopped = ENOUGH | changed
                self.assertEqual(self.reasons(1, stopped=stopped), [])
                few = f"- faults: {stopped[reason]:,} cases showed {kind}, and a night needs {least:,}"
                self.assertIn(few, self.reasons(1, minutes=90, stopped=stopped))

    def test_the_faults_are_shown(self):
        index, fit, requirement = random_tests.KINDS
        stopped = {"index out of bounds": 1200, "mid > len": 30, "attempt to add with overflow": 7, "_ is large": 2}
        self.reasons(1, stopped={random_tests.STOPPED + said: count for said, count in stopped.items()})
        for line in (
            f"- 1,230 for {index}: index out of bounds 1200, mid > len 30\n",
            f"- 7 for {fit}, and a night needs 600: attempt to add with overflow 7\n",
            f"- 0 for {requirement}, and a night needs 500: \n",
            f"- 2 for {random_tests.OTHER}: _ is large 2\n",
        ):
            self.assertIn(line, self.said)


if __name__ == "__main__":
    unittest.main()
