#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The verdict on made-up runs. The job starts with these, before it builds anything."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import pilot  # noqa: E402

LIMITS, KNOWN = (audit.read(audit.HERE / name) for name in ("limits.json", "known.json"))
NOISE = (0.3, -0.4, 0.5, -0.2, 0.1, 0.4, -0.3, 0.2)
SMALL = {name: {"peak_mib": 1000.0, "peak_mib_in_441": [1000.0]} for name in ("proof_terms", "simplify")}


def rows(wall=0.0, cpu=0.0, memory=0.0, noise=1.0):
    """Eight runs with a little noise. The numbers say how much more B needs, or how much for each of its four runs."""
    found = {}
    for key, base, more in (("wall_s", 95.0, wall), ("cpu_s", 290.0, cpu), ("maxrss_kib", 5e6, memory)):
        added = iter(more if isinstance(more, tuple) else [more]*4)
        found[key] = audit.judge([base + noise*wrong + (next(added) if arm == "B" else 0) for arm, wrong in zip(audit.ORDER, NOISE)])
    return found


class Time(unittest.TestCase):
    def claim(self, **words):
        return audit.claim(rows(**words), LIMITS, "proof_terms")

    def test_a_gain_in_both_clocks(self):
        self.assertRegex(self.claim(wall=-3, cpu=-10), r"^gain: 10\.\d+ of 290\.\d+ processor seconds before the check\. It took 3\.\d+ of 95\.\d+ s less, as expected\.$")

    def test_elapsed_time_that_is_not_resolved_is_no_shorter_run(self):
        self.assertRegex(self.claim(wall=(-4, -0.5, -4, -0.5), cpu=-10), r"^gain: .* In elapsed time that is not resolved .*no shorter run\.$")

    def test_no_gain(self):
        for words in (
            dict(),
            dict(wall=-3),  # processor time unchanged
            dict(wall=-3, cpu=(-10, -10, 3, -10)),  # one pair disagrees
            dict(wall=-3, cpu=(-20, -1, -20, -1)),  # all agree, but they are too far apart
            dict(wall=(5, -9, 5, -9), cpu=-10),  # with A first it took longer
            dict(wall=(-9, 5, -9, 5), cpu=-10),  # with B first it did
            dict(wall=-0.1, cpu=-0.4),
        ):
            self.assertEqual(self.claim(**words), "no gain shown", words)

    def test_a_loss_in_either_clock(self):
        for words in (dict(wall=3), dict(cpu=10), dict(wall=3, cpu=-10), dict(wall=-3, cpu=10)):
            self.assertEqual(self.claim(**words), "loss: it takes longer with the patch", words)

    def test_memory_and_too_large_a_gain(self):
        self.assertRegex(self.claim(wall=-3, cpu=-10, memory=3e5), "^refused: ")
        self.assertRegex(self.claim(wall=-3, cpu=-10, memory=2e5), "^gain: ")
        self.assertRegex(self.claim(wall=-12, cpu=-40), r"^not claimed: 1\d\.\d+ s is more than")

    def test_pairs_have_the_right_sign(self):
        found = audit.judge([10, 7, 7.5, 10.5, 10, 7, 7, 10.1])
        self.assertEqual((found["saved"], found["A"], found["B"], found["result"]), ([3, 3.0, 3, 3.1], 10.15, 7.125, "less in B"))
        self.assertRaises(ValueError, audit.judge, [1.0]*7)
        self.assertRaises(ValueError, audit.judge, [1.0]*7 + [0.0])
        self.assertRaises(ValueError, audit.judge, [1.0]*8, "AABBAABB")

    def test_the_decision(self):
        gain, none, loss = "gain: x", "no gain shown", "loss: y"
        for claims, words in (((gain, none), "has shown its gain"), ((none, none), "stays out"), ((gain, loss), "for now, see"), ((gain, "refused: z"), "for now, see")):
            self.assertIn(words, audit.decide(dict(zip("ab", claims)), SMALL, LIMITS))
        larger = copy.deepcopy(SMALL)
        larger["simplify"]["peak_mib"] = 1051.0
        self.assertIn("whole step of simplify needed", audit.decide(dict(a=gain), larger, LIMITS))


