#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the tests on ARM64 are divided between machines, and what notices a test that no machine ran."""

import copy
import unittest

from test_without_verdicts import runner


def part(group, number, once, every, threads=()):
    counts = {label: runner.FEWER.get(label, runner.TIMES) for label in threads}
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


if __name__ == "__main__":
    unittest.main()
