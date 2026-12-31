# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The ranking inside proof steps, from logs that are whole, damaged, cut off or without Bazel's own lines."""

import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import proof_ranking as ranking

# Two families in one check: 5 s of elaboration, of which 4 were split by 8 steps, and 3 s of the kernel.
FAMILIES = [
    "proof-family-v1 7 begin a 5 2 5000000 3000000",
    "proof-family-v1 7 needs.lemma 3 0 4000000 2500000 0 3000000 8 9 9 0 0 6 2 0 0 0",
    "proof-family-v1 7 other 2 2 1000000 500000 0 900000 0 0 0 0 0 0 0 0 0 0",
    "proof-family-v1 7 end",
]


# The proofs of a crate, by tactic. 100 steps and 10 s of `answers`, and 3 s that a reused one took to load.
PROOFS = [
    "proof-family-v1 7 begin a 5 1 13000000 1000000",
    "proof-family-v1 7 answers 5 1 13000000 1000000 0 9000000 100 9 9 0 0 90 10 0 0 0",
    "proof-family-v1 7 end",
]
TACTICS = [
    "proof-tactic-v1 7 begin",
    "proof-tactic-v1 7 failed answers grind 2 60 6000000",
    "proof-tactic-v1 7 gave answers grind 3 10 1000000",
    "proof-tactic-v1 7 rest answers - 5 30 6000000",
    "proof-tactic-v1 7 declaration answers 8000000 500000 70000000 1 60000000 A-crate-answers b-proof-tactic-v1",
    "proof-tactic-v1 7 declaration goals 4000000 100 0 0 0 A c?d",
    "proof-tactic-v1 7 end 5",
]


def check(count=5, reused=2, elab=5000000, kernel=3000000, workers=3, elapsed=4000000):
    return f"antt-time-v1 7 check {workers} {elapsed} {count} {reused} {elab} {kernel}"


def theorem(crate="a", families=FAMILIES, bazel=True, load=1000000):
    return [
        *([f"INFO: From Checking the theorem of //compiler/{crate}:{crate}:"] if bazel else []),
        f"rattle-time-v1 {crate} theorem.load {load}",
        check(),
        "antt-time-v1 7 module 5 2 5000000 3000000 A -",
        *families,
        f"rattle-time-v1 {crate} theorem.prove 9000000",
        f"rattle-time-v1 {crate} theorem.finish 500000",
    ]