class Files(unittest.TestCase):
    def test_each_file_of_the_list_counts(self):
        every = KNOWN["every"]
        self.assertGreater(len(every), 600)
        for crate in ("compiler/proving/proof-terms/proof_terms", "compiler/resolve/resolve", "compiler/types/types", "tests/prover/tactics/tactics",
                      "compiler/backend/codegen/optimizing/passes/simplify/simplify"):
            self.assertLessEqual({f"{crate}.{end}" for end in ("contracts", "contracts.below", "contracts.layouts", "contracts.records", "contracts.cache",
                                                               "theorem", "theorem.cache", "tests.theorem", "typing", "typing.cache")}, set(every))
        self.assertEqual(audit.against(every, every)["different"], [])
        name = "compiler/types/types.theorem"
        self.assertEqual(audit.against({**every, name: "0"}, every)["different"], [name])
        self.assertEqual(audit.against({k: v for k, v in every.items() if k != name}, every)["different"], [name])
        more = {**every, "library/core/core.theorem": "1", "library/core/core.theorem.cache": "2", "library/core/core.typing": "3"}
        found = audit.against(more, every)
        self.assertEqual((len(found["new"]), found["different"], found["unknown"]), (3, [], []))
        self.assertEqual(audit.against({**every, "compiler/new/new.contracts": "1"}, every)["unknown"], ["compiler/new/new.contracts"])

    def test_a_folder_is_one_hash_of_names_and_contents(self):
        files = {"a/x.theorem": "1", "a/x.theorem.cache/p.oantt": "2", "a/x.theorem.cache/q/r.oantt": "3", "bazel/l_logic/b.oantt": "4"}
        groups = audit.grouped(files)
        self.assertEqual(set(groups), {"a/x.theorem", "a/x.theorem.cache", "bazel/l_logic"})
        for other in ({"a/x.theorem.cache/p.oantt": "5"}, {"a/x.theorem.cache/new": "2"}):
            self.assertEqual(audit.different(groups, audit.grouped({**files, **other})), ["a/x.theorem.cache"])
        self.assertEqual([audit.step_of(name) for name in ("a/x.theorem.cache", "a/x.tests.theorem", "a/x.contracts.below", "a/x.typing", "a/x.rti")],
                         ["a/x.theorem", "a/x.tests.theorem", "a/x.contracts", "a/x.typing", None])

    def test_a_step_is_repeated_with_only_another_program_and_output(self):
        made, bin_dir = "compiler/types/types.theorem", "bazel-out/k8/bin/"
        row = dict(args=[bin_dir+"rattle", "theorem", "--output", bin_dir+made, "--contracts", bin_dir+"compiler/types/types.contracts"],
                   env=dict(GLIBC_TUNABLES="x=1", RATTLED_PROOF_TIMES="1"), processes=["1.2"])
        args, env = audit.command_of({made: row}, made, "/p/rattle", "/new/step")
        self.assertEqual(args, ["/p/rattle", "theorem", "--output", "/new/step", *row["args"][4:]])
        self.assertEqual(env, dict(row["env"], PATH="/usr/bin:/bin", LC_ALL="C"))
        for wrong in (dict(env={}), dict(processes=["1.2", "3.4"]), dict(args=[*row["args"], "--records", bin_dir+made+".more"])):
            self.assertRaises(ValueError, audit.command_of, {made: {**row, **wrong}}, made, "p", "o")
        self.assertRaises(ValueError, audit.command_of, {}, made, "p", "o")


class Base(unittest.TestCase):
    def test_anything_that_differs_from_441_stops_the_job(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            right = {name: KNOWN[name] for name in ("version", "build_id", "sources", "source_files", "compiler")}

            def told(inputs=KNOWN["inputs"], ordinary=KNOWN["ordinary"]):
                (out / "inputs").write_text("\n".join(["this commit", *inputs]).replace("this commit", "0"*40) + "\n")
                (out / "ordinary.sha256").write_text("\n".join(ordinary) + "\n")

            told()
            pilot.same_base(out, right)
            for name in right:
                self.assertRaisesRegex(ValueError, name, pilot.same_base, out, {**right, name: "other"})
            for at in range(len(KNOWN["inputs"])):
                told(inputs=[*KNOWN["inputs"][:at], "other", *KNOWN["inputs"][at+1:]])
                self.assertRaisesRegex(ValueError, "inputs", pilot.same_base, out, right)
            for at in range(len(KNOWN["ordinary"])):
                told(ordinary=[*KNOWN["ordinary"][:at], "0  other", *KNOWN["ordinary"][at+1:]])
                self.assertRaisesRegex(ValueError, "ordinary", pilot.same_base, out, right)

    def test_a_compiler_that_stops_early_makes_no_file_to_compare(self):
        trial = pilot.Trial.__new__(pilot.Trial)
        for arm, purpose in (("cutA", "files"), ("cutB", "files"), ("A", "time"), ("B", "time"), ("K", "time"), ("other", "files")):
            self.assertRaisesRegex(ValueError, "isn't for", trial.program, arm, purpose)

    def test_the_refusal_is_the_known_one(self):
        self.assertIn(f"129 | {pilot.INVALID}\n", KNOWN["refusal"])
        self.assertEqual(KNOWN["refusal"].count("error:"), 1)


if __name__ == "__main__":
    unittest.main()
