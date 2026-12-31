#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The rules on made-up runs, and on logs as trial 446 had them. The job starts with these, before it builds anything."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import pilot  # noqa: E402

LIMITS, KNOWN = (audit.read(audit.HERE / name) for name in ("limits.json", "from446.json"))
NOISE = (0.3, -0.4, 0.5, -0.2, 0.1, 0.4, -0.3, 0.2)
MARKS = "".join(f"rattle-time-v1 delays theorem.{name} 7\n" for name in audit.BEFORE)
CHECK = "antt-time-v1 128724 check 4 1751363 302 0 346396 315218\nantt-time-v1 128724 module 95 0 109136 116038 Rattle-delays-crate-needs.piece?5 -\n"
WHOLE = MARKS + CHECK + "rattle-time-v1 delays theorem.prove 2167521\nrattle-time-v1 delays theorem.finish 900\n"


def rows(wall=0.0, cpu=0.0, memory=0.0):
    """Eight runs with a little noise. The numbers say how much more B needs, or how much for each of its four runs."""
    found = {}
    for key, base, more in (("wall_s", 95.0, wall), ("cpu_s", 290.0, cpu), ("maxrss_kib", 5e6, memory)):
        added = iter(more if isinstance(more, tuple) else [more]*4)
        found[key] = audit.judge([base + wrong + (next(added) if arm == "B" else 0) for arm, wrong in zip(audit.ORDER, NOISE)])
    return found


class Time(unittest.TestCase):
    def claim(self, **words):
        return audit.claim(rows(**words), LIMITS, "proof_terms")

    def test_a_gain_in_both_clocks(self):
        self.assertRegex(self.claim(wall=-3, cpu=-10), r"^gain: 10\.\d+ of 290\.\d+ processor seconds before the check\. It took 3\.\d+ of 95\.\d+ s less, 3\.2%, as expected\.$")
        higher = {**LIMITS, "expected_percent": {"proof_terms": [4, 5]}}
        self.assertRegex(audit.claim(rows(wall=-3, cpu=-10), higher, "proof_terms"), r"3\.2%, less than expected\.$")
        self.assertRegex(self.claim(wall=-7, cpu=-20), r"7\.\d%, more than expected\.$")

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
        self.assertRegex(self.claim(wall=-12, cpu=-40), r"^not claimed: 1\d\.\d+ s are 12\.\d%")

    def test_pairs_have_the_right_sign(self):
        found = audit.judge([10, 7, 7.5, 10.5, 10, 7, 7, 10.1])
        self.assertEqual((found["saved"], found["A"], found["B"], found["result"]), ([3, 3.0, 3, 3.1], 10.15, 7.125, "less in B"))
        self.assertRaises(ValueError, audit.judge, [1.0]*7)
        self.assertRaises(ValueError, audit.judge, [1.0]*7 + [0.0])
        self.assertRaises(ValueError, audit.judge, [1.0]*8, "AABBAABB")

    def test_the_decision(self):
        gain, none, loss = "gain: x", "no gain shown", "loss: y"
        for claims, words in (((gain, none), "has shown its gain"), ((none, none), "stays out"), ((gain, loss), "for now, see"), ((gain, "refused: z"), "for now, see")):
            self.assertIn(words, audit.decide(dict(zip("ab", claims))))


class Stop(unittest.TestCase):
    def test_only_the_stop_itself_counts(self):
        self.assertEqual(round(audit.stopped(86, MARKS+audit.CUT, "delays")*1e6), 70)
        for code, log in (
            (-4, MARKS),  # what trial 446 saw: a panic, and nobody can say where
            (-4, MARKS+audit.CUT), (0, MARKS+audit.CUT), (86, MARKS), (1, "error: x\n"),
            (86, MARKS+audit.CUT*2), (86, MARKS+audit.CUT+"more\n"), (86, audit.CUT), (86, MARKS.replace("inputs", "other")+audit.CUT),
            (86, MARKS+CHECK+audit.CUT), (86, WHOLE+audit.CUT), (0, WHOLE), (86, MARKS+"error: y\n"+audit.CUT),
        ):
            self.assertRaises(ValueError, audit.stopped, code, log, "delays")
        self.assertRaises(ValueError, audit.stopped, 86, MARKS+audit.CUT, "another")

    def test_the_whole_step_checks_where_the_others_stop(self):
        audit.finished(0, WHOLE, "delays")
        for code, log in ((1, WHOLE), (86, MARKS+audit.CUT), (0, WHOLE+audit.CUT), (0, WHOLE.replace(CHECK, "")), (0, CHECK+WHOLE.replace(CHECK, "")),
                          (0, WHOLE.replace(CHECK, "")+CHECK), (0, WHOLE+CHECK)):
            self.assertRaises(ValueError, audit.finished, code, log, "delays")

    def test_a_step_is_repeated_with_only_another_program_and_output(self):
        for made, step in KNOWN["steps"].items():
            args, env = audit.command_of(step, "/p/rattle", "/new/step")
            changed = [i for i, (old, new) in enumerate(zip(step["args"], args)) if old != new]
            self.assertEqual((len(args), changed), (len(step["args"]), [0, step["args"].index("--output")+1]))
            self.assertEqual(env, dict(step["env"], PATH="/usr/bin:/bin", LC_ALL="C"))
            inputs = audit.inputs_of(step)
            self.assertNotIn(step["args"][changed[1]], inputs)
            self.assertTrue(any(name.endswith(made.replace(".theorem", ".contracts")) for name in inputs) and not any("=" in name for name in inputs))


class Base(unittest.TestCase):
    def test_anything_that_differs_from_446_stops_the_job(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            right = {name: KNOWN[name] for name in ("version", "build_id", "sources", "source_files", "B")}

            def told(inputs=KNOWN["inputs"], ordinary=KNOWN["ordinary"]):
                (out / "inputs").write_text("\n".join(["0"*40, *inputs]) + "\n")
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


if __name__ == "__main__":
    unittest.main()
