#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The verdict on made-up runs. The job starts with these, before it builds anything."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import direct  # noqa: E402

LIMITS = audit.read(audit.HERE / "limits.json")
CRATE = "proof_terms"
BASE = dict(goals_s=8.0, goals_cpu_s=8.2, rounds_s=70.0, generation_s=90.0, generation_cpu_s=280.0, check_s=330.0, peak_mib=10000.0)
NOISE = {"A1": 0.0, "B1": 0.3, "B2": -0.4, "A2": 0.6}


def runs(noise=1, **added):
    """Four runs with a little noise. `added` says how much more B has of each thing, once or as a pair for B1 and B2."""
    found = {}
    for tag in audit.ORDER:
        row = {}
        for key, value in BASE.items():
            more = added.get(key, 0)
            more = more if isinstance(more, tuple) else (more, more)
            row[key] = value + noise*NOISE[tag]*(0.1 if key.startswith("goals") else 1) + (more[int(tag[1])-1] if tag[0] == "B" else 0)
        row["generation_s"] += row["goals_s"] - BASE["goals_s"]
        row["command_s"] = row["generation_s"] + row["check_s"] + 2
        row["goals_to_rounds"] = row["goals_s"] / row["rounds_s"]
        row.update(kernels_s=980.0, cpu_lower_s=1480.0, declarations=262916, stages=dict(rounds=[1, 2, 3]))
        found[tag] = dict(targets={target: dict(row) for target in audit.TARGETS}, build=dict(wall_s=1800.0, cpu_s=5900.0))
    return found


def said(*rows):
    """A log with one theorem. Each row is a stage, its second, its memory in bytes and its ticks."""
    lines = [f"rattled-stage-v1 {name} {int(at*1e6)} {held} 7 (rattle) S {'0 '*10}{ticks} 3 0 0" for name, at, held, ticks in rows]
    return "INFO: From Checking the theorem of //a:b:\n" + "\n".join(lines) + "\nINFO: From Checking the theorem of //a:c:\nx\n"


STAGES = [("plan", 1, 2**20, 10), ("functions", 2, 2**21, 20), ("early", 3, 2**21, 30), ("project", 4, 2**21, 40), ("goals", 5, 2**21, 50),
          ("generate", 13, 2**22, 850), ("round", 14, 2**22, 860), ("collect", 16, 2**23, 1400), ("round", 17, 2**22, 1500),
          ("collect", 20, 2**24, 2200), ("cite", 21, 2**22, 2300), ("check", 22, 2**22, 2400)]


class Verdict(unittest.TestCase):
    def claim(self, crate=CRATE, limits=LIMITS, **words):
        return audit.compare(runs(**words), limits)["claims"][crate]

    def test_a_gain_names_all_that_stands_beside_it(self):
        text = self.claim(goals_s=-4.5)
        self.assertRegex(text, r"^gain, as expected: 5\d\.\d% of the time to state the goals, 4\.5\d* s by the clock\. Processor time of that stage: ")
        for words in ("Generation and setup: ", "The whole command: ", "The AnTT check, with the same input: "):
            self.assertIn(words, text)

    def test_an_unresolved_command_is_no_shorter_run(self):
        self.assertRegex(self.claim(goals_s=-4.5, check_s=(9, -20)), r"^gain, .*The whole command: .*\(not resolved\).* So this is no shorter run\.$")
        self.assertNotIn("no shorter run", self.claim(goals_s=-4.5))

    def test_a_longer_command_or_generation_is_a_loss(self):
        self.assertEqual(self.claim(goals_s=-4.5, check_s=40), "loss: the whole command takes longer with the change")
        self.assertEqual(self.claim(goals_s=-4.5, generation_s=9, check_s=-60), "loss: generation and setup takes longer with the change")
        self.assertEqual(self.claim(goals_s=2), "loss: stating the goals takes longer with the change")

    def test_both_pairs_have_to_show_it_against_the_same_work(self):
        for words in (dict(), dict(goals_s=(-4, 1)), dict(goals_s=(-4, -0.05)),
                      dict(goals_s=-0.8, rounds_s=(-8, -8))):  # a faster machine in both B makes the same share of all stages
            self.assertEqual(self.claim(**words), "no gain shown", words)

    def test_memory_and_processor_time_have_a_limit(self):
        self.assertRegex(self.claim(goals_s=-4.5, peak_mib=600), r"^refused: .* over 5% higher in both pairs$")
        self.assertRegex(self.claim(goals_s=-4.5, peak_mib=(600, 400)), r"^gain")
        self.assertRegex(self.claim(goals_s=-4.5, goals_cpu_s=6), r"^refused: stating the goals takes more additional processor time")
        self.assertRegex(self.claim(goals_s=-4.5, goals_cpu_s=(6, 3)), r"^gain")

    def test_a_gain_beyond_four_processors_needs_an_explanation(self):
        self.assertRegex(self.claim(goals_s=-6.5), r"^not claimed: \d\d\.\d% is more than four processors can save")
        self.assertRegex(self.claim(goals_s=-2), r"^gain, less than expected: 2\d\.\d%")

    def test_each_crate_has_its_own_verdict(self):
        some = runs(goals_s=-4.5)
        for tag in "B1", "B2":
            some[tag]["targets"][audit.TARGETS[1]] = some["A2"]["targets"][audit.TARGETS[1]]
        claims = audit.compare(some, LIMITS)["claims"]
        self.assertEqual(set(claims), {"proof_terms", "resolve", "simplify", "the small crates"})
        self.assertEqual(claims["resolve"], "no gain shown")
        self.assertRegex(claims["simplify"], "^gain")
        self.assertRegex(claims["the small crates"], "^nothing about time")

    def test_three_runs_give_differences_and_no_claim(self):
        some = runs(goals_s=-4)
        del some["A2"]
        result = audit.compare(some, LIMITS)
        self.assertEqual(result["claims"], {})
        self.assertEqual(result["differences"][CRATE]["goals_s"]["result"], "incomplete")

    def test_different_work_is_refused(self):
        other = runs()
        other["B2"]["targets"][audit.TARGETS[1]]["declarations"] += 1
        self.assertRaises(ValueError, audit.compare, other, LIMITS)
        other = runs()
        other["B2"]["targets"][audit.TARGETS[1]]["stages"] = dict(rounds=[1])
        self.assertRaises(ValueError, audit.compare, other, LIMITS)


