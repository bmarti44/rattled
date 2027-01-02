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

from contexts import enter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import balance  # noqa: E402
import pace  # noqa: E402
import receipts  # noqa: E402
import tests  # noqa: E402
from receipts_for_tests import row  # noqa: E402
from shards_for_tests import passed_events  # noqa: E402


def rule(kind, *inputs, **says):
    """As the query gives it. A crate or program has a proof unless it says otherwise."""
    says = {"proved": True, "proves_on_build": True} | says
    attributes = [{"name": name, "booleanValue": value} for name, value in says.items()]
    return {"ruleClass": kind, "ruleInput": list(inputs), "attribute": attributes}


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
        enter(self, mock.patch.object(balance, "PRICES", self.path))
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
            {"name": "//another:files", "ruleClass": "filegroup", "ruleInput": ["//p:made"]},
            {"name": "//:all_programs", "ruleClass": "filegroup", "ruleInput": [binary, "//p:43"]},
        ]
        self.assertIn(sorted(group), list(balance.families(self.rules, through)))
        result = balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: 119}, {binary}, through)
        self.assertTrue(group.issubset(result[1]))
        self.assertEqual(Counter(chain(*result)), Counter(self.rules.keys()))
        self.assertGreater(len(result[0]), len(self.initial[0]))

    def test_tests_of_a_manual_program_stay_together(self):
        """As //tests/ffi/large_values. Bazel's query for a full run has its tests, but not the program."""
        name = "//large:values"
        mine = [f"{name}_test", f"{name}.baseline_test", "//other:reads_it", "//other:reads_made", "//other:runs_it_test"]
        through = [
            {"name": name, "ruleClass": "_hosted_binary", "ruleInput": [f"{name}_image", "//p:crate"]},
            {"name": f"{name}.baseline", "ruleClass": "_hosted_binary", "ruleInput": ["//p:crate"]},
            {"name": f"{name}_image", "ruleClass": "rust_binary", "ruleInput": ["//p:crate"]},
            {"name": "//other:files", "ruleClass": "filegroup", "ruleInput": [name]},
            {"name": "//:unused", "ruleClass": "_binary", "ruleInput": ["//p:1", "//p:2"]},
            {"name": "//other:make", "ruleClass": "genrule", "ruleInput": [name], "ruleOutput": ["//other:made"]},
            rule("_library", "//p:crate") | {"name": "//lib:it.tests"},
        ]
        # A crate with its tests is manual too. Whoever needs its proof stays together, and whoever uses the crate needn't.
        tested = ["//lib:it", "//lib:it_run", "//lib:it_run_harness", "//lib:it_test"]
        kinds = ("_library", "_crate_test", "_binary", "_theorem_test")
        self.rules.update({label: rule(kind, "//lib:it.tests") for label, kind in zip(tested, kinds)})
        self.rules["//lib:user"] = rule("_library", "//lib:it")
        inputs = (name, f"{name}.baseline", "//other:files", "//other:made", f"{name}_image")
        self.rules.update({label: rule("_run_test", it) for label, it in zip(mine, inputs)})
        self.rules["//p:crate"] = rule("_library")
        found = list(balance.families(self.rules, through))
        self.assertIn(sorted(mine), found)
        self.assertIn(tested, found)
        self.assertTrue({("//p:1",), ("//p:2",), ("//p:crate",), ("//lib:user",)} <= {tuple(group) for group in found})
        # Each test has a price. They go to one machine even if it is another one than before.
        self.path.write_text(json.dumps({"fixed": [100] * 3, "classes": {"_binary": 100, "_run_test": 90}, "units": {}}))
        for place, label in enumerate([*mine, *tested]):
            self.initial[place % 3].append(label)
        self.initial[2] += ["//p:crate", "//lib:user"]
        result = balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: "127+480"}, set(), through)
        self.assertNotEqual(result, self.initial)
        for its in (mine, tested):
            self.assertEqual(sum(bool(set(its).intersection(labels)) for labels in result), 1)

    def test_a_program_and_its_user_stay_apart_if_one_of_their_parts_cannot_give_or_take(self):
        program, user = "//p:42", "//other:reads_made_test"
        through = [{"name": "//other:make", "ruleClass": "genrule", "ruleInput": [program], "ruleOutput": ["//other:made"]}]
        self.rules[user] = rule("_run_test", "//other:made")
        self.initial[2].append(user)
        self.assertIn(sorted([program, user]), list(balance.families(self.rules, through)))
        every = {1: 81, 2: 127, 3: 119}
        known = {1: 81, 2: 127}
        for readings, pinned, apart in ((every, set(), False), (known, set(), True), (every, {program, user}, True)):
            with self.subTest(readings=readings, pinned=pinned):
                result = balance.divide(self.rules, self.initial, readings, pinned, through)
                self.assertNotEqual(result, self.initial)
                self.assertEqual(Counter(chain(*result)), Counter(self.rules.keys()))
                places = [[label in labels for labels in result].index(True) + 1 for label in (program, user)]
                if apart:
                    self.assertEqual(places, [2, 3])
                else:
                    self.assertEqual(places[0], places[1])

    def test_what_rests_on_a_crate_is_found_through_files_and_groups_but_not_through_the_optional_compiler(self):
        crate, helper = "//compiler/mir:mir", balance.BEFORE_PROOFS
        rules = {
            crate: rule("_library"),
            helper: rule("_binary", crate),
            "//a:made": rule("genrule", crate) | {"ruleOutput": ["//a:file"]},
            "//a:reads_it": rule("sh_test", "//a:files"),
            "//b:only_with_proofs": rule("_run_test", helper),
            "//b:nothing": rule("_binary", "//library/core:core"),
        }
        through = [{"name": "//a:files", "ruleClass": "filegroup", "ruleInput": ["//a:file"]}]
        found = balance.above({crate}, rules, through) & rules.keys()
        self.assertEqual(found, {crate, helper, "//a:made", "//a:reads_it"})
        self.assertEqual(balance.above((), rules, through), set())

    def test_a_part_alone_gets_only_what_needs_no_crate_that_it_lacks(self):
        """However much faster it is. A program and its tests count as one, so one of them that needs the crate is enough."""
        needs = [f"//p:{i}" for i in range(0, 60, 2)]
        self.rules.update({label: rule("_binary", "//far:crate") for label in needs[1:]})
        self.rules["//q:reads_test"] = rule("sh_test", needs[0], "//far:crate")
        self.rules["//q:reads_a_group_test"] = rule("sh_test", "//q:files")
        self.initial[0] += ["//q:reads_test", "//q:reads_a_group_test"]
        prices = {"classes": {"_binary": 100}, "units": {"//q:reads_a_group_test": 900}}  # so it goes first
        self.path.write_text(json.dumps({"fixed": [100] * 3} | prices))
        through = [{"name": "//q:files", "ruleClass": "filegroup", "ruleInput": ["//far:crate"]}]
        needs += ["//q:reads_test", "//q:reads_a_group_test"]
        readings = {1: 127, 2: 127, 3: 81}
        free = balance.divide(self.rules, self.initial, readings, set(), through)
        self.assertFalse(set(needs).isdisjoint(free[2]))
        bound = balance.divide(self.rules, self.initial, readings, set(), through, (3,), {"//far:crate"})
        self.assertTrue(set(needs).isdisjoint(bound[2]))
        self.assertGreater(len(bound[2]), 30)
        self.assertEqual(Counter(chain(*bound)), Counter(self.rules.keys()))

    def test_same_cost_or_only_an_estimated_improvement_of_a_second_keeps_the_division(self):
        self.assertEqual(balance.divide(self.rules, self.initial, {1: 100, 2: 100, 3: 100}, set()), self.initial)
        self.rules["//p:29"]["ruleInput"].append("//p:42")
        self.path.write_text(json.dumps({"fixed": [0] * 3, "classes": {"_binary": 1}, "units": {}}))
        self.assertEqual(balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: 127}, set()), self.initial)

    def test_clock_seconds_of_a_part_are_the_same_on_every_processor(self):
        def divide(fixed, third):
            self.path.write_text(json.dumps({"fixed": [100, 100, fixed], "classes": {"_binary": 100}, "units": {}}))
            return balance.divide(self.rules, self.initial, {1: 81, 2: 127, 3: third}, set())

        for third, rate in ((81, 81), (100, 100), (127, 127), ("127+240", 127)):
            with self.subTest(third):
                mixed = divide({"processor": 900.25, "clock": 500.5}, third)
                # 3.4 processors are busy in each of these seconds. A faster one does more work in them.
                self.assertEqual(mixed, divide(round(900.25 + 500.5 * 3.4 * 100 / rate), third))
                self.assertNotEqual(mixed, self.initial)
                for without in (900, 1701):
                    self.assertNotEqual(mixed, divide(without, third))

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
            self.assertEqual(list(plan["targets"]), sorted(rules))
            self.assertEqual(Counter(chain(*plan["parts"])), Counter(rules.keys()) + Counter({tests.VARIANTS: 3}))
            for i, group in enumerate(plan["parts"], 1):
                self.assertEqual(group, tests.labels_of(i, 17))
            os.environ["PART_TIMES"] = "127 " * 17
            self.assertNotEqual(plan["parts"], tests.groups(rules, needed, 17, True))
            os.environ["RESTORED_DIVISION"] = speeds
            self.assertEqual(plan["parts"], tests.groups(dict(reversed(rules.items())), needed, 17, False))


