# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""limits.py with programs that are made up: it passes equal ones and sees each planted difference."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Two modules, whose dearest tasks take 30 and 70 steps. `{change}` may change what is said.
PROGRAM = """#!{python}
# {name}
import json, sys
args = sys.argv[1:]
limit = int(args[args.index("--step-limit") + 1]) if "--step-limit" in args else 50000
tasks = {{"A": 30, "B": 70}}
modules = [dict(name=name, verdict="accepted" if steps <= limit else "step-limit", steps=dict(largest_task=dict(elaboration=steps, kernel=1)))
           for name, steps in tasks.items()]
whole = all(it["verdict"] == "accepted" for it in modules)
status = 0 if whole else 3
found = dict(antt=dict(version="0", kernel_build="{name}"), seconds={seconds}, limits=dict(steps=limit), exit_status=status,
             verdict="accepted" if whole else "step-limit", modules=modules)
{change}
print(json.dumps(found))
sys.exit(status)
"""


class Limits(unittest.TestCase):
    def run_with(self, change="", arm="join", asked="project:70:9", name=None):
        with tempfile.TemporaryDirectory() as folder:
            programs = Path(folder, "programs")
            programs.mkdir()
            for k, it in enumerate(("main", "engine", "join")):
                text = PROGRAM.format(
                    python=sys.executable, name=name or it, seconds=1 if name else k, change=change if it == arm else ""
                )
                (programs / it).write_text(text)
                (programs / it).chmod(0o755)
            command = [sys.executable, "-IB", HERE / "limits.py", programs, folder, asked]
            done = subprocess.run(command, capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

    def refused(self, words, *args, **kwargs):
        status, said = self.run_with(*args, **kwargs)
        self.assertEqual(status, 1, said)
        self.assertIn(words, said)

    def test_equal_programs_pass(self):
        status, said = self.run_with()
        self.assertEqual(status, 0, said)
        self.assertIn("project: 2 pairs of limits from 70 down to 30, the three programs say the same", said)

    def test_a_limit_that_is_one_step_off_is_seen(self):
        for arm in ("main", "engine", "join"):
            for at in (29, 69):
                change = f"if limit == {at}: modules[{at // 69}]['verdict'] = 'accepted'"
                self.refused(f"project at {at}: ", change, arm)

    def test_other_words_are_seen(self):
        self.refused("join differs from main in ['words']", "if limit == 69: found['words'] = 'other'")
        self.refused("engine differs from main in ['verdict']", "if limit == 70: found['verdict'] = 'refused'", "engine")

    def test_another_number_of_steps_is_refused(self):
        self.refused("its dearest task takes 70 steps and not 71", asked="project:71:9")

    def test_a_limit_that_all_ignore_is_refused(self):
        change = "for it in modules: it['verdict'] = 'accepted'\nfound['verdict'] = 'accepted'; found['exit_status'] = status = 0"
        global PROGRAM
        kept, PROGRAM = PROGRAM, PROGRAM.replace("{change}", change)
        try:
            self.refused("make no difference")
        finally:
            PROGRAM = kept

    def test_a_crash_is_refused(self):
        self.refused("status 1", "if limit == 30: sys.exit(1)")

    def test_the_same_program_twice_is_refused(self):
        self.refused("two of the programs are the same", name="one")


if __name__ == "__main__":
    unittest.main()
