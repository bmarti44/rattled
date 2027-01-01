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

from contexts import inside

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import tests
import twins

LEVELS = {"sort": [".baseline"], "words": [".baseline"], "cat": [".baseline", ".o3", ".o3_crates"]}


class Built:
    """A folder like bazel-bin, first as one shared step for each program leaves it, and then as separate steps do."""

    def __init__(self, folder, shared=lambda files: files, separate=True, own=()):
        self.folder, self.separate = Path(folder, "bin"), separate
        for name, levels in LEVELS.items():
            package = self.folder / "tests" / name
            (package / f"{name}.verdict.cache").mkdir(parents=True)
            for file, text in shared({name + level: f"{name}{level}" for level in ["", *levels]}).items():
                (package / file).write_text(text)
                if file in own:
                    (package / f"{file}.verdict.cache").mkdir()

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
                inside(folder),
            ):
                return twins.main(count), said.getvalue()

    def test_the_same_files_pass_and_are_counted(self):
        self.assertEqual(self.ran()[0], 0)
        self.assertIn("compared 8 executables of 3 programs, 0 of these", self.ran()[1])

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
        self.assertIn("would show nothing", self.ran("1", shared=lambda files: dict.fromkeys(files, "same"))[0])

    def test_a_sample_of_one_keeps_the_bad_pair_and_adds_a_control(self):
        def shared(files):
            return files if "cat" in files else dict.fromkeys(files, "same")

        result, said = self.ran("1", shared=shared)
        self.assertIn(".baseline differs", result)
        self.assertIn("compared 6 executables of 2 programs, 1 of these with all alike", said)
        self.assertIn("//tests/cat:cat", said)

    def test_another_level_still_shows_a_difference_when_two_are_alike(self):
        def twice(files):
            first, second, *others = files
            return {first: files[first], second: files[first], **{it: files[it] for it in others}}

        self.assertIn("tests/cat/cat.baseline differs", self.ran(shared=twice)[0])

    def test_one_group_fills_the_sample_when_the_other_is_short(self):
        several = {"//:cat": ["cat.o3", "cat.dev"]}
        self.assertEqual(twins.chosen(several, "a", 1), ["//:cat"])
        found = {**several, "//:sort": ["sort.o3", "sort.dev"], "//:words": ["words.o3"]}
        self.assertCountEqual(twins.chosen(found, "a", 3), found)
        self.assertEqual(twins.target(Path("cat.o3")), "//:cat.o3")
        self.assertEqual(twins.target(Path("tests/cat/cat.o3")), "//tests/cat:cat.o3")

    def test_it_fails_if_the_second_build_had_no_step_for_each(self):
        self.assertIn("sort.baseline had no step of its own", self.ran(separate=False)[0])

    def test_it_fails_if_no_program_shares_a_step(self):
        self.assertIn("compared 0 executables", self.ran(shared=lambda files: {})[0])

    def test_it_fails_if_a_variant_or_its_program_is_missing(self):
        for gone in ("cat.o3", "cat"):
            wrong = self.ran(count="2", shared=lambda files, gone=gone: {it: files[it] for it in files if it != gone})[0]
            self.assertEqual(wrong.splitlines()[1:], [f"tests/cat/{gone} isn't there, and others of its program are"])

    def test_it_fails_if_the_first_build_had_a_step_for_each(self):
        self.assertIn("sort.baseline had a step of its own", self.ran(own=["sort.baseline"])[0])

    def test_with_no_option_it_takes_those_of_the_full_run(self):
        with mock.patch.object(Built, "bazel", autospec=True, side_effect=Built.bazel) as asked:
            self.ran()
        for call in asked.call_args_list[1:]:
            self.assertEqual(set(tests.EVERYTHING) - set(call.args), set())
        words = asked.call_args.args[1:]
        self.assertGreater(words.index("--define=twins=apart"), max(map(words.index, tests.EVERYTHING)))  # as the last one counts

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
        job = jobs.partition("\n  test:\n")[2].partition("\n  antt:\n")[0]
        self.assertIn("--define=twins=together", tests.EVERYTHING)
        ran, compared = job.index('tools/ci/tests.py "$PART"'), job.index("tools/ci/twins.py ")
        self.assertLess(ran, compared)
        self.assertLess(job.index("name: Keep the results", ran), compared)
        # Only a large machine gets `EVERYTHING`, and a failed comparison has to fail the job.
        step = job[job.rindex("- name:", 0, compared) : compared]
        self.assertIn("if: ${{ inputs.machine }}\n", step)
        # Bazel's server is the one of the tests, with their limit on memory. If it is gone, the next one needs the limit too.
        self.assertIn("\n        run: tools/ci/measure.py twins tools/ci/twins.py all\n", job)
        self.assertNotIn("continue-on-error", step)


if __name__ == "__main__":
    unittest.main()