class Ranking(unittest.TestCase):
    def read(self, lines, problems=()):
        said = []
        found = list(ranking.steps(lines, said))
        self.assertEqual(said, [*problems])
        for step in found:  # Whatever is known, the rows add up to what AnTT measured.
            self.assertAlmostEqual(sum(step.work.values()) + step.waiting, step.check * step.workers)
        return found

    def main(self, *words, lines):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as problems:
            status = ranking.main(words, lines)
        return status, out.getvalue(), problems.getvalue()

    def test_one_theorem(self):
        [step] = self.read(theorem())
        self.assertEqual((step.name, step.crate, step.kind), ("//compiler/a:a", "a", "theorem"))
        self.assertEqual(step.elapsed, {"load": 1, "prove": 9, "finish": 0.5})
        self.assertEqual((step.check, step.generating, step.waiting), (4, 5, 4))
        self.assertEqual((step.workers, step.declarations, step.reused), (3, 5, 2))
        work = {("needs.lemma", "terms"): 3, ("needs.lemma", "unification"): 1, ("needs.lemma", ranking.KERNEL): 2.5}
        self.assertEqual(step.work, work | {("other", ranking.WHOLE): 1, ("other", ranking.KERNEL): 0.5})
        status, out, problems = self.main(lines=theorem())
        self.assertEqual((status, problems), (0, ""))
        self.assertIn("//compiler/a:a, theorem: 10.5 s by the clock, measured", out)
        self.assertIn("5.0 s  47.6%  prove less that check, mostly generating", out)
        self.assertIn("Elaboration 5.0 s and the kernel, with preparing, 3.0 s, both measured", out)
        rows = [line.split() for line in out.splitlines() if "needs.lemma" in line]
        self.assertEqual(rows[0], ["3.0", "s", "37.5%", "needs.lemma", "terms", "split", "by", "steps"])
        self.assertEqual(rows[1], ["2.5", "s", "31.2%", "needs.lemma", "kernel,", "with", "preparing", "measured"])
        self.assertIn("4.0 s         waiting", out)

    def test_githubs_log_has_words_before_each_line(self):
        log = [f"test (4)\tTest\t2026-12-31T01:02:03.4567890Z {line}\n" for line in theorem()]
        [step], [plain] = self.read(log), self.read(theorem())
        self.assertEqual(vars(step), vars(plain))

    def test_steps_without_families_count_by_their_kind(self):
        log = [
            "INFO: From Checking the logic of //bazel:checked_logic:",
            check(),
            "INFO: From Checking the typing of //library/core:core:",
            check(),
            "INFO: From Checking the contracts of //library/heap:heap:",
            check(),
            "rattle-time-v1 heap contracts.prove 5000000",
            "INFO: From Taking the verdict of //library/heap:heap:",
            "rattle-time-v1 heap verdict.inputs 5000000",
            "INFO: From Compiling something else:",
        ]
        found = self.read(log)
        self.assertEqual([it.kind for it in found], ["logic", "typing", "contracts", "verdict"])
        self.assertEqual([it.name for it in found][:2], ["//bazel:checked_logic", "//library/core:core"])
        self.assertEqual([it.generating for it in found], [0, 0, 1, 0])
        self.assertEqual(found[0].work, {("all of logic", ranking.WHOLE): 5, ("all of logic", ranking.KERNEL): 3})
        self.assertEqual(found[3].work, {})
        status, out, problems = self.main(lines=log)  # and none of them is a theorem
        self.assertEqual((status, out), (1, ""))
        self.assertIn("No such step says where its time went", problems)

    def test_without_bazels_lines(self):
        """The compiler's own output has none. A crate that comes twice was proved twice."""
        log = theorem(bazel=False) + theorem("b", bazel=False) + theorem("b", bazel=False) + [check()]
        found = self.read(log)
        self.assertEqual([it.name for it in found], ["a", "b", "b", "-"])
        self.assertEqual([it.check for it in found], [4] * 4)
        self.assertEqual(found[3].kind, "logic or typing")
        # With them a check belongs to the step even if it comes before the compiler's first row.
        log = theorem()
        log.insert(1, log.pop(2))
        [step] = self.read(log)
        self.assertEqual((step.name, step.check, step.generating), ("//compiler/a:a", 4, 5))
        # A check in a step of its own before a crate's rows isn't the crate's.
        found = self.read([*theorem(), "INFO: From Checking the typing of //x:x:", check(), *theorem("b")])
        self.assertEqual([(it.name, it.check) for it in found], [("//compiler/a:a", 4), ("//x:x", 4), ("//compiler/b:b", 4)])

    def test_two_checks_in_one_step(self):
        """The compiler tries again with other settings. Only one of the checks has families."""
        log = theorem()
        log.insert(2, check(count=1, reused=0, elab=1000000, kernel=0))
        [step] = self.read(log[:-2] + log[-2:])
        self.assertEqual((step.check, step.declarations), (8, 6))
        self.assertEqual(step.work["all of theorem", ranking.WHOLE], 1)
        self.assertEqual(step.work["needs.lemma", "terms"], 3)

    def test_damage_is_named_and_loses_no_time(self):
        other = FAMILIES[0].replace(" 5 2 ", " 6 2 "), FAMILIES[1].replace(" 3 0 ", " 4 0 "), *FAMILIES[2:]
        for name, families, said in (
            ("cut", FAMILIES[:3], "truncated"),
            ("no head", FAMILIES[1:], "outside matching block"),
            ("wrong sum", [*FAMILIES[:2], FAMILIES[3]], "totals disagree"),
            ("wrong phases", [FAMILIES[0], FAMILIES[1].replace(" 8 9 9", " 7 9 9"), *FAMILIES[2:]], "inconsistent"),
            ("of no check", other, "belong to no check"),
        ):
            with self.subTest(name):
                problems = []
                [step] = ranking.steps(theorem(families=families), problems)
                self.assertEqual(step.work, {("all of theorem", ranking.WHOLE): 5, ("all of theorem", ranking.KERNEL): 3})
                self.assertEqual((step.check, step.elapsed["finish"]), (4, 0.5))
                self.assertEqual(len(problems), 1)
                self.assertIn(said, problems[0])
        damaged = ["antt-time-v1 7 check 3 x", "antt-time-v1", "rattle-time-v1 a theorem.prove -5", "rattle-time-v1 "]
        self.assertEqual(self.read(damaged, ["A row of AnTT's is damaged"] * 2 + ["A row of the compiler's is damaged"] * 2), [])
        status, out, problems = self.main(lines=[*theorem(), *damaged])
        self.assertEqual(status, 1)
        self.assertIn("//compiler/a:a, theorem", out)
        self.assertIn("A row of AnTT's is damaged, 2 times", problems)

    def with_tactics(self, tactics=TACTICS, crate="a"):
        log = theorem(crate, families=[*PROOFS, *tactics])
        return [check(reused=1, elab=13000000, kernel=1000000, elapsed=5000000) if " check " in line else line for line in log]

    def test_calls_of_tactics(self):
        [step] = self.read(self.with_tactics())
        grind = {("answers", "grind", "failed"): 6, ("answers", "grind", "gave"): 1, ("answers", "-", "rest"): 6}
        self.assertEqual(step.tactics, grind)
        self.assertEqual(step.calls["answers", "grind", "failed"], 2)
        self.assertEqual([it[-1] for it in step.dearest], ["A-crate-answers.b-proof-tactic-v1", "A.c?d"])
        status, out, _ = self.main(lines=self.with_tactics())
        self.assertEqual(status, 0)
        self.assertIn(" 6.0 s  46.2%  answers            grind failed                   2 calls", out)
        self.assertIn(" 6.0 s  46.2%  answers            in no call that AnTT kept      5 declarations", out)
        self.assertIn(" 8.00    0.50   70.00   60.00  answers            A-crate-answers.b-proof-tactic-v1", out)
        # A compiler that doesn't say it leaves no word of it.
        self.assertNotIn("tactic", self.main(lines=self.with_tactics([]))[1])
        kept = ranking.total(self.read([*self.with_tactics(), *theorem("c"), *self.with_tactics(crate="b")]))
        self.assertIn(["answers", "grind", "failed", 12, 4], kept["tactics"])
        self.assertIn("grind failed                   4 calls", self.main("--total", lines=self.with_tactics() * 2)[1])

    def test_two_reports_on_tactics_in_one_step(self):
        log = self.with_tactics()
        log[2:2] = [log[2], *PROOFS, *TACTICS]
        [step] = self.read(log)
        self.assertEqual((step.tactics["answers", "grind", "failed"], len(step.dearest)), (12, 4))

    def test_damaged_calls_of_tactics_leave_the_rest_of_the_step(self):
        for name, tactics, said in (
            ("cut", TACTICS[:4], "cut off"),
            ("no head", TACTICS[1:], "mixed, or one is cut off"),
            ("two heads", TACTICS[:1] + TACTICS, "mixed"),
            ("another's row", [*TACTICS[:2], TACTICS[2].replace("v1 7", "v1 8"), *TACTICS[3:]], "mixed"),
            ("a row less", TACTICS[:2] + TACTICS[3:], "missing"),
            ("other steps", [*TACTICS[:3], TACTICS[3].replace(" 30 ", " 31 "), *TACTICS[4:]], "don't add up"),
            ("other time", [*TACTICS[:3], TACTICS[3].replace(" 6000000", " 6000001"), *TACTICS[4:]], "don't add up"),
            ("another family", [*TACTICS[:3], TACTICS[3].replace("answers", "goals"), *TACTICS[4:]], "damaged"),
            ("no number", [*TACTICS[:3], TACTICS[3].replace(" 30 ", " x "), *TACTICS[4:]], "damaged"),
            ("half a row", [*TACTICS[:4], TACTICS[4][:60], *TACTICS[5:]], "damaged"),
            ("twice", TACTICS + TACTICS, "don't add up"),
        ):
            with self.subTest(name):
                problems = []
                [step] = ranking.steps(self.with_tactics(tactics), problems)
                self.assertEqual((step.tactics, step.dearest), ({}, []))
                self.assertEqual(sum(step.work.values()), 14)
                self.assertEqual(len(problems), 1)
                self.assertIn(said, problems[0])

    def test_a_step_that_failed_or_was_cut_off(self):
        """Without its last row it has no time for `prove`, but AnTT's check counts, and the next step isn't mixed up with it."""
        [first, second] = self.read(theorem()[:-2] + theorem("b"))
        self.assertEqual((first.name, first.check, first.generating, first.elapsed), ("//compiler/a:a", 4, 0, {"load": 1}))
        self.assertEqual((second.name, second.check, second.generating), ("//compiler/b:b", 4, 5))
        # Bazel named the step, so a check after `prove` is the step's too, but no part of what `prove` took.
        [step] = self.read([*theorem(), check()])
        self.assertEqual((step.check, step.generating), (8, 5))
        for number in range(len(theorem()) + 1):
            problems = []
            for step in ranking.steps(theorem()[:number], problems):
                self.assertAlmostEqual(sum(step.work.values()) + step.waiting, step.check * step.workers)
            self.assertLessEqual(len(problems), 1)

    def test_a_total_over_all_steps(self):
        log = [*theorem(), *theorem("b"), "INFO: From Checking the typing of //x:x:", check()]
        kept = ranking.total(self.read(log))
        self.assertEqual(kept["steps"], {"theorem": 2, "typing": 1})
        self.assertEqual(kept["work"][0], ["needs.lemma", "terms", 6, 2])
        self.assertIn(["needs.lemma", ranking.KERNEL, 5, 2], kept["work"])
        self.assertIn(["all of typing", ranking.WHOLE, 5, 1], kept["work"])
        self.assertEqual(ranking.both(kept["work"]), (9, 15))
        parts = {"AnTT's check": 8, "generating": 10, "waiting": 8, "load": 2, "finish": 1}
        self.assertEqual(kept["elapsed"]["theorem"], parts)
        status, out, _ = self.main("--total", lines=log)
        self.assertEqual(status, 0)
        self.assertIn("All of 2 theorem, 1 typing.", out)
        self.assertIn("Elaboration 15.0 s and the kernel, with preparing, 9.0 s", out)
        self.assertEqual(ranking.total([]), {"steps": {}, "elapsed": {}, "work": [], "tactics": []})

    def test_selecting_a_crate(self):
        log = [*theorem(), *theorem("b", load=3000000)]
        for name in ("b", "//compiler/b:b"):
            status, out, _ = self.main("--crate", name, lines=log)
            self.assertEqual(status, 0)
            self.assertIn("//compiler/b:b, theorem", out)
            self.assertNotIn("//compiler/a:a", out)
        status, out, _ = self.main(lines=log)
        self.assertLess(out.index("//compiler/b:b"), out.index("//compiler/a:a"))  # the slowest first
        self.assertEqual(self.main("--crate", "c", "--total", lines=log)[:2], (1, ""))

    def test_non_text_in_a_diagnostic(self):
        log = b"\xff\n" + "\n".join(theorem()).encode()
        ran = subprocess.run([sys.executable, "-X", "utf8", ranking.__file__], input=log, capture_output=True, check=True)
        self.assertIn(b"//compiler/a:a, theorem: 10.5 s", ran.stdout)


if __name__ == "__main__":
    unittest.main()
