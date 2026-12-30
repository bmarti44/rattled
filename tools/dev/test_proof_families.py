# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read groups of declarations in opt-in proof logs."""

import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import proof_families as times


def block(crate="simplify"):
    return [
        f"[job] proof-family-v1 123 begin {crate} 4 1 3000000 2000000",
        "proof-family-v1 123 needs.lemma 1 0 0 2000000 0 2000000 0 1 0 2 0 0 0 0 0 0",
        "unrelated message",
        "2026-12-01 proof-family-v1 123 answers 3 1 3000000 0 5000 2000000 11000000 7 8 9 0 10000000 0 0 1000000 0",
        "proof-family-v1 123 end",
    ]


class Families(unittest.TestCase):
    def read(self, lines, selected=None, steps=False):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            times.report(lines, selected, steps)
        return out.getvalue()

    def test_rank_and_select_without_merging_sandboxes(self):
        log = block() + block("another") + block()
        out = self.read(log, ["simplify"])
        self.assertEqual(out.count("simplify    4 declarations    1 reused    5.000 worker seconds"), 2)
        self.assertNotIn("another", out)
        self.assertIn("Worker times overlap", out)
        self.assertEqual(out.splitlines()[2].split(), ["answers", "3", "1", "60.00%", "3.000", "3.000", "0.000", "0.005", "2.000"])
        self.assertIn("needs.lemma", out.splitlines()[3])
        self.assertEqual(len(list(times.blocks(log))), 3)
        with self.assertRaises(ValueError):
            self.read(log, ["missing"])

    def test_steps_in_worker_order(self):
        rows = self.read(block(), steps=True).splitlines()
        self.assertEqual(rows[2].split()[:3], ["answers", "9", "11.000"])
        self.assertEqual(rows[2].split()[-6:], ["0.000", "10.000", "0.000", "0.000", "1.000", "0.000"])
        self.assertEqual(rows[3].split()[:2], ["needs.lemma", "2"])

    def test_marker_as_a_declaration_name(self):
        log = block("antt-time-v1")
        log.insert(2, "[job] antt-time-v1 123 declaration 1 0 0 1 module proof-family-v1")
        log.insert(3, "rattle-time-v1 proof-family-v1 theorem.prove 45")
        self.assertEqual(list(times.blocks(log)), list(times.blocks(block("antt-time-v1"))))

    def test_total_sums_work_but_keeps_the_slowest_single_declaration(self):
        log = block() + block("another") + block()
        ((name, total, groups),) = times.together(times.blocks(log))
        self.assertEqual(name, "3 reports")
        self.assertEqual(total, (12, 3, 9000000, 6000000))
        self.assertEqual(groups["answers"][4:7], [15000, 2000000, 33000000])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            times.report(log, ["simplify"], steps=False, combine=True)
        self.assertIn("2 reports    8 declarations    2 reused    10.000 worker seconds", out.getvalue())

    def test_zero_worker_time(self):
        log = [
            "proof-family-v1 1 begin c 7 7 0 0",
            "proof-family-v1 1 unused 7 7" + " 0" * 14,
            "proof-family-v1 1 end",
        ]
        self.assertIn("0.00%", self.read(log))
        log[1] = "proof-family-v1 1 unused 7 7" + " 0" * 7 + " 1" + " 0" * 6
        with self.assertRaisesRegex(ValueError, "inconsistent metrics at line 2"):
            self.read(log)

    def test_printed_label_and_bad_counter_location(self):
        label = "a" * 160
        self.assertEqual(self.read(block(label) * 2, [label]).count(label), 2)
        log = block()
        log[3] = log[3].replace(" 7 ", " broken ")
        with self.assertRaisesRegex(ValueError, "at line 4"):
            self.read(log)

    def test_corrupt_rows_and_unfinished_checks(self):
        start, a, _, b, end = block()
        invalid = [
            [],
            [a],
            [start, end],
            [start, a, b],
            [start, a, start, b, end],
            [start, a, a, b, end],
            [start, a, b, end.replace("123", "4")],
            [start, a, b, end + " 0"],
            [start.replace("4 1", "4 2"), a, b, end],
            [start, a.replace("1 0 0", "1 2 0"), b, end],
            [start, a, b.replace("5000", "9000000"), end],
            [start, a, b.replace("11000000", "11000001"), end],
            [start, a, b.replace(" 7 ", " -1 "), end],
            [start, a, b.replace(" 7 ", f" {2**64} "), end],
            [start, a, b.replace(" 7 ", " x "), end],
            [start, a, b.replace("answers", "a" * 161), end],
            ["proof-family-v1"],
        ]
        for log in invalid:
            with self.subTest(log=log), self.assertRaises(ValueError):
                self.read(log)

    def test_cli(self):
        command = [sys.executable, times.__file__, "--crate", "simplify"]
        text = b"\xff\n" + "\n".join(block()).encode()
        ok = subprocess.run(command, input=text, capture_output=True, check=True)
        self.assertIn(b"needs.lemma", ok.stdout)
        self.assertEqual(ok.stderr, b"")
        bad = subprocess.run(command, input=text.rsplit(b"\n", 1)[0], capture_output=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b"truncated", bad.stderr)


if __name__ == "__main__":
    unittest.main()
