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

LIMITS = audit.read(audit.HERE / "limits.json")
CRATE = "proof_terms"
BASE = dict(generation_s=86.0, generation_cpu_s=250.0, check_s=330.0, peak_mib=10000.0)
NOISE = {"A1": 0.0, "B1": 0.3, "B2": -0.4, "A2": 0.6}


def runs(noise=1, **added):
    """Four runs with a little noise. `added` says how much more B has of each thing, once or as a pair for B1 and B2."""
    found = {}
    for tag in audit.ORDER:
        row = {}
        for key, value in BASE.items():
            more = added.get(key, 0)
            more = more if isinstance(more, tuple) else (more, more)
            row[key] = value + noise*NOISE[tag] + (more[int(tag[1])-1] if tag[0] == "B" else 0)
        row["command_s"] = row["generation_s"] + row["check_s"] + 2
        row.update(kernels_s=980.0, cpu_lower_s=1480.0, declarations=262916)
        found[tag] = dict(targets={target: dict(row) for target in audit.TARGETS}, build=dict(wall_s=800.0, cpu_s=2900.0))
    return found


class Verdict(unittest.TestCase):
    def claim(self, crate=CRATE, limits=LIMITS, **words):
        return audit.compare(runs(**words), limits)["claims"][crate]

    def test_a_gain_names_the_whole_command(self):
        said = self.claim(generation_s=-8, generation_cpu_s=-25)
        self.assertRegex(said, r"^gain, as expected: 9\.\d% of generation and setup, 8\.\d+ s\. The whole command took \d+\.\d+ s less")

    def test_a_longer_check_that_makes_the_command_slower_is_a_loss(self):
        # The reviewer's: the check takes 40 s longer in both pairs, and the command about 32.
        said = self.claim(generation_s=-8.65, generation_cpu_s=-25, check_s=40)
        self.assertEqual(said, "loss: the whole command takes longer with the patch")

    def test_an_unresolved_command_leaves_only_generation(self):
        for check in ((9, 8), (20, -3), (7.5, 8.5)):
            said = self.claim(generation_s=-8, generation_cpu_s=-25, check_s=check)
            self.assertRegex(said, r"^gain, as expected: .*The whole command is not resolved .*no shorter run\.", check)

    def test_each_gain_names_the_check_as_its_control(self):
        gain = dict(generation_s=-8, generation_cpu_s=-25)
        for check in (0, (20, -3)):
            self.assertRegex(self.claim(check_s=check, **gain), r"The AnTT check had the same input and is not resolved \(.* s less\)\.$", check)
        # The reviewer's two: a machine that is slower in A1 and A2, and a check that takes as much longer as generation takes less.
        slow = runs()
        for tag in ("A1", "A2"):
            for row in slow[tag]["targets"].values():
                row.update({key: 1.02*row[key] for key in ("generation_s", "generation_cpu_s", "check_s", "command_s")})
        for said in (audit.compare(slow, LIMITS)["claims"][CRATE], self.claim(check_s=8, **gain)):
            self.assertRegex(said, r"^gain, .*check had the same input and also differs in both pairs \(.*a part of this can be the machine\.$")

    def test_longer_generation_is_a_loss_even_if_the_command_is_shorter(self):
        for words in (dict(generation_s=6, generation_cpu_s=20), dict(generation_s=-6, generation_cpu_s=20), dict(generation_s=6)):
            self.assertEqual(self.claim(check_s=-60, **words), "loss: generation and setup takes longer with the patch")

    def test_both_clocks_and_both_pairs_have_to_show_it(self):
        for words in (
            dict(generation_s=-8),  # processor time unchanged
            dict(generation_cpu_s=-25),  # wall time unchanged
            dict(generation_s=(-8, 3), generation_cpu_s=(-25, 9)),  # the pairs disagree
            dict(generation_s=(-9, -1), generation_cpu_s=-25),  # B1 and B2 differ by more than the smaller pair
            dict(),
        ):
            self.assertEqual(self.claim(**words), "no gain shown", words)
        self.assertEqual(self.claim(generation_s=-2, generation_cpu_s=-9, noise=4), "no gain shown")

    def test_memory_counts_what_lies_in_swap(self):
        gain = dict(generation_s=-8, generation_cpu_s=-25)
        self.assertRegex(self.claim(peak_mib=600, **gain), r"^refused: .* over 5% higher in both pairs$")
        self.assertRegex(self.claim(peak_mib=(600, 400), **gain), r"^gain")
        self.assertRegex(self.claim(peak_mib=450, **gain), r"^gain")

    def test_a_gain_beyond_the_estimate_needs_an_explanation(self):
        self.assertRegex(self.claim(generation_s=-24, generation_cpu_s=-60), r"^not claimed: 2[78]\.\d% is more than")
        self.assertRegex(self.claim(generation_s=-19, generation_cpu_s=-50), r"^gain, more than expected: 22\.\d%")
        self.assertRegex(self.claim(generation_s=-5, generation_cpu_s=-12), r"^gain, less than expected: 6\.\d%")
        self.assertRegex(self.claim("resolve", generation_s=-5, generation_cpu_s=-12), r"^gain, as expected: 6\.\d%")

    def test_no_claim_about_the_rest(self):
        claims = audit.compare(runs(generation_s=-8, generation_cpu_s=-25), LIMITS)["claims"]
        self.assertEqual(set(claims), {"proof_terms", "resolve", "simplify and the small crates"})
        self.assertRegex(claims["simplify and the small crates"], "^nothing about time")

    def test_three_runs_give_differences_and_no_claim(self):
        some = runs(generation_s=-8, generation_cpu_s=-25)
        del some["A2"]
        result = audit.compare(some, LIMITS)
        self.assertEqual(result["claims"], {})
        self.assertEqual(result["differences"][CRATE]["generation_s"], {"A1_minus_B1": 7.7, "B1_minus_B2": 0.7, "result": "incomplete"})

    def test_different_work_is_refused(self):
        other = runs()
        other["B2"]["targets"][audit.TARGETS[1]]["declarations"] += 1
        self.assertRaises(ValueError, audit.compare, other, LIMITS)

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

    def test_a_faulty_compiler_needs_more_than_missing_files(self):
        good = {"a": "1", "b": "2"}
        self.assertEqual(audit.noticed(good, {}, "ERROR: a download failed\n"), dict(changed=[], missing=2, more=0, refused=[]))
        self.assertEqual(audit.noticed(good, {"a": "1", "b": "3", "c": "4"}, ""), dict(changed=["b"], missing=0, more=1, refused=[]))
        line = ("ERROR: /home/x/tests/a/BUILD.bazel:7:15: Checking the theorem of //tests/a:b failed: (Exit 1): rattle failed: "
                "error executing RattleTheorem command (from rule) bazel-out/rattle\n")
        self.assertEqual(audit.noticed(good, {"a": "1"}, line)["refused"], ["//tests/a:b"])


if __name__ == "__main__":
    unittest.main()
