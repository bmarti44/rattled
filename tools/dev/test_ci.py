#!/usr/bin/env python3
"""The scripts that only GitHub's machines run, as far as they can be tested without one."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
import measure  # noqa: E402


class Scripts(unittest.TestCase):
    def test_a_part_that_ends_before_the_next_look(self):
        with mock.patch.object(measure, "used_gib", side_effect=[3.0, 5.0, 4.0]):
            meter = measure.Meter()
            meter.start("short")
            meter.start("last")
            meter.sample()
        seen = [(part["part"], part["memory_gib"]) for part in meter.parts]
        self.assertEqual(seen, [("before the first part", 3.0), ("short", 5.0), ("last", 4.0)])

    def test_one_hash_under_any_settings_of_git(self):
        def printed(quoting):
            settings = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": quoting}
            return subprocess.run(
                [CI / "compiler-inputs"], env={**os.environ, **settings}, cwd=CI, check=True, capture_output=True
            ).stdout

        self.assertEqual(printed("true"), printed("false"))


if __name__ == "__main__":
    unittest.main()
