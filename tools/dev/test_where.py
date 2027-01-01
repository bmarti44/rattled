# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Whole-run costs, with partial records as well as complete ones."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import costs
import samples


class ScheduleTest(unittest.TestCase):
    def test_chain_does_not_charge_one_job_for_the_queue_of_another(self):
        jobs = {
            "all tests": (150, 155, []),
            "test (11)": (110, 148, []),
            "test (2)": (25, 80, []),
            "compiler": (0, 22, []),
            "compile-antt": (0, 21, []),
            "antt / needed": (1, 3, []),
            "antt / programs": (4, 23, []),
            "antt / checks (1)": (4, 24, []),
            "antt / tests (1)": (25, 88, []),
        }
        plan = costs.schedule(jobs, {"test (11)": 30})
        self.assertEqual(plan["chain"], ["antt / needed", "antt / checks (1)", "antt / tests (1)", "all tests"])
        self.assertEqual(plan["seconds"], 90)
        self.assertEqual(plan["waits"]["test (11)"], {"dependencies": 22, "gap": 88, "queued": 80})
        self.assertEqual(plan["waits"]["all tests"]["gap"], 2)
        self.assertEqual(costs.schedule({}, {}), {})
        del jobs["all tests"], jobs["antt / tests (1)"]
        self.assertEqual(costs.schedule(jobs, {})["chain"], ["compiler", "test (2)"])

    def test_repeats_have_the_same_kind_and_target(self):
        def command(n, seconds):
            it = costs.Command("step", 0, 1, 4, 3)
            it.items = [("file", "RattleContracts", n, seconds), ("file", "TestRunner", 10, 100)]
            return [it]

        jobs = {
            "test (1)": command(2, 10),
            "test (2)": command(1, 20),
            "arm64 (aarch64-linux, plain loads)": command(1, 20),
            "arm64 (aarch64-macos, plain loads)": command(1, 20),
            "macos-std": command(1, 20),
        }
        [row] = costs.repeated(jobs)
        self.assertEqual((row["target"], row["made"]), ("x86", 3))
        self.assertAlmostEqual(row["extra"], 20)


class SampleTest(unittest.TestCase):
    def test_leaf_and_nearest_distinct_caller_including_last_at_eof(self):
        stream = """      rattle  41  111.500000:
            7f2 antt_judge::go
            7f2 antt_judge::go
            7a1 core::check
            7bb main

      test argument  24  112.250000:  0000 [unknown]
"""
        self.assertEqual(
            list(samples.stacks(stream.splitlines())),
            [
                (111.5, 41, "rattle", "antt_judge::go", "core::check"),
                (112.25, 24, "other", "[unknown]", ""),
            ],
        )
        self.assertEqual(samples.symbol("a::read::h0123456789abcdef"), "a::read")
        for name in ("0x123456789", "/tmp/private", "abc12345"):
            self.assertEqual(samples.symbol(name), "[unknown]")

    def test_fallback_on_a_machine_without_perf(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "stat").write_text("cpu 1 2 3 4 5 6 7 8 0 0\nprocesses 25\n")
            (root / "vmstat").write_text("pgfault 3\npgmajfault 2\n")
            (root / "pressure").mkdir()
            (root / "pressure/memory").write_text("some avg10=0 total=2500000\n")
            self.assertEqual(samples.counts(root), {"pgfault": 3, "pgmajfault": 2, "memory_some": 2.5, "processes": 25})
            self.assertEqual(samples.cpu(root), (19, 4, 5, 8, 3))
            (root / "5/task/5").mkdir(parents=True)
            (root / "5/task/5/wchan").write_text("futex_wait_queue")
            (root / "5/stat").write_text("5 (rattle) S " + "0 " * 10 + "12 1 " + "0 " * 6 + "123")
            self.assertEqual(samples.ticks(root), {(5, 123): ("rattle", 13)})
            (root / "stop").touch()
            with (
                mock.patch.object(samples.shutil, "which", return_value=None),
                mock.patch.object(samples, "ticks", side_effect=[{}, samples.ticks(root)]),
                mock.patch.object(samples.time, "sleep"),
            ):
                samples.watch(root / "stop", root / "out", root)
            kept = json.loads(gzip.decompress((root / "out").read_bytes()))
        self.assertEqual(kept["status"], "perf missing")
        self.assertEqual(kept["waits"], {"futex": 1})
        self.assertEqual(kept["rows"][0][1:], [5, "rattle", 1, 0, 13])
        self.assertEqual(kept["symbols"][1], "[unknown]")
