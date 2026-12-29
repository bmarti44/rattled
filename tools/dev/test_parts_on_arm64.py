#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the tests on ARM64 are divided between machines, and what notices a test that no machine ran."""

import copy
import os
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_without_verdicts import RATTLE, runner


def part(group, number, once, every, threads=()):
    counts = {label: runner.times(label) for label in threads}
    ran = {"group": group, "part": number, "all": every, "once": once, "refused": [], "never": [], "seconds": {}}
    return ran | {"threads": counts, "ordered": dict(counts) if group == "programs" else {}}


SLOW = "//examples/ray_tracer/demo:run_test"
GOOD = [
    part("programs", "1/2", ["//a:x", SLOW], ["//a:x", "//b:y", SLOW], ["//a:x", SLOW]),
    part("programs", "2/2", ["//b:y"], ["//a:x", "//b:y", SLOW]),
    part("others", "1/1", ["//c:z"], ["//c:z"]),
    part("variants", "1/2", ["//v:v"], ["//v:v"]),
    part("variants", "2/2", ["//v:v"], ["//v:v"]),
]


class Parts(unittest.TestCase):
    def wrong(self, change):
        parts = copy.deepcopy(GOOD)
        change(parts)
        return [*runner.wrong_with(parts, ("programs", "others", "variants"))]

    def test_a_whole_run(self):
        self.assertEqual(self.wrong(lambda parts: None), [])

    def test_a_test_that_is_lost_or_there_twice(self):
        self.assertEqual(self.wrong(lambda parts: parts[1]["once"].clear()), ["//b:y is in 0 parts"])
        self.assertEqual(self.wrong(lambda parts: parts[1]["once"].append("//a:x")), ["//a:x is in 2 parts"])
        self.assertEqual(self.wrong(lambda parts: parts[0]["refused"].append("//a:x")), ["//a:x is in 2 parts"])
        found = self.wrong(lambda parts: parts[2]["once"].append("//d:d"))
        self.assertEqual(found, ["//d:d is no test of `others`"])

    def test_a_part_that_is_lost(self):
        self.assertEqual(self.wrong(lambda parts: parts.pop(1)), ["the parts of `programs` are 1/2"])
        self.assertEqual(self.wrong(lambda parts: parts.pop(2)), ["the parts of `others` are not there"])
        self.assertEqual(self.wrong(lambda parts: parts.pop()), ["the parts of `variants` are 1/2"])

    def test_a_group_that_nobody_expected(self):
        self.assertEqual([*runner.wrong_with(GOOD[:2], ["programs"])], [])
        self.assertEqual([*runner.wrong_with(GOOD[:3], ["programs"])], ["nobody expected the group `others`"])

    def test_a_test_that_ran_less_often(self):
        found = self.wrong(lambda parts: parts[0]["threads"].update({"//a:x": 199}))
        self.assertEqual(found, ["//a:x ran 199 times, not 200"])
        found = self.wrong(lambda parts: parts[0]["ordered"].update({SLOW: 0}))
        self.assertEqual(found, [f"{SLOW} ran 0 times, not 1"])
        found = self.wrong(lambda parts: parts[0]["ordered"].pop("//a:x"))
        self.assertEqual(found, ["part 1/2 of `programs` repeated other tests with ordered loads"])

    def test_how_often_a_test_runs(self):
        self.assertEqual([runner.times(label) for label in ("//a:x", *runner.ROUNDS, *runner.ONE_THREAD)], [200, 1, 1])
        self.assertTrue({*runner.FEWER}.isdisjoint(runner.ROUNDS + runner.ONE_THREAD))
        self.assertTrue({*runner.ROUNDS}.isdisjoint(runner.ONE_THREAD))

    def test_a_test_that_does_a_part_of_it_in_rounds(self):
        label = runner.ROUNDS[0]
        for said, wanted in (("200 rounds", "PASSED"), ("20 rounds", "FAILED"), ("", "FAILED")):
            with TemporaryDirectory() as folder, patch.object(runner, "RATTLE", Path(folder)):
                log = Path(folder, "bazel-testlogs", label.removeprefix("//").replace(":", "/"), "test.log")
                log.parent.mkdir(parents=True)
                log.write_text(f"before\n{said}\n", encoding="utf-8")
                with patch.object(runner, "test", return_value={label: {"status": "PASSED"}}) as test:
                    found = runner.repeat({label: 1}, [])
                self.assertEqual(found[label]["status"].partition(":")[0], wanted)
                self.assertIn("--test_env=ROUNDS=200", test.call_args.args)
                self.assertIn(f"--runs_per_test={re.escape(label)}$@1", test.call_args.args)

    def test_the_division(self):
        def took(seconds):
            return (seconds, seconds / 4, False)

        weights = {f"//{folder}:{name}": took(1) for folder in "abcdefgh" for name in "xy"}
        weights |= {"//a:slow": took(50), "//h:slow": took(40)}
        for parts in range(1, 12):
            found = runner.divide(weights, parts)
            self.assertEqual(len(found), parts)
            self.assertEqual(sorted(label for labels in found for label in labels), sorted(weights))
            for folder in "abcdefgh":
                light = (f"//{folder}:x", f"//{folder}:y")
                self.assertEqual(sum(any(label in light for label in labels) for labels in found), 1)
        first, second = runner.divide(weights, 2)
        self.assertIn("//a:slow", first)
        self.assertIn("//h:slow", second)
        # Two slow ones of the same folder.
        first, second = runner.divide(weights | {"//a:slower": took(60)}, 2)
        self.assertEqual(sorted(("//a:slow" in part) + ("//a:slower" in part) for part in (first, second)), [1, 1])

        # Those that need the same proof, from several folders.
        found = runner.divide(weights, 4, {"//b:x", "//e:y", "//g:x"})
        self.assertEqual(sorted(label for labels in found for label in labels), sorted(weights))
        self.assertEqual(sum(not {"//b:x", "//e:y", "//g:x"}.isdisjoint(labels) for labels in found), 1)

    def test_how_long_a_part_lasts(self):
        self.assertEqual(runner.lasts([]), 0)
        self.assertEqual(runner.lasts([(8, 2, False), (4, 1, False)]), 3)
        # One that can't be cut has room beside it, unless it takes the whole machine.
        self.assertEqual(runner.lasts([(10, 10, False), (20, 5, False)]), 10)
        self.assertEqual(runner.lasts([(10, 10, True), (20, 5, False)]), 15)

    def test_a_test_that_mostly_waits(self):
        def rule(*tags):
            tags = {"name": "tags", "stringListValue": [*tags]}
            return {"name": "//new:x", "ruleClass": "_run_test", "attribute": [tags, {"name": "timeout", "stringValue": "long"}]}

        with patch.object(runner, "SECONDS", runner.HERE / "seconds.txt"):  # on a Mac it is another
            whole, part = (runner.seconds({"//new:x": rule(*tags)}, set())["//new:x"] for tags in ([], [f"{runner.PART}0.25"]))
        self.assertEqual((whole[0] - runner.BUILD) / 4, part[0] - runner.BUILD)
        self.assertEqual(whole[1] / 4, part[1])


