#!/usr/bin/env python3
"""Tests of the tools and scripts here that have no cases of their own. devloop.sh runs them. They need no antt."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ANTT = Path(__file__).resolve().parents[1]


class Tools(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()

    def write(self, name, text="", mode=0o644):
        file = self.at / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(mode)
        return file

    def run_tool(self, tool, *arguments, **variables):
        """Runs the tool in the test's own folder, and gives its exit status and what it printed."""
        by = "bash" if tool.endswith(".sh") else sys.executable
        command = [by, ANTT / tool, *arguments]
        done = subprocess.run(
            command, cwd=self.at, env=os.environ | variables, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        return done.returncode, done.stdout

    def test_a_copy_does_not_delete_its_source(self):
        for copy in ("libraries/lib", "libraries", "libraries/lib/copy"):
            with self.subTest(copy):
                file = self.write("libraries/lib/Lib.antt")
                status, said = self.run_tool("tools/call-twins/tree.py", file.parent, copy)
                self.assertEqual((status, file.exists()), (1, True), said)


if __name__ == "__main__":
    unittest.main()
