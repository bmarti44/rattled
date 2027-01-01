#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Tests of what sizes.py reads and says."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sizes  # noqa: E402

LABEL = sizes.LABELS["resolve"]
BLOCK = f"""INFO: From Checking the theorem of {LABEL}:
antt-time-v1 7 check 4 9000000 20 0 1 2
proof-family-v1 7 begin resolve 1 0 0 42
proof-family-v1 7 gathered 41 0 1000000 8000000 9 9 300 5000 0 0 0 0 0 0 0 0
proof-family-v1 7 src 3 0 2000000 4000000 9 9 70 900 0 0 0 0 0 0 0 0
proof-family-v1 7 end
"""
OTHER = "INFO: From Checking the typing of //compiler/resolve:resolve:\nantt-time-v1 8 check 4 1 2 0 1 2\n"


def run(seconds, parts, steps, peak=9000, gathered=80.0):
    return dict(command_s=seconds, check_s=seconds - 50, processor_s=4 * seconds, gathered=dict(kernel_steps=steps), parts=parts,
                gathered_over_others=gathered / 400, peak_mib=peak, steps=9 * steps)


def good():
    """An index of 4 M steps, and 30 M for all look-ups: each size is faster than the one before."""
    runs = {"A1": run(400, 28, 142_000_000), "A2": run(402, 28, 142_000_000), "B1": run(390, 14, 86_000_000, gathered=50),
            "B2": run(391, 14, 86_000_000, gathered=51), "C1": run(385, 7, 58_000_000, gathered=30), "C2": run(384, 7, 58_000_000, gathered=31)}
    names = {"theorem": "0", "typing": "0", "Rattle-resolve-crate-gathered.piece'100001.oantt": "0"}
    return runs, {tag: dict(names, **{"Rattle-resolve-crate-gathered.piece'100001.oantt": tag[0], "theorem": tag[0]}) for tag in runs}


class Reading(unittest.TestCase):
    def test_reads_only_the_theorem_step(self):
        block = sizes.own_block("INFO: x\n" + OTHER + BLOCK + OTHER, LABEL)
        rows = sizes.families(block, "resolve")
        self.assertEqual((rows["gathered"]["kernel_s"], rows["gathered"]["kernel_steps"], rows["src"]["elab_steps"]), (8.0, 5000, 70))
        self.assertEqual(block.count(" check "), 1)

    def test_wants_one_step(self):
        for log in (OTHER, BLOCK + BLOCK):
            with self.assertRaises(ValueError):
                sizes.own_block(log, LABEL)

    def test_counts_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "Rattle-resolve-crate-gathered.oantt")
            with self.assertRaises(ValueError):
                sizes.count_parts(Path(folder), "resolve")
            file.write_bytes(b"".join(b"--@ passes pub item part-%d Rattle-x\n--@ passes pub item other Rattle-x\n" % n for n in range(12)))
            self.assertEqual(sizes.count_parts(Path(folder), "resolve"), 12)
            file.write_bytes(b"--@ passes pub item part-0 R\n--@ passes pub item part-2 R\n")
            with self.assertRaises(ValueError):
                sizes.count_parts(Path(folder), "resolve")

    def test_refuses_a_second_theorem(self):
        def step(name, at):
            return [dict(name="Checking the theorem of " + name, cat="action processing", ts=at, dur=10, pid=1, tid=1),
                    dict(name="subprocess.run", ph="X", ts=at + 1, dur=8_000_000 / 1e6, pid=1, tid=1)]
        self.assertAlmostEqual(sizes.theorem_times(step(LABEL + ".tests", 0) + step(LABEL, 20), LABEL), 8e-6)
        for trace in (step(LABEL, 0) + step("//a:b", 20), step("//a:b", 0), step(LABEL, 0)[:1]):
            with self.assertRaises(ValueError):
                sizes.theorem_times(trace, LABEL)


class Saying(unittest.TestCase):
    def test_takes_the_fastest_size(self):
        found = sizes.report(*good(), {})
        self.assertEqual((found["problems"], found["taken_by_the_clock"]), ([], "C"))
        self.assertEqual((found["parts"]["an_index"], found["parts"]["all_look_ups_and_the_rest"]), (4_000_000, 30_000_000))
        self.assertTrue(found["parts"]["one_line_fits"])

    def test_takes_no_size_within_the_noise(self):
        runs, written = good()
        for tag, seconds in dict(A1=400, A2=390, B1=395, B2=389, C1=392, C2=388).items():
            runs[tag]["command_s"] = seconds
        self.assertEqual(sizes.report(runs, written, {})["taken_by_the_clock"], "A")

    def test_takes_no_size_that_needs_more_memory_or_too_many_steps(self):
        runs, written = good()
        for tag in ("C1", "C2"):
            runs[tag]["peak_mib"] = 9500
        self.assertEqual(sizes.report(runs, written, {})["taken_by_the_clock"], "B")
        runs, written = good()
        for tag in runs:
            runs[tag]["gathered"]["kernel_steps"] *= 4
        self.assertEqual(sizes.report(runs, written, {})["allowed"], ["A", "B"])

    def test_names_what_must_not_differ(self):
        for tag, name in (("B1", "typing"), ("C2", "theorem"), ("A2", "Rattle-resolve-src.oantt"), ("B2", "Rattle-resolve-crate-gathering.oantt")):
            runs, written = good()
            written[tag][name] = "x"
            self.assertTrue(sizes.report(runs, written, {})["problems"], (tag, name))
        runs, written = good()
        for tag in ("B1", "B2"):
            written[tag] = copy.copy(written["A1"])
        self.assertIn("B changed no module of `gathered`", sizes.report(runs, written, {})["problems"])

    def test_lets_only_a_head_differ_that_names_a_part(self):
        with tempfile.TemporaryDirectory() as folder:
            (a, b), name = (Path(folder, it) for it in "ab"), "Rattle-resolve-crate-items.oantt"
            use, other = b"--@ import Rattle-resolve-crate-gathered - -\n", b"--@ import Rattle-resolve-crate-code - -\n"
            for root in (a, b):
                root.mkdir()
            for left, right, fine in ((use + b"--@ seal 1\nx", use + b"--@ seal 2\nx", True), (use + b"--@ seal 1\nx", use + b"--@ seal 2\ny", False),
                                      (other + b"--@ seal 1\nx", other + b"--@ seal 2\nx", False)):
                (a / name).write_bytes(left)
                (b / name).write_bytes(right)
                told = sizes.heads(a, b, "resolve", [name, "theorem", "typing"])
                self.assertEqual(list(told), [name])
                self.assertEqual(told[name]["keys"], ["seal"])
                runs, written = good()
                for tag in ("B1", "B2"):
                    written[tag][name] = "x"
                self.assertEqual(sizes.report(runs, written, {"B": told})["problems"] == [], fine)

    def test_names_what_is_missing(self):
        runs, written = good()
        del runs["A2"]
        self.assertEqual(sizes.report(runs, written, {})["problems"], ["A2 is missing"])


if __name__ == "__main__":
    unittest.main()