class Sound(unittest.TestCase):
    """A run in which every target passes is green, whatever the readings say."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        prices = self.folder / "prices.json"
        prices.write_text(json.dumps({"fixed": [100] * 17, "classes": {"_binary": 100}, "units": {}}))
        patch = mock.patch.object(balance, "PRICES", prices)
        patch.start()
        self.addCleanup(patch.stop)
        self.rules = {f"//p{i:03}:p": rule("_binary") for i in range(340)}
        self.rules.update({label: rule("sh_test") for label in [*tests.LONG, tests.NAMES, *tests.COMPILERS]})
        self.large = f"{tests.LONELY}:large_code_test"
        self.rules[self.large] = rule("_run_test")

    def plan(self, late, through=()):
        """What the independent job lists if the machine of part `late` comes twenty minutes after the others."""
        speeds = " ".join("127+1200" if part == late else "100" for part in range(1, 18))
        needed, file = {name: {name} for name in tests.COMPILERS}, self.folder / "targets-of-17.json"
        with (
            mock.patch.dict(os.environ, PART_TIMES=speeds),
            mock.patch.multiple(tests, all_targets=lambda _: self.rules, users=lambda _: needed, through=lambda: through),
            mock.patch.object(tests, "Path", lambda _: file),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            tests.planned(17, tests.SHARING)
        return file, json.loads(file.read_text())["parts"]

    def without_proof(self, part):
        """None of the programs that it has at first has a proof."""
        for label in self.plan(None)[1][part - 1]:
            self.rules[label] = rule(self.rules[label]["ruleClass"], proved=False)

    def verdict(self, part, labels):
        """The results of a part in which Bazel builds and passes all that the part asked for."""
        targets = {label: tests.hoped(self.rules[label], set()) for label in labels}
        events = self.folder / "events.json"
        with events.open("w") as file:
            for label, hoped in targets.items():
                event = {"id": {"targetCompleted": {"label": label}}, "completed": {"success": True}}
                if hoped == "PASSED":
                    event = {"id": {"testSummary": {"label": label}}, "testSummary": {"overallStatus": "PASSED"}}
                file.write(json.dumps(event) + "\n")
            if tests.VARIANTS in targets:
                file.writelines(json.dumps(event) + "\n" for event in passed_events(self.folder, tests.variants_of(part)))
        found = tests.own_results(events, targets, 0, [f"--test_env=VARIANTS={tests.variants_of(part)}"])
        if tests.VARIANTS in found:
            found[tests.VARIANTS]["variants"] = tests.variants_of(part)
        (self.folder / f"results-{part}-of-17.json").write_text(json.dumps(found))
        return tests.report(found)[0]

    def test_a_part_with_only_consumers_of_other_programs_keeps_the_first_division(self):
        rules = {f"//p:{i}": rule("_binary") for i in range(60)} | {"//q:test": rule("sh_test", "//p:1")}
        initial = [[f"//p:{i}" for i in range(30)], [f"//p:{i}" for i in range(30, 60)], ["//q:test"]]
        late = {1: 127, 2: 81, 3: "127+1200"}
        self.assertEqual(balance.divide(rules, initial, late, set()), initial)
        mine = [f"//q:{i}" for i in range(20)]
        initial[2] += mine
        after = balance.divide(rules | {label: rule("_binary") for label in mine}, initial, late, set())
        self.assertEqual(after[2], mine[:1])

    def test_the_test_that_needs_the_swap_never_moves(self):
        """Parts 1 to 3 have half as much swap as the others."""
        large = "//tests/ffi/large_values:large_values_test"
        self.rules[large] = rule("_binary")
        [first] = [part for part, labels in enumerate(self.plan(None)[1], 1) if large in labels]
        self.assertGreater(first, 3)
        parts = self.plan(first)[1]
        self.assertIn(large, parts[first - 1])
        self.assertLess(len(parts[first - 1]), 4)

    def roomy(self):
        """The parts that take nothing from the others have the most room, and each other part has some small programs."""
        prices = json.loads(balance.PRICES.read_text()) | {"units": {tests.COMMAND: 2500, tests.NAMES: 900}}
        prices["fixed"] = [100 if part in tests.VARIANTS_PARTS else 2500 for part in range(1, 18)]
        prices["fixed"][6] = 200  # so NAMES would leave part 7 if it could
        balance.PRICES.write_text(json.dumps(prices))
        costs = self.folder / "folders.json"
        costs.write_text("{}")
        enter(self, mock.patch.object(tests, "COSTS", costs))

    def alone(self, parts):
        return [label for part in tests.VARIANTS_PARTS for label in parts[part - 1]]

    def test_the_parts_that_take_nothing_get_whatever_needs_nothing_even_a_whole_verdict_test(self):
        self.roomy()
        listed, parts = self.plan(1)
        its = self.alone(parts)
        self.assertIn(tests.COMMAND, its)
        self.assertGreater(sum(label.startswith("//p") for label in its), 100)
        self.assertEqual(its.count(tests.VARIANTS), 4)
        self.assertIn(tests.NAMES, parts[6])
        verdicts = [self.verdict(part, labels) for part, labels in enumerate(parts, 1)]
        self.assertEqual([it for it in verdicts if not it.startswith("PASS")], [])
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(tests.counted(self.folder, listed), 0, said.getvalue())

    def leaves(self, crate):
        """Three programs and the verdict test come to need this crate. Nobody has to say so anywhere else."""
        self.roomy()
        before = self.alone(self.plan(1)[1])
        moved = [*[label for label in before if label.startswith("//p")][:3], tests.COMMAND]
        self.assertLessEqual({*moved}, {*before})
        for label in moved:
            self.rules[label]["ruleInput"].append(crate)
        after = self.alone(self.plan(1)[1])
        self.assertTrue({crate, *moved}.isdisjoint(after))
        self.assertGreater(sum(label.startswith("//p") for label in after), 100)

    def test_they_get_nothing_that_needs_a_crate_of_the_compiler_even_if_no_part_hands_it_over(self):
        """Such a crate isn't in shares.json. With the compiler's logic below it, it cost one part 27 processor minutes more."""
        crate = "//compiler/of/its:own"
        self.rules[crate] = rule("_library")
        self.assertNotIn(crate, tests.SHARES.read_text())
        self.leaves(crate)

    def test_they_get_nothing_that_needs_a_crate_which_others_hand_over(self):
        """This one isn't the compiler's."""
        shared = [label for group in json.loads(tests.SHARES.read_text()) for label in group]
        self.leaves(next(label for label in shared if not label.startswith(("//compiler", "//library/"))))

    def test_no_part_goes_on_if_one_of_the_two_prices_is_gone_or_no_number(self):
        text = (ROOT / "tools/ci/programs.json").read_text(encoding="utf-8")
        prices = json.loads(text)
        [two] = [price for price in prices["fixed"] if isinstance(price, dict)]
        self.assertEqual(two.keys(), {"processor", "clock"})
        balance.PRICES.write_text(text)
        self.assertEqual(Counter(chain(*self.plan(8)[1])), Counter(self.rules.keys()) + Counter({tests.VARIANTS: 3}))
        for name, good in list(two.items()):
            for bad in (None, str(good), [good], {}, float("nan")):
                with self.subTest(name, bad=bad), self.assertRaises((TypeError, ValueError)):
                    two[name] = bad
                    balance.PRICES.write_text(json.dumps(prices))
                    self.plan(8)
            del two[name]
            balance.PRICES.write_text(json.dumps(prices))
            with self.subTest(name, gone=True), self.assertRaises(KeyError):
                self.plan(8)
            two[name] = good

    def test_a_late_machine_keeps_a_target(self):
        for late in (1, 11, 12, 17):
            with self.subTest(late), contextlib.redirect_stdout(io.StringIO()) as said:
                listed, parts = self.plan(late)
                verdicts = [self.verdict(part, labels) for part, labels in enumerate(parts, 1)]
                self.assertEqual([it for it in verdicts if not it.startswith("PASS")], [])
                self.assertEqual(tests.counted(self.folder, listed), 0, said.getvalue())
                self.assertTrue(tests.gathered(self.folder)[1])

    def test_the_part_without_a_share_keeps_a_proof(self):
        """Its large programs need none, and a job whose receipts name no proof of its own is red."""
        self.without_proof(11)
        program, theorem = f"{tests.LONELY}:proved", f"{tests.LONELY}:theorem_test"
        self.rules[program] = rule("_binary")

        def faults(labels, *own):
            steps = [row("taken", "a.theorem"), *(row("made", label) for label in own if label in labels)]
            receipts.report(self.folder / "steps-11.json", 11, "success", steps, found := [])
            return found

        before = self.plan(None)[1]
        self.assertEqual(faults([self.large], program), ["no receipt says that this job made a proof"])
        self.assertEqual(faults(before[10], program), [])
        late = self.plan(11)[1]
        self.assertEqual(faults(late[10], program), [])
        self.assertLess(len(late[10]), len(before[10]))
        # With a theorem that costs nothing all its programs can go.
        self.rules[theorem] = rule("_theorem_test", f"{tests.LONELY}:crate")
        after = self.plan(11)[1]
        self.assertEqual(faults(after[10], theorem), [])
        self.assertNotIn(program, after[10])
        # It doesn't count if another part can hand over its crate.
        self.rules[theorem] = rule("_theorem_test", next(iter(json.loads(tests.SHARES.read_text())[0])))
        self.assertIn(program, self.plan(11)[1][10])

    def test_a_part_keeps_all_if_its_proof_is_in_doubt(self):
        self.without_proof(11)
        theorem, library, run = (f"{tests.LONELY}:{name}" for name in ("deep_theorem_test", "crate", "run_test"))
        # A cheaper library whose proof only others ask for doesn't count.
        self.rules[library] = rule("_library", proves_on_build=False)
        self.rules[theorem] = rule("_theorem_test", f"{tests.LONELY}:deep")
        prices = {"_binary": 100, "_theorem_test": 46, "_run_test": 46}
        balance.PRICES.write_text(json.dumps({"fixed": [100] * 17, "classes": prices, "units": {self.large: 0}}))
        with self.subTest("a library"):
            self.assertIn(theorem, self.plan(11)[1][10])
        # The only proof can be that of a manual program, which a test needs. Nothing says so of the test itself.
        del self.rules[theorem]
        self.rules[run] = rule("_run_test", f"{tests.LONELY}:hidden")
        hidden = rule("_binary") | {"name": f"{tests.LONELY}:hidden"}
        with self.subTest("a test"):
            self.assertIn(run, self.plan(11, [hidden])[1][10])
