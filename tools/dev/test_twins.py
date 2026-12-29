#!/usr/bin/env python3
"""tools/ci/twins.py, with files that a test writes in place of Bazel."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import tests
import twins

LEVELS = {"sort": [".baseline"], "words": [".baseline"], "cat": [".baseline", ".o3", ".o3_crates"]}


class Built:
    """A folder like bazel-bin, first as one shared step for each program leaves it, and then as separate steps do."""

    def __init__(self, folder, shared=lambda files: files, separate=True):
        self.folder, self.separate = Path(folder, "bin"), separate
        for name, levels in LEVELS.items():
            package = self.folder / "tests" / name
            (package / f"{name}.verdict.cache").mkdir(parents=True)
            for file, text in shared({name + level: f"{name}{level}" for level in ["", *levels]}).items():
                (package / file).write_text(text)

    def bazel(self, *words):
        if words[0] == "query":
            rows = [
                (f"//tests/{name}:{name}", {"name": "twins", "stringDictValue": [{"key": name + it} for it in levels]})
                for name, levels in LEVELS.items()
            ]
            return "\n".join(json.dumps({"rule": {"name": name, "attribute": [row]}}) for name, row in rows)
        if words[0] == "info":
            return f"{self.folder}\n"
        assert "--define=twins=apart" in words
        for label in Path(words[-1].partition("=")[2]).read_text().splitlines():
            package, name = label.removeprefix("//").split(":")
            (self.folder / package / name).write_text(name)
            if self.separate:
                (self.folder / package / f"{name}.verdict.cache").mkdir(exist_ok=True)
        return ""


class Twins(unittest.TestCase):
    def ran(self, count="all", **how):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            built = Built(folder, **how)
            with (
                mock.patch.object(twins, "bazel", built.bazel),
                mock.patch.object(twins, "KEPT", Path(folder, "kept")),
                contextlib.chdir(folder),
            ):
                return twins.main(count), said.getvalue()

    def test_the_same_files_pass_and_are_counted(self):
        self.assertEqual(self.ran()[0], 0)
        self.assertIn("3 programs with 8 executables, 0 of them", self.ran()[1])

    def test_two_swapped_executables_are_seen(self):
        def swapped(files):
            first, second, *others = files
            return {first: files[second], second: files[first], **{it: files[it] for it in others}}

        wrong = self.ran(shared=swapped)[0]
        self.assertIn("tests/sort/sort differs", wrong)
        self.assertIn("tests/sort/sort.baseline differs", wrong)

    def test_one_level_written_twice_is_seen(self):
        def twice(files):
            return {**files, "cat.o3_crates": files["cat.o3"]} if "cat.o3" in files else files

        self.assertIn("tests/cat/cat.o3_crates differs", self.ran(shared=twice)[0])

    def test_a_program_whose_files_are_all_one_shows_nothing(self):
        self.assertIn("would show nothing", self.ran(shared=lambda files: dict.fromkeys(files, "same"))[0])

    def test_it_fails_if_the_second_build_had_no_step_for_each(self):
        self.assertIn("sort.baseline had no step of its own", self.ran(separate=False)[0])

    def test_it_fails_if_no_program_shares_a_step(self):
        with mock.patch.object(twins, "were_together", return_value=False):
            self.assertIn("no program here", self.ran()[0])

    def test_the_commit_chooses_and_some_have_every_level(self):
        found = {f"//tests/{number}:p": ["p.baseline"] + ["p.o3"] * (number % 2) for number in range(40)}
        first, again, other = (twins.chosen(found, commit, 6) for commit in ("a", "a", "b"))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        self.assertEqual(sorted(len(found[it]) for it in first), [1, 1, 1, 2, 2, 2])


class FullRun(unittest.TestCase):
    def test_a_run_with_shared_steps_compares_some(self):
        root = Path(__file__).resolve().parents[2]
        jobs = (root / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        job = jobs.partition("\n  test:\n")[2].partition("\n  before-a-merge:\n")[0]
        self.assertIn("--define=twins=together", tests.EVERYTHING)
        ran, compared = job.index('tools/ci/tests.py "$PART"'), job.index("tools/ci/twins.py ")
        self.assertLess(ran, compared)
        # Only a large machine gets `EVERYTHING`, and a failed comparison has to fail the job.
        step = job[job.rindex("- name:", 0, compared) : compared]
        self.assertIn("if: ${{ inputs.machine }}\n", step)
        self.assertNotIn("continue-on-error", step)


if __name__ == "__main__":
    unittest.main()
