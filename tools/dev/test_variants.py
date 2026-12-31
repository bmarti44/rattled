# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How variants.sh runs a step and cleans up after a program, with a stand-in for the compiler."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "rattle/tests/programs/variants.sh"


class Variants(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name).resolve()
        for name in ("out", "original", "programs"):
            (self.work / name).mkdir()

    def bash(self, command, compiler="exit 0"):
        """Runs the command after the script's own functions, with the script's options."""
        text = SCRIPT.read_text(encoding="utf-8")
        functions = [
            re.search(rf"^{name}\(\) \{{\n.*?^\}}$", text, re.MULTILINE | re.DOTALL)[0]
            for name in ("step", "note_step", "own", "note_program", "in_copy")
        ]
        stub = self.work / "rattle"
        stub.write_text(f"#!/bin/bash\necho ran >> {self.work}/ran\n{compiler}\n", encoding="utf-8")
        stub.chmod(0o755)
        names = f"work={self.work} here={self.work}/programs out={self.work}/out RATTLE={stub} standard=core program=x"
        lines = [names, "declare -a unproved=()", *functions, command]
        return subprocess.run(["bash", "-euo", "pipefail", "-c", "\n".join(lines)], capture_output=True, text=True, check=False)

    def times(self):
        return (self.work / "times").read_text(encoding="utf-8").splitlines()

    def test_a_step_ends_as_the_compiler_does(self):
        for compiler, status in (("exit 0", 0), ("echo 'error: no' >&2; exit 7", 7)):
            with self.subTest(status=status):
                ran = self.bash("step theorem 0", compiler)
                self.assertEqual(ran.returncode, status)
                self.assertEqual(ran.stderr, "error: no\n" if status else "")
                self.assertRegex(self.times()[-1], rf"\tstep=theorem\tstatus={status}\telapsed=[\d.]+\tuser=[\d.]+\tsystem=")
        self.assertEqual(len(self.times()), 2)

    def test_a_step_that_never_ran_has_failed(self):
        (self.work / "time").mkdir()  # so the file for the time can't be opened, as on a full disk
        ran = self.bash("step theorem 0 && echo passed")
        self.assertFalse((self.work / "ran").exists())
        self.assertNotEqual(ran.returncode, 0)
        self.assertNotIn("passed", ran.stdout)

    def test_a_killed_compiler_is_in_the_errors_and_not_in_the_times(self):
        ran = self.bash("step theorem 0", "kill -KILL $$")
        self.assertEqual(ran.returncode, 137)
        self.assertIn("Killed", ran.stderr)
        self.assertEqual(len(self.times()), 1)
        self.assertRegex(self.times()[0], r"\tstatus=137\telapsed=[\d.]+\t")

    def test_what_a_program_made_goes_even_if_nothing_can_be_noted(self):
        for full in (False, True):
            with self.subTest(full=full):
                name = f"program{int(full)}"
                times = self.work / name / "times"
                if full:
                    times.mkdir(parents=True)
                ran = self.bash(f'check_{name}() {{ echo large > "$out/made"; }}\nin_copy {name}')
                self.assertIn(f"{name} took ", ran.stdout)
                self.assertTrue((self.work / name / "passed").exists())
                self.assertFalse((self.work / name / "out").exists())
                if not full:
                    self.assertRegex(times.read_text(encoding="utf-8"), rf"\tprogram={name}\tstatus=0\telapsed=\d+\n")


if __name__ == "__main__":
    unittest.main()
