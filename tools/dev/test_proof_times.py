# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The timing summary keeps compiler, module and declaration times apart."""

import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import proof_times


class Timings(unittest.TestCase):
    def test_reused_pid_is_not_a_key_and_attempts_can_overlap(self):
        out, bad = proof_times.report(
            [
                "INFO some other message",
                "job 2026-12-01T00:00:00Z rattle-time-v1 2 core theorem.prove 5000000\n",
                "rattle-time-v1 std theorem.prove 6000000",
                "rattle-time-v1 std theorem.typed 2200000",
                "antt-time-v1 2 check 4 4000000 10 1 6000000 5000000",
                "antt-time-v1 2 check 2 1000000 5 2 1000000 200000",
                "antt-time-v1 2 module 10 1 6000000 5000000 Cases -",
                "antt-time-v1 2 declaration 1 0 800000 1900000 Cases a?b",
            ]
        )
        self.assertEqual(bad, 0)
        self.assertEqual(out[2].split(), ["11.000", "2", "6.000", "theorem.prove", "std"])
        self.assertEqual(out[3].split(), ["2.200", "1", "2.200", "theorem.typed", "std"])
        summary = "\n".join(out)
        self.assertIn("2 times in 5.000 s", summary)
        self.assertIn("15 declarations reported, 3 reused", summary)
        self.assertIn("Elaboration 7.000 s, kernel 5.200 s", summary)
        self.assertIn("1/10  Cases", summary)
        self.assertEqual(out[-1].split(), ["2.700", "0.800", "1.900", "0/1", "Cases", "/", "a?b"])

    def test_largest_individual_intervals_across_attempts(self):
        rows = (f"antt-time-v1 4 module 2 0 0 {n * 1000000} m{n} -" for n in range(20))
        out, bad = proof_times.report(rows)
        self.assertEqual(bad, 0)
        self.assertEqual([line.split()[-1] for line in out[2:]], [f"m{i}" for i in range(19, 9, -1)])

    def test_non_text_in_a_diagnostic(self):
        ran = subprocess.run(
            [sys.executable, "-X", "utf8", proof_times.__file__],
            input=b"\xff\n[step] rattle-time-v1 core theorem.assemble 1234567\n",
            capture_output=True,
            check=True,
        )
        self.assertIn(b"1.235  theorem.assemble  core", ran.stdout)
        self.assertEqual(ran.stderr, b"")

    def test_corrupt_or_empty_log(self):
        for ending in ("", "\n", "\t", "\r\n"):
            self.assertEqual(proof_times.report(["rattle-time-v1" + ending, "antt-time-v1", "antt-time-v10 2"]), ([], 2))
        out, bad = proof_times.report(["rattle-time-v1 3 crate theorem.prove -1", "antt-time-v1 2 check 1", "info"])
        self.assertEqual((out, bad), ([], 2))
        self.assertIn("No proof timings", proof_times.main([]))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(proof_times.main(["rattle-time-v1 7 core theorem.mir 0", "antt-time-v1 7 declaration 1"]), 1)
        self.assertIn("incomplete", err.getvalue())

    def test_tied_times_compare_numeric_counts(self):
        rows = [f"antt-time-v1 7 module 15 {n} 1 2 m{n} -" for n in (9, 10, 1)]
        out, bad = proof_times.report(rows)
        self.assertEqual(bad, 0)
        self.assertEqual([line.split()[-2] for line in out[2:]], ["10/15", "9/15", "1/15"])
