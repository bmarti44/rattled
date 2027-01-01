#!/usr/bin/env python3
"""The last look at a full run: whether its parts together ran every target of the commit, each as often as planned."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import tests as upstream  # noqa: E402

PARTS = 17


class Counted(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        needed = {compiler: {compiler, f"{compiler}_verdict_test"} for compiler in upstream.COMPILERS}
        self.labels = {f"//p{n:03}:{name}" for n in range(60) for name in ("x_test", "y_test", "program")}
        self.labels.update(upstream.LONG, [upstream.NAMES], *needed.values())
        rules = {label: {} for label in sorted(self.labels)}
        with mock.patch.multiple(upstream, all_targets=lambda _: rules, users=lambda _: needed), contextlib.redirect_stdout(None):
            upstream.planned(str(PARTS), upstream.SHARING)
        self.plan = json.loads(Path(f"targets-of-{PARTS}.json").read_text())
        self.found = {part: self.results(part, its) for part, its in enumerate(self.plan["parts"], 1)}

    def results(self, part, its):
        found = {label: {"status": "PASSED" if label.endswith("_test") else "BUILT"} for label in its}
        if upstream.VARIANTS in found:
            found[upstream.VARIANTS]["variants"] = upstream.variants_of(part)
        return found

    def judged(self, **names):
        """Writes what there is now, and what `names` adds, and returns what is wrong by the last job's words."""
        with tempfile.TemporaryDirectory() as folder:
            files = {f"results-{part}-of-{PARTS}": its for part, its in self.found.items()}
            for name, its in (files | names).items():
                Path(folder, f"{name}.json").write_text(json.dumps(its))
            Path("list.json").write_text(json.dumps(self.plan))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                ended = upstream.counted(folder, "list.json")
        lines = out.getvalue().splitlines()
        self.assertEqual((lines[0].split()[0], bool(ended)), ("FAIL", True) if lines[1:] else ("PASS", False))
        return [line.removeprefix("- ") for line in lines[1:]]

    def part_of(self, label):
        return next(part for part, its in self.found.items() if label in its)

    def test_a_whole_run_passes(self):
        self.assertEqual(self.judged(), [])
        self.assertEqual(self.plan["targets"], sorted(self.labels))

    def test_a_target_that_no_part_ran_is_red_with_its_name(self):
        for label in ("//p007:x_test", "//p007:program", upstream.COMPILERS[1], upstream.NAMES):
            part = self.part_of(label)
            its = self.found[part].pop(label)
            with self.subTest(label):
                self.assertEqual(self.judged(), [f"{label} has no result from part {part}"])
                self.found[part][label] = {"status": "NO RESULT"}
                self.assertEqual(self.judged(), [f"{label} has no result from part {part}"])
            self.found[part][label] = its

    def test_a_target_that_every_part_overlooked_is_red(self):
        """Each part asks Bazel itself. If all got a shorter list, their results would agree with each other."""
        del self.found[self.part_of("//p007:x_test")]["//p007:x_test"]
        self.assertEqual(len(self.judged()), 1)
        self.plan["parts"] = [[label for label in its if label != "//p007:x_test"] for its in self.plan["parts"]]
        self.assertEqual(self.judged(), ["//p007:x_test is planned for []"])

    def test_a_target_with_two_results_is_red(self):
        part = self.part_of("//p007:x_test")
        other = part % PARTS + 1
        self.found[other]["//p007:x_test"] = {"status": "PASSED"}
        self.assertEqual(self.judged(), [f"//p007:x_test has a result from part {other}, and is planned for [{part}]"])

    def test_a_target_in_another_part_is_red(self):
        """The same number of results, so a sum would not show it."""
        part = self.part_of("//p007:x_test")
        other = part % PARTS + 1
        self.found[other]["//p007:x_test"] = self.found[part].pop("//p007:x_test")
        self.assertEqual(len(self.judged()), 2)

    def test_a_target_that_the_commit_does_not_have_is_red(self):
        self.found[5]["//gone:z_test"] = {"status": "PASSED"}
        self.assertEqual(self.judged(), ["//gone:z_test has a result from part 5, and is planned for []"])
        del self.found[5]["//gone:z_test"]
        self.plan["parts"][4].append("//gone:z_test")
        self.found[5]["//gone:z_test"] = {"status": "PASSED"}
        self.assertEqual(self.judged(), ["//gone:z_test is planned for [5], and is no target of this commit"])

    def test_each_quarter_of_the_longest_test_has_to_be_there_once(self):
        first, second = upstream.VARIANTS_PARTS[:2]
        self.found[second][upstream.VARIANTS]["variants"] = upstream.variants_of(first)
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} ran in part {second} as share 1/4"])
        del self.found[second][upstream.VARIANTS]["variants"]
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} ran in part {second} as share None"])
        del self.found[second][upstream.VARIANTS]
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} has no result from part {second}"])
        self.plan["parts"][second - 1].remove(upstream.VARIANTS)
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} is planned for [4, 9, 10]"])

    def test_the_results_do_not_say_how_many_parts_there_are(self):
        """A smaller run that agrees with itself is not this commit's."""
        lost = self.found.pop(PARTS)
        self.assertEqual(len(self.judged()), 1 + len(lost))
        self.found[PARTS] = {}
        self.assertEqual(len(self.judged()), len(lost))
        self.found = {}
        everything = {label: {"status": "PASSED"} for label in self.labels}
        self.assertIn(
            "17 parts were to leave results, and these did: results-1-of-1.json", self.judged(**{"results-1-of-1": everything})
        )

    def test_results_of_no_part_are_red(self):
        said = self.judged(**{"results-18-of-17": {"//p007:x_test": {"status": "PASSED"}}})
        self.assertEqual([line.partition(",")[0] for line in said], ["17 parts were to leave results"])

    def test_an_empty_list_is_red(self):
        self.plan, self.found = {"targets": [], "parts": [[] for _ in range(PARTS)]}, {part: {} for part in range(1, PARTS + 1)}
        self.assertEqual(self.judged(), ["the list is empty"])

    def test_what_failed_has_a_result_and_words_about_a_build_are_no_target(self):
        """A part is red for both by itself."""
        self.found[self.part_of("//p007:x_test")]["//p007:x_test"]["status"] = "FAILED"
        self.found[5]["the build of //lib:lib"] = {"status": "FAILED"}
        self.assertEqual(self.judged(), [])

    def test_a_test_that_waits_for_another_processor_counts_as_its_parts(self):
        self.found[self.part_of("//p007:x_test")]["//p007:x_test"]["status"] = upstream.NOT_RUN
        self.assertEqual(self.judged(), [])

    def test_a_run_that_builds_all_and_tests_nothing_passes_only_if_it_built_all(self):
        """One that asks AnTT both ways is like that."""
        self.found = {part: {label: {**it, "status": "BUILT"} for label, it in its.items()} for part, its in self.found.items()}
        self.assertEqual(self.judged(), [])
        part = self.part_of("//p007:x_test")
        del self.found[part]["//p007:x_test"]
        self.assertEqual(self.judged(), [f"//p007:x_test has no result from part {part}"])

    def test_many_faults_are_cut_short_but_counted(self):
        self.found = {part: {"//gone:z_test": {"status": "PASSED"}} for part in self.found}
        self.assertEqual(len(self.judged()), 60)

    def test_one_large_machine_has_one_part(self):
        rules = {label: {} for label in sorted(self.labels)}
        with mock.patch.multiple(upstream, all_targets=lambda _: rules), contextlib.redirect_stdout(io.StringIO()) as out:
            upstream.planned("1")
            Path("found").mkdir()
            Path("found/results-1-of-1.json").write_text(json.dumps({label: {"status": "PASSED"} for label in rules}))
            self.assertEqual(upstream.counted("found", "targets-of-1.json"), 0)
        self.assertIn(f"PASS {len(rules)} targets, and {len(rules)} results from 1 parts", out.getvalue())

    def test_the_workflow_lists_as_many_parts_as_it_has_and_always_counts(self):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        jobs = dict(re.findall(r"(?ms)^  ([\w-]+):\n(.*?)(?=^  \S|\Z)", text))
        [matrix] = re.findall(r"part: \$\{\{ fromJSON\(inputs\.machine && '\[1\]' \|\| '(.*?)'\) \}\}", jobs["test"])
        self.assertEqual(json.loads(matrix), list(range(1, PARTS + 1)))
        self.assertIn(f"PARTS: ${{{{ inputs.machine && 1 || {PARTS} }}}}\n", jobs["macos-std"])
        self.assertIn('run: tools/ci/measure.py list tools/ci/tests.py list "$PARTS"', jobs["macos-std"])
        for last in ("all-tests", "both-ways"):  # of a run that tests, and of one that asks AnTT both ways
            with self.subTest(last):
                steps = jobs[last].split("\n      - ")
                [step] = [it for it in steps if "tools/ci/tests.py counted" in it]
                self.assertIn("if: ${{ !cancelled() && steps.checkout.outcome == 'success' }}\n", step)
                self.assertRegex(step, r"(?m)^        run: tools/ci/tests\.py counted found listed/targets-of-\*\.json$")
                self.assertNotIn("continue-on-error", step)
                places = [re.findall(r"(?m)^          (?:name: (all-targets)|path: (listed|found))$", it) for it in steps]
                self.assertEqual([it for it in places if it], [[("", "found")], [("all-targets", ""), ("", "listed")]])


if __name__ == "__main__":
    unittest.main()
