# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Whole-run costs, with partial records as well as complete ones."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import costs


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