class Reading(unittest.TestCase):
    def test_stages(self):
        found = audit.stretches(audit.marks(said(*STAGES), "//a:b"), 100)
        self.assertEqual(found["wall_s"], dict(plan=1, functions=1, early=1, project=1, goals=8, generate=1, round=5, collect=2, cite=1))
        self.assertEqual(found["cpu_s"]["goals"], 8)
        self.assertEqual(found["held_mib"]["generate"], 4)
        self.assertEqual(found["rounds"], [dict(begins_s=13, attempts_s=2, collects_s=1, held_mib=[4, 8, 4]), dict(begins_s=16, attempts_s=3, collects_s=1, held_mib=[4, 16, 4])])

    def test_stages_that_are_missing_twice_or_late(self):
        for rows in (STAGES[1:], STAGES[:7]+STAGES[8:], STAGES+STAGES, [], STAGES[:4]+[STAGES[5], STAGES[4]]+STAGES[6:],
                     STAGES[:4]+[("goals", 14, 2**21, 50)]+STAGES[5:]):
            self.assertRaises(ValueError, audit.marks, said(*rows), "//a:b")
        self.assertRaises(ValueError, audit.marks, said(*STAGES), "//a:d")

    def test_processor_time_where_the_check_begins(self):
        series = [[1.0, 100], [2.0, 300], [3.0, 700]]
        self.assertEqual([audit.ticks_at(series, age) for age in (1.5, 2.0, 2.5)], [200, 300, 500])
        self.assertRaises(ValueError, audit.ticks_at, series, 3.0)

    def test_planted_differences_are_named(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder).resolve()
            root, label = folder / "bin", "//tests/a:b"
            own = root / "tests/a"
            for step in audit.STEPS:
                (own / f"b.{step}.cache").mkdir(parents=True)
                for module in "MN":
                    (own / f"b.{step}.cache/{module}.oantt").write_bytes(b"module")
            for suffix in audit.FILES:
                (own / f"b.{suffix}").write_bytes(b"" if suffix == "tests.theorem" else suffix.encode())
            found = audit.planted(root, label, folder / "scratch")
            self.assertEqual(len(found), 5)
            self.assertEqual(found["less tests/a/b.theorem.cache/M.oantt"], [["tests/a/b.theorem.cache/M.oantt"], ["tests/a/b.theorem.cache"]])
            self.assertEqual((own / "b.theorem").read_bytes(), b"theorem")
            # A comparison that always says "equal" has to fail this control.
            right, audit.different = audit.different, lambda a, b: []
            try:
                self.assertRaises(ValueError, audit.planted, root, label, folder / "again")
            finally:
                audit.different = right

    def test_what_a_test_gets(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "x_test.sh")
            line = 'exec env RATTLE=rattle CHECKED_LOGIC=bazel/checked LOGIC_HASHES=h tests/prover/x.sh "$TEST_TMPDIR/cache" Nat ../nat/src Rattle antt "$@"'
            file.write_text("#!/bin/sh\n" + line + "\n")
            self.assertEqual(direct.words_of(file), (dict(RATTLE="rattle", CHECKED_LOGIC="bazel/checked", LOGIC_HASHES="h"), ["Nat", "../nat/src", "Rattle", "antt"]))
            for other in (line.replace("CHECKED_LOGIC=", "OTHER="), line.replace(' "$@"', ""), line.replace("$TEST_TMPDIR/cache", "x")):
                file.write_text("#!/bin/sh\n" + other + "\n")
                self.assertRaises(ValueError, direct.words_of, file)


if __name__ == "__main__":
    unittest.main()
