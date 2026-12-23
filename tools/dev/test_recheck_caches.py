#!/usr/bin/env python3
"""Whether the recheck of a verdict gets every cache that the proof left, and no others."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / "rattle"


class Caches(unittest.TestCase):
    def listed(self, program, made):
        with tempfile.TemporaryDirectory() as folder:
            for name in made:
                (Path(folder) / name).mkdir(parents=True)
            # It needs a newer bash than the one in a Mac's /bin.
            command = ["bash", RATTLE / "bootstrap/recheck/caches.sh", program]
            done = subprocess.run(command, env={**os.environ, "BIN": folder}, check=True, capture_output=True, text=True)
            return [str(Path(line).relative_to(Path(folder).resolve())) for line in done.stdout.splitlines()]

    def test_program_with_no_logic_of_the_compiler(self):
        made = [
            "bazel/checked_linux_logic",
            "library/core/core.theorem.cache",
            "tests/programs/cat/cat.typing.cache",
            "tests/programs/cat/cat.verdict.cache",
        ]
        self.assertEqual(self.listed("tests/programs/cat", made), made)

    def test_library_crates_that_are_sliced_and_not(self):
        sliced, whole = "library/core/core.typing.cache", "library/arena/arena.typing.cache"
        listed = self.listed("tests/programs/boxes", ["bazel/checked_linux_logic", sliced, whole])
        self.assertEqual(listed, ["bazel/checked_linux_logic", whole])


if __name__ == "__main__":
    unittest.main()