class Variants(unittest.TestCase):
    """The test that divides its programs by itself."""

    def setUp(self):
        programs = RATTLE / "tests/programs"
        text = (programs / "variants.sh").read_text(encoding="utf-8")
        sources = re.findall(r'^source "\$scripts/(.*)"$', text, re.MULTILINE)
        every = [text] + [(programs / name).read_text(encoding="utf-8") for name in sources]
        self.names = [name for each in every for name in re.findall(r"^check_(\w+)\(\) ", each, re.MULTILINE)]
        self.divides = re.search(r'^seconds=".*?^esac$', text, re.MULTILINE | re.DOTALL)[0]
        self.seconds = re.search(r'^seconds="(.*?)"$', text, re.MULTILINE | re.DOTALL)[1].split()

    def chosen(self, variants):
        functions = "".join(f"check_{name}() {{ :; }}\n" for name in self.names)
        command = ["bash", "-euo", "pipefail", "-c", f"{functions}{self.divides}\necho $programs"]
        ran = subprocess.run(command, env=os.environ | {"VARIANTS": variants}, check=True, stdout=subprocess.PIPE, text=True)
        return ran.stdout.split()

    def test_each_program_is_in_one_part(self):
        self.assertGreater(len(self.names), 50)
        for parts in range(1, 6):
            found = [self.chosen(f"{part}/{parts}") for part in range(1, parts + 1)]
            self.assertEqual(sorted(name for names in found for name in names), sorted(self.names))
        self.assertEqual(sorted(self.chosen("")), sorted(self.names))
        self.assertEqual(self.chosen("hello"), ["hello"])

    def test_the_longest_come_first_and_apart(self):
        takes = dict(zip(self.seconds[::2], map(int, self.seconds[1::2]), strict=True))
        self.assertEqual({*takes} - {*self.names}, set())
        slowest = sorted(takes, key=lambda name: (-takes[name], name))[:3]
        self.assertEqual([self.chosen(f"{part}/3")[0] for part in (1, 2, 3)], slowest)


if __name__ == "__main__":
    unittest.main()
