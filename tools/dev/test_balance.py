"""Programs travel with their tests. Unknown start times are frozen with the speeds."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import balance  # noqa: E402
import pace  # noqa: E402
import tests  # noqa: E402


def rule(kind, *inputs):
    return {"ruleClass": kind, "ruleInput": list(inputs)}


class Starts(unittest.TestCase):
    def test_a_late_start_and_a_machine_still_in_line_are_distinct(self):
        jobs = []
        for p, minute in enumerate((0, 4, 1), 1):
            name = f"{pace.MARK}127"
            step = {"name": name, "completed_at": f"2027-01-01T00:0{minute}:15Z", "conclusion": "success"}
            jobs.append({"name": f"test ({p})", "started_at": f"2027-01-01T00:0{minute}:00Z", "steps": [step]})
        jobs.append({"name": "test (4)", "status": "queued", "steps": None})
        readings = pace.roster(jobs, 4, observed=datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc))
        self.assertEqual(readings, {1: 127, 2: "127+240", 3: "127+60", 4: "0+300"})
        self.assertEqual(pace.decode("127 127+240 127+60 0+300", 4), readings)
        for bad in ("122+60", "100+-1", "81+", "100+60+1", "127+0", "0+3601", "100+1.5"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pace.decode(bad, 1)


class Programs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "prices.json"
        self.enterContext(mock.patch.object(balance, "PRICES", self.path))
        self.rules = {f"//p:{i}": rule("_binary") for i in range(90)}
        self.initial = [list(self.rules)[30 * i : 30 * i + 30] for i in range(3)]
        self.path.write_text(json.dumps({"fixed": [100] * 3, "classes": {"_binary": 100}, "units": {}}))

    def test_a_late_or_queued_machine_takes_less_even_if_the_others_are_already_different(self):
        fast = {1: 81, 2: 127}
        ready = balance.divide(self.rules, self.initial, {**fast, 3: 100}, set())
        for late in ("100+480", "0+480"):
            moved = balance.divide(self.rules, self.initial, {**fast, 3: late}, set())
            self.assertEqual(Counter(chain(*moved)), Counter(self.rules.keys()))
            self.assertLess(len(moved[2]), len(ready[2]))
            self.assertLess(len(moved[2]), len(self.initial[2]))
            self.assertGreater(len(moved[0]), len(moved[1]))

    def test_a_consumer_even_in_another_folder_follows_its_program_and_all_its_builds(self):
        binary = "//p:42"
        twin = binary + ".baseline"
        check = "//p:42.baseline_test"
        helper = balance.BEFORE_PROOFS
        read, other = "//another:read", "//third:other_test"
        self.rules.update(
            {
                helper: rule("_binary"),
                twin: rule("_binary"),
                check: rule("_run_test", twin, helper),
                read: rule("genrule", "//another:files"),
                other: rule("sh_test", read, "//p:29", helper),
            }
        )
        self.initial[0] += [helper, read]
        self.initial[2] += [other, check, twin]
        group = {binary, twin, check, read, other, "//p:29"}
        self.rules[binary]["ruleOutput"] = ["//p:made"]
        through = [
            {"name": "//another:files", "ruleInput": ["//p:made"]},
            {"name": "//:all_programs", "ruleInput": [binary, "//p:43"]},
        ]
        self.assertIn(sorted(group), list(balance.families(self.rules, through)))
        result = balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: 119}, {binary}, through)
        self.assertTrue(group.issubset(result[1]))
        self.assertEqual(Counter(chain(*result)), Counter(self.rules.keys()))
        self.assertGreater(len(result[0]), len(self.initial[0]))

    def test_same_cost_or_only_an_estimated_improvement_of_a_second_keeps_the_division(self):
        self.assertEqual(balance.divide(self.rules, self.initial, {1: 100, 2: 100, 3: 100}, set()), self.initial)
        self.rules["//p:29"]["ruleInput"].append("//p:42")
        self.path.write_text(json.dumps({"fixed": [0] * 3, "classes": {"_binary": 1}, "units": {}}))
        self.assertEqual(balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: 127}, set()), self.initial)

    def test_all_parts_choose_the_independent_list_on_retry(self):
        needed = {c: {c} for c in tests.COMPILERS}
        rules = {f"//p:test{i}": rule("_binary") for i in range(500)}
        rules.update({label: rule("sh_test") for label in [*tests.LONG, tests.NAMES, *tests.COMPILERS]})
        self.path.write_text(json.dumps({"fixed": [100] * 17, "classes": {"_binary": 100}, "units": {tests.COMMAND: 3100}}))
        speeds = " ".join(["127"] * 11 + ["81"] * 4 + ["127+285", "0+310"])
        with (
            mock.patch.dict(os.environ, PART_TIMES=speeds),
            mock.patch.multiple(tests, all_targets=lambda _: rules, users=lambda _: needed, through=tuple),
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(Path, "write_text") as write,
        ):
            tests.planned(17, tests.SHARING)
            plan = json.loads(write.call_args.args[0])
            self.assertEqual(plan["targets"], sorted(rules))
            self.assertEqual(Counter(chain(*plan["parts"])), Counter(rules.keys()) + Counter({tests.VARIANTS: 3}))
            for i, group in enumerate(plan["parts"], 1):
                self.assertEqual(group, tests.labels_of(i, 17))
            os.environ["PART_TIMES"] = "127 " * 17
            self.assertNotEqual(plan["parts"], tests.groups(rules, needed, 17, True))
            os.environ["RESTORED_DIVISION"] = speeds
            self.assertEqual(plan["parts"], tests.groups(dict(reversed(rules.items())), needed, 17, False))
