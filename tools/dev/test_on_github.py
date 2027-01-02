#!/usr/bin/env python3
"""tools/ci/tests.py divides the tests over the machines and records each failure. ./dev test shows the first."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from collections import Counter
from itertools import chain, permutations, product
from pathlib import Path
from unittest import mock

import merge
import on_github
from contexts import inside
from on_github import tests as upstream
from shards_for_tests import event, kept, line, logs, passed_events, variant_shards
from shards_for_tests import summary as all_shards

WEIGHTS = {f"//{folder}:{name}_test": weight for folder in "abcdefg" for name, weight in (("x", 1), ("y", 10), ("z", 3))}
LOG = "\n".join(
    f"test (1)\tGet its compiler\t2027-01-01T00:00:00.1Z {line}" for line in ("Stage 3", "error: no such name", " --> a.rt:3")
)


def summary(label, status="PASSED"):
    return {"id": {"testSummary": {"label": label}}, "testSummary": {"overallStatus": status, "totalRunDurationMillis": "1200"}}


def completed(label, **result):
    return {"id": {"targetCompleted": {"label": label}}, "completed": result}


def rule(kind, *tags):
    return {"ruleClass": kind, "attribute": [{"name": "name", "stringValue": "x"}, {"name": "tags", "stringListValue": [*tags]}]}


IN_MEMORY = mock.Mock(options=("--sandbox_base=/a",), said=lambda *_: ["how full it was"])


class OnGithub(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log, self.events = Path(folder.name) / "a log", Path(folder.name) / "events.json"
        self.log.write_text("\n".join(f"line {n}" for n in range(100)))

    def found(self, *events, ended=0, **more):
        lines = [event if isinstance(event, bytes) else json.dumps(event).encode() for event in events]
        self.events.write_bytes(b"\n".join(lines))
        targets = {"//a:x_test": "PASSED", "//a:y_test": "PASSED", **{f"//a:{name}": status for name, status in more.items()}}
        return upstream.results(self.events, targets, ended)

    def shown(self, found, passed=True, whole=True, log=LOG):
        return "\n".join(on_github.verdict(passed, whole, found, "at abc", lambda: log))

    def test_each_test_is_in_one_part(self):
        alone = [{"//b:x_test", "//f:y_test"}, {"//f:y_test", "//c:z_test"}, set()]  # one is in two of them
        for parts in (4, 5, 7, 40):
            found = [upstream.part_of(WEIGHTS, alone, part, parts) for part in range(1, parts + 1)]
            self.assertEqual(sorted(chain(*found)), sorted(WEIGHTS))
            self.assertEqual(found[:3], [["//b:x_test"], ["//c:z_test", "//f:y_test"], []])
            for folder in ({label for label in WEIGHTS if label[2] == f}.difference(*alone) for f in "abcdefg"):
                self.assertEqual(sum(not folder.isdisjoint(part) for part in found), 1, "a folder was cut in two")
        with self.assertRaisesRegex(SystemExit, "too few"):
            upstream.part_of(WEIGHTS, alone, 1, 3)
        for missing in (upstream.LONG[-1], upstream.NAMES):
            required = {*upstream.COMPILERS, *upstream.LONG, *upstream.NEED_MODULES}
            rules = {label: rule("_run_test") for label in required - {missing}}
            with mock.patch.multiple(upstream, all_targets=mock.Mock(return_value=rules), features=set, query=lambda _: []):
                self.assertIn(f"{missing} is no target any more", upstream.main(1, 20))

    def grouped(self, folders, parts=17, costs=None, sharing=True):
        """The parts of a full run with these folders of three targets each, besides the compilers and the longest tests."""
        needed = {compiler: {compiler, f"{compiler}_verdict_test"} for compiler in upstream.COMPILERS}
        labels = {f"{folder}:{name}_test" for folder in folders for name in "xyz"}
        labels.update(upstream.LONG, [upstream.NAMES], *needed.values())
        costs_file = self.log.parent / "folders.json"
        costs_file.write_text(json.dumps(costs or {}))
        with mock.patch.object(upstream, "COSTS", costs_file):
            found = upstream.groups(labels, needed, parts, sharing)
        self.assertEqual(Counter(chain(*found)), Counter(labels) + Counter({upstream.VARIANTS: 3} if parts > 1 else {}))
        self.assertEqual(len(found), parts)
        for folder in folders:
            self.assertEqual(
                sum(any(label.startswith(folder + ":") for label in part) for part in found), 1, "a folder was cut in two"
            )
        if parts > 1:
            for part in upstream.VARIANTS_PARTS:  # whose tests take no proof from another part
                others = set(found[part - 1]) - {upstream.VARIANTS, upstream.NAMES, upstream.OTHER_MODULE}
                self.assertTrue(all(label.startswith(upstream.BESIDE) for label in others), part)
        return found

    def test_every_target_is_in_one_part_whatever_the_costs_say(self):
        folders = [f"//p{i:03}" for i in range(333)] + [f"{upstream.BESIDE}p{i:03}" for i in range(100)]
        self.assertEqual(len(self.grouped(folders, 1)), 1)
        for parts in (12, 17, 40):
            for costs in (
                {},
                {folder: i * i % 900 for i, folder in enumerate(folders)},
                {"//gone": 10**6},
                {folders[3]: 10**6},
                {folders[-3]: 10**6},
                {upstream.VARIANTS: 10**6},
                dict.fromkeys((*upstream.COMPILERS, *upstream.LONG[1:]), 10**6),
                {**dict.fromkeys(folders[:40], 10**5), upstream.VARIANTS: 1},
            ):
                for some, sharing in product((folders, folders[:1], []), (True, False)):
                    found = self.grouped(some, parts, costs, sharing)
                    self.assertEqual(sum(not part.isdisjoint(upstream.COMPILERS) for part in map(set, found)), 3)
        with self.assertRaisesRegex(SystemExit, "too few"):
            self.grouped(folders, 11)
        for n in (0, 18):
            with self.assertRaisesRegex(SystemExit, f"part {n} is outside 1 to 17"):
                upstream.group_of([], {}, n, 17, True)

    def test_the_parts_of_the_longest_test_get_folders_that_need_only_the_library_if_they_have_room(self):
        folders = [f"//p{i:03}" for i in range(200)] + [f"{upstream.BESIDE}p{i:03}" for i in range(200)]
        costs = dict.fromkeys(folders, 100)
        for quarter, gets in ((0, True), (1500, True), (10**5, False)):
            found = self.grouped(folders, costs=costs | {upstream.VARIANTS: quarter})
            for part in upstream.VARIANTS_PARTS:
                self.assertEqual(any(label.startswith(upstream.BESIDE) for label in found[part - 1]), gets, (quarter, part))
        sizes = [len(self.grouped(folders, costs=costs | {upstream.VARIANTS: quarter})[3]) for quarter in (0, 800, 1600)]
        self.assertGreater(sizes[0], sizes[1])
        self.assertGreater(sizes[1], sizes[2])

    def test_without_sharing_a_whole_compiler_leaves_no_room_for_other_folders(self):
        folders = [f"//p{i:03}" for i in range(400)]
        whole = [{compiler, f"{compiler}_verdict_test"} for compiler in upstream.COMPILERS]
        self.assertEqual([set(part) for part in self.grouped(folders, sharing=False)[:3]], whole)
        for part, its in zip(self.grouped(folders)[: len(whole)], whole):
            self.assertLess(its, set(part))

    def test_the_folder_that_lets_nothing_run_beside_it_has_its_part(self):
        folders = [upstream.LONELY, *(f"//p{i:04}" for i in range(1500))]
        costs = {upstream.LONELY: 9000}
        load = {}
        for sharing in (True, False):
            found = self.grouped(folders, costs=costs, sharing=sharing)
            part = found[upstream.LONELY_PART - 1]
            self.assertTrue(any(label.startswith(f"{upstream.LONELY}:") for label in part))
            load[sharing] = len(part)
        self.assertGreater(load[True], load[False], "without sharing it takes time that others spend on tests")
        self.assertEqual(load[False], 3, "it costs more than any other part has")

    def test_the_parts_with_a_whole_compiler_get_more_disk_and_less_swap(self):
        workflow = (upstream.RATTLE.parent / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        parts = [n for n, part in enumerate(self.grouped([]), 1) if not set(part).isdisjoint(upstream.COMPILERS)]
        parts = json.dumps(parts, separators=(",", ":"))
        self.assertIn(f"make-room ${{{{ contains(fromJSON('{parts}'), matrix.part) && 16 || 32 }}}}", workflow)

    def test_only_the_mode_of_a_sharing_run_gives_its_groups(self):
        rules = dict.fromkeys([*upstream.COMPILERS, *upstream.LONG, *upstream.NEED_MODULES], rule("_run_test"))
        for flags, sharing in (([upstream.SHARING], True), ([], False), (["--define=checked=share"], False)):
            chosen = mock.Mock(side_effect=InterruptedError)
            with (
                self.subTest(flags=flags),
                mock.patch.multiple(upstream, all_targets=lambda _: rules, features=set, users=lambda _: {}, group_of=chosen),
                self.assertRaises(InterruptedError),
            ):
                upstream.main("2", "17", *flags)
            self.assertEqual(chosen.call_args.args[2:], (2, 17, sharing))

    def test_what_needs_a_machine_of_its_own_has_one(self):
        found = self.grouped([f"//p{i:03}" for i in range(50)])
        variants, names = upstream.VARIANTS, upstream.NAMES
        self.assertEqual([n for n, part in enumerate(found, 1) if variants in part], [4, 7, 9, 10])
        self.assertEqual([found[n - 1] for n in (4, 9, 10)], [[variants]] * 3)
        self.assertEqual(found[6], [names, upstream.OTHER_MODULE, variants])
        for n, test in ((5, upstream.COMMAND), (6, upstream.FIRST_PROGRAM), (8, upstream.PROGRAMS)):
            self.assertIn(test, found[n - 1])

    def test_large_folders_go_where_there_is_room_and_neighbors_stay_together(self):
        folders = [f"//p{i:03}" for i in range(400)]
        found = self.grouped(folders, costs={"//p000": 4000, "//p001": 4000, upstream.COMMAND: 3000})
        [first], [second] = ([n for n, part in enumerate(found) if f"{name}:x_test" in part] for name in folders[:2])
        self.assertNotEqual(first, second)
        self.assertFalse([label for n in (first, second) for label in found[n] if label.startswith(("//p1", "//p2", "//p3"))])
        small = [[label.split(":")[0] for label in part if label.startswith("//p")] for part in found]
        small = [sorted(set(part) - {"//p000", "//p001"}) for part in small]
        self.assertEqual(sorted(chain(*small)), list(chain(*small)), "neighbors are in one part or in two that follow each other")

    def test_the_file_of_costs_names_targets_and_folders_that_exist(self):
        rattle = upstream.RATTLE
        for name, seconds in json.loads(upstream.COSTS.read_text(encoding="utf-8")).items():
            self.assertTrue((rattle / name.removeprefix("//").partition(":")[0] / "BUILD.bazel").is_file(), name)
            self.assertGreater(seconds, 0)

    def test_four_machines_share_variants_and_run_all_other_targets_once(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.log.parent)
        rules = dict.fromkeys(
            (
                *upstream.COMPILERS,
                *upstream.LONG,
                upstream.NAMES,
                f"{upstream.LONELY}:x_test",
                *(f"//p{i}:test" for i in range(60)),
            ),
            rule("_run_test"),
        )
        users = {compiler: {compiler} for compiler in upstream.COMPILERS}
        variants = upstream.VARIANTS
        runs = []

        def bazel(command, **_):
            labels = Path("targets").read_text().split()
            runs.append((labels, [word for word in command if word.startswith("--test_env=VARIANTS=")]))
            every = passed_events(".", runs[-1][1][0].rpartition("=")[2]) if variants in labels else []
            every += [summary(label) for label in labels if label != variants]
            Path("events.json").write_text("\n".join(map(json.dumps, every)))
            return mock.Mock(returncode=0)

        with (
            mock.patch.multiple(upstream, all_targets=lambda _: rules, features=set, users=lambda _: users),
            mock.patch.object(upstream.subprocess, "run", bazel),
            mock.patch.object(upstream.proof_costs, "Watch", return_value=None),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            for part in range(1, 18):
                self.assertFalse(upstream.main(str(part), "17"))
        self.assertEqual(sorted(chain.from_iterable(labels for labels, _ in runs)), sorted([*rules, *[variants] * 3]))
        self.assertEqual(
            [options for labels, options in runs if variants in labels], [[f"--test_env=VARIANTS={i}/4"] for i in range(1, 5)]
        )
        self.assertFalse([options for labels, options in runs if variants not in labels and options])
        found, whole = upstream.gathered(".")
        self.assertTrue(whole)
        self.assertEqual(found.keys(), rules.keys())
        self.assertEqual(found[variants]["status"], "PASSED")
        self.assertEqual(found[variants]["seconds"], 4.8)
        self.assertEqual(set(found[variants]["shares"]), {"1/4", "2/4", "3/4", "4/4"})
        for share, part in enumerate(upstream.VARIANTS_PARTS, 1):  # the times of each program, for costs.py
            self.assertEqual(Path(f"variants-{part}.log").read_text().splitlines(), logs(f"{share}/4"))
        self.main(variants)
        self.assertFalse(any(word.startswith("--test_env=VARIANTS=") for word in self.ran.call_args[0][0]))

    def test_only_named_targets_allow_a_choice_of_variants(self):
        for part, parts in (("1", "1"), ("1", "17"), *((str(n), "17") for n in upstream.VARIANTS_PARTS)):
            for setting in ("--test_env=VARIANTS", "--test_env=VARIANTS=1/3"):
                self.assertIn("set VARIANTS themselves", upstream.main(part, parts, setting))
        self.main(upstream.VARIANTS, "--test_env=VARIANTS=1/3")
        self.assertIn("--test_env=VARIANTS=1/3", self.ran.call_args[0][0])

    def test_nobody_can_ask_for_a_step_without_module_files(self):
        for part, parts, *named in (("1", "1", upstream.VARIANTS), ("1", "1"), ("2", "17"), ("rest", "found")):
            for more in ([], ["--define=checked=run"]):
                words = [*more, "--define=unfiled=//compiler/resolve:resolve", *named]
                self.assertIn("leave out module files", upstream.main(part, parts, *words))

    def shares(self, *results):
        """Writes one part's results for each, and gathers them."""
        for file in self.log.parent.glob("results-*.json"):
            file.unlink()
        for number, result in enumerate(results, 1):
            (self.log.parent / f"results-{number}-of-{len(results)}.json").write_text(json.dumps(result))
        return upstream.gathered(self.log.parent)

    def test_the_log_of_every_shard_of_variants(self):
        second, other, again, first = (
            event(self.log.parent, f"program {shard}", shard, attempt=attempt)
            for shard, attempt in ((2, 1), (3, 1), (2, 2), (1, 1))
        )
        other["id"]["testResult"]["label"] = "//other:test"
        del first["id"]["testResult"]["run"], first["id"]["testResult"]["shard"]  # as if the test had only one
        self.found(second, other, again, first)
        found = [((1, 2, 1), ["program 2"]), ((1, 2, 2), ["program 2"]), ((1, 1, 1), ["program 1"])]
        self.assertEqual(list(upstream.variant_logs(self.events)), found)

    def own(self, events, share="", ended=0):
        """The results of variants_test as a command for that share reads them."""
        self.events.write_text("\n".join(map(json.dumps, events)))
        options = [f"--test_env=VARIANTS={share}"] if share else []
        return upstream.own_results(self.events, {upstream.VARIANTS: "PASSED"}, ended, options)

    def test_a_shard_that_ran_twice_stands_in_for_no_other(self):
        """Bazel says that the test passed. Each reader of its events or of the results has to see what is missing."""
        variants, other = upstream.VARIANTS, {upstream.OTHER_MODULE: {"status": "PASSED"}}
        first, second, third, fourth, whole = passed_events(self.log.parent, "1/4")
        third_by_name = json.loads(json.dumps(second))
        third_by_name["id"]["testResult"]["shard"] = 3
        for shards, wrong in (
            ((first, second, third, fourth), ""),
            ((first, second, second, fourth), "shard 2 of run 1 is there 2 times"),
            ((first, second, third_by_name, fourth), "shard 3 of run 1 says that it is 2 of 4"),
            ((first, second, fourth), "shard 3 of 4 didn't run in run 1"),
            ((), "no shard has a log"),
        ):
            good = not wrong
            found = self.own([*shards, whole], "1/4")
            self.assertEqual(found[variants]["status"], "PASSED" if good else "INCOMPLETE")
            self.assertEqual(found[variants].get("log", [""])[0], wrong)
            # Nor does a file of results pass that calls it good.
            stored = [{"status": "PASSED", "variants": f"{n}/4", "shards": kept(f"{n}/4")} for n in range(1, 5)]
            stored[0] = {"status": "PASSED", "variants": "1/4", "shards": found[variants].get("shards", [])}
            self.assertEqual(self.shares(*({variants: share} for share in stored), other)[1], good)
            self.assertEqual(upstream.rest(self.log.parent), 0 if good else "error: not every part has results")

    def test_each_result_keeps_what_its_target_needs_and_bazels_word_has_to_be_that(self):
        needed = {upstream.NAMES: "PASSED", "//a:lib": "BUILT", "//a:wide": upstream.NOT_RUN}
        built = [completed(label, success=True) for label in needed]
        for word in ("PASSED", "PASSED part", "BUILT", upstream.NOT_RUN, "FAILED", "FLAKY"):
            self.events.write_text("\n".join(map(json.dumps, [*built, summary(upstream.NAMES, word)])))
            found = upstream.own_results(self.events, needed, 0)
            self.assertEqual({label: result["hoped"] for label, result in found.items()}, needed)
            self.assertEqual(upstream.report(found)[0].startswith("PASS"), word == "PASSED", word)
            *shards, _ = passed_events(self.log.parent)
            found = self.own([*shards, all_shards(status=word)])
            self.assertEqual(upstream.report(found)[0].startswith("PASS"), word == "PASSED", word)
        # A test that Bazel only built has no result.
        self.events.write_text("\n".join(map(json.dumps, built)))
        self.assertEqual(upstream.report(upstream.own_results(self.events, needed, 0))[1:], [f"- NO RESULT: `{upstream.NAMES}`"])

    def test_a_shard_that_failed_says_so_first(self):
        first, second = passed_events(self.log.parent, "1/4")[:2]
        second["testResult"]["status"] = "FAILED"
        found = self.own([first, second, all_shards(status="FAILED")], "1/4", 3)[upstream.VARIANTS]
        self.assertEqual((found["status"], found["log"][0]), ("FAILED", "== shard 2"))

    def test_one_named_program_leaves_shards_empty(self):
        for finished, wrong in (
            (["hello"], ""),
            ([], "hello didn't run in run 1"),
            (["boxes"], "hello didn't run in run 1"),
            (["boxes", "hello"], "boxes ran in run 1, and wasn't asked for"),
        ):
            said = [line("hello", shard, 4, *finished * (shard == 1)) for shard in range(1, 5)]
            shards = [event(self.log.parent, it, shard) for shard, it in enumerate(said, 1)]
            found = self.own([*shards, all_shards()], "hello")
            self.assertEqual(found[upstream.VARIANTS].get("log", [""])[0], wrong)
            # Nor does ./dev test believe such a result if it is called good.
            self.assertEqual(self.shares({upstream.VARIANTS: found[upstream.VARIANTS] | {"status": "PASSED"}})[1], not wrong)

    def test_shards_of_another_share_than_the_one_that_was_asked_for(self):
        events = passed_events(self.log.parent, "1/4")
        for share in ("2/4", "1/1", "hello"):
            [said] = self.own(events, share)[upstream.VARIANTS]["log"]
            self.assertEqual(said, f"these are the shards of 1/4 in 4, and not of {share} in 4")
        [said] = self.own([*events[:-1], all_shards(shards=5)], "1/4")[upstream.VARIANTS]["log"]
        self.assertEqual(said, "these are the shards of 1/4 in 4, and not of 1/4 in 5")

    def test_a_run_of_the_whole_test_has_each_program_of_the_script(self):
        events = passed_events(self.log.parent)
        self.assertEqual(self.own(events, "1/1")[upstream.VARIANTS]["status"], "PASSED")
        self.assertEqual(self.own(events)[upstream.VARIANTS]["status"], "PASSED")
        more = [*variant_shards.programs(), "new"]
        with mock.patch.object(variant_shards, "programs", lambda: more):
            self.assertEqual(self.own(events)[upstream.VARIANTS]["log"], ["new didn't run in run 1"])

    def test_a_run_or_an_attempt_that_bazel_counted_and_left_no_log_of(self):
        once = passed_events(self.log.parent, "1/4")[:-1]
        twice = [event(self.log.parent, said, shard, run=2) for shard, said in enumerate(logs("1/4"), 1)]
        silent = json.loads(json.dumps(once[1]))
        silent["id"]["testResult"]["attempt"] = 2
        del silent["testResult"]["testActionOutput"]
        for events, runs, wrong in (
            ([*once, *twice], 2, ""),
            (once, 2, "shard 1 of 4 didn't run in run 2"),
            (twice, 2, "shard 1 of 4 didn't run in run 1"),
            ([*once, silent], 1, "shard 2 of run 1 doesn't say what it finished"),
            (once, 0, "Bazel doesn't say how many runs there were"),
        ):
            found = self.own([*events, all_shards(runs)], "1/4")[upstream.VARIANTS]
            self.assertEqual(found.get("log", [""])[0], wrong)

    def test_what_bazels_options_ask_for(self):
        for options, share in (
            ([], "1/1"),
            (["--test_env=VARIANTS=2/4", "--test_env=VARIANTS=hello boxes"], "hello boxes"),
            (["--test_env=VARIANTS="], "1/1"),
            (["--test_env=VARIANTS_PARTS=3", "--test_env=OTHER=VARIANTS"], "1/1"),
            (["--test_env=VARIANTS"], "cat"),
        ):
            with mock.patch.dict(os.environ, VARIANTS="cat"):
                self.assertEqual(variant_shards.asked_for(options), share)

    def test_all_shares_of_variants_must_run_and_pass(self):
        variants, other = upstream.VARIANTS, {upstream.OTHER_MODULE: {"status": "PASSED"}}
        good = [{variants: {"status": "PASSED", "variants": f"{i}/4"}} for i in range(1, 5)]
        found, whole = self.shares(*good, other)
        self.assertTrue(whole)
        self.assertEqual(found[variants]["status"], "PASSED")
        for i in range(4):
            for status in ("FAILED", "TIMEOUT", "NO RESULT"):
                bad = {variants: {"status": status, "variants": f"{i + 1}/4"}}
                found, whole = self.shares(*good[:i], bad, *good[i + 1 :], other)
                self.assertTrue(whole)
                self.assertEqual(found[variants]["status"], status)

    def test_no_pass_can_stand_in_for_another_share(self):
        variants, other = upstream.VARIANTS, {upstream.OTHER_MODULE: {"status": "PASSED"}}
        good = [{variants: {"status": "PASSED", "variants": f"{i}/4"}} for i in range(1, 5)]
        whole_test = {variants: {"status": "PASSED"}}
        half = {variants: {"status": "PASSED", "variants": "1/2"}}
        for instead in (other, good[0], good[1], whole_test, half):
            self.assertFalse(self.shares(*good[:3], instead)[1])
            self.assertEqual(upstream.rest(self.log.parent), "error: not every part has results")
        self.assertFalse(self.shares(*good, good[2])[1], "a share that ran twice")

    def test_the_failures_of_all_shares_keep_their_logs(self):
        one = {"status": "TIMEOUT", "variants": "1/4", "log": ["first"], "seconds": 6.2}
        two = {"status": "FAILED", "variants": "2/4", "log": ["second"], "stack": ["overflow"], "seconds": 3.1}
        three = {"status": "PASSED", "variants": "3/4", "seconds": 1.0}
        for some in ((one, two, three), (three, two, one)):
            result = upstream.all_variants(some)
            self.assertEqual(result["status"], "TIMEOUT")
            self.assertEqual(result["log"], ["== variants 1/4 (TIMEOUT)", "first", "== variants 2/4 (FAILED)", "second"])
            self.assertEqual(result["stack"], ["== variants 2/4 (FAILED)", "overflow"])
            self.assertEqual(result["seconds"], 10.3)
            self.assertEqual(result["shares"], {"1/4": one, "2/4": two, "3/4": three})
        missing = {"variants": "1/4", "status": "NO RESULT"}
        self.assertEqual(upstream.all_variants([missing, {"variants": "2/4", "status": "FAILED"}])["status"], "FAILED")
        self.assertNotIn("seconds", upstream.all_variants([missing, two]))

    def test_a_share_twice_still_shows_the_concrete_failure(self):
        variants = upstream.VARIANTS
        found, whole = self.shares(*({variants: {"status": status, "variants": "1/4"}} for status in ("FAILED", "NO RESULT")))
        self.assertFalse(whole)
        self.assertEqual(found[variants]["status"], "FAILED")

    def test_the_stack_of_a_split_test_fits_the_preview(self):
        variants = upstream.VARIANTS
        first = {"status": "FAILED", "variants": "1/4", "log": ["first"], "stack": [str(i) for i in range(25)]}
        second = {"status": "TIMEOUT", "variants": "2/4", "log": ["second"]}
        others = [{"status": "PASSED", "variants": f"{i}/4"} for i in (3, 4)]
        found, whole = self.shares(*({variants: share} for share in (second, first, *others)))
        self.assertTrue(whole)
        self.assertEqual(found[variants]["shares"], {share["variants"]: share for share in (first, second, *others)})
        self.assertIn("second", found[variants]["log"])
        found.update({f"//z:t{i}": {"status": "FAILED"} for i in range(8)})
        lines = on_github.verdict(False, whole, found, "at abc", lambda: LOG, "test (4) failure")
        # Running, Again and All of it are outside verdict().
        self.assertEqual(len(lines) + 3, 40)
        self.assertEqual(lines[-25], "== variants 1/4 (FAILED)")
        self.assertEqual(lines[-6:], ["...", "20", "21", "22", "23", "24"])

    def test_whole_and_earlier_runs_have_one_variants_result(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.log.parent)
        variants = upstream.VARIANTS
        known = {
            "all_targets": lambda _: {variants: rule("_run_test")},
            "features": set,
            "COMPILERS": (),
            "LONG": (variants,),
            "NEED_MODULES": {variants},
        }
        with (
            mock.patch.multiple(upstream, **known),
            mock.patch.object(upstream.sandboxes, "for_machine", return_value=None),
            mock.patch.object(upstream.proof_costs, "Watch", return_value=None),
            mock.patch.object(upstream.subprocess, "run", return_value=mock.Mock(returncode=1)) as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(upstream.main("1", "1"))
        self.assertEqual(Path("targets").read_text(), variants)
        self.assertFalse(any(word.startswith("--test_env=VARIANTS") for word in run.call_args[0][0]))
        found, whole = upstream.gathered(".")
        self.assertTrue(whole)
        self.assertEqual(found[variants], {"status": "NO RESULT", "hoped": "PASSED"})
        Path("results-1-of-1.json").rename("results-1-of-2.json")
        Path("results-2-of-2.json").write_text(json.dumps({upstream.OTHER_MODULE: {"status": "PASSED"}}))
        self.assertTrue(upstream.gathered(".")[1])

    def test_one_bazel_with_everything_misses_no_target(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.log.parent)
        rules = {label: rule("_run_test") for label in ("//a:x_test", "//b:y_test")}
        known = {
            "all_targets": lambda _: rules,
            "features": set,
            "query": lambda _: [],
            "COMPILERS": (),
            "LONG": (),
            "NEED_MODULES": set(),
            "groups": lambda labels, _, parts, sharing: [sorted(labels)] if parts == 1 else [[label] for label in sorted(labels)],
        }
        for parts, ran, sandbox in (
            (1, ["//a:x_test", "//b:y_test"], IN_MEMORY),
            (1, ["//a:x_test"], None),
            (2, ["//a:x_test"], IN_MEMORY),
        ):

            def bazel(command, ran=ran, **_):
                self.assertEqual(Path("events.json").read_bytes(), b"")  # so nothing of an earlier Bazel is counted
                Path("events.json").write_text("\n".join(json.dumps(summary(label)) for label in ran))
                self.command = command
                return mock.Mock(returncode=0)

            with (
                mock.patch.multiple(upstream, **known),
                mock.patch.object(upstream.subprocess, "run", bazel),
                mock.patch.object(upstream.sandboxes, "for_machine", return_value=sandbox) as memory,
            ):
                red = upstream.main(1, parts)
            self.assertEqual(memory.called, parts == 1)
            self.assertEqual(IN_MEMORY.options[0] in self.command, parts == 1 and sandbox is not None)
            asked = Path("targets").read_text().split()
            self.assertEqual(asked, [*rules] if parts == 1 else ["//a:x_test"])
            self.assertEqual({*upstream.EVERYTHING} <= {*self.command}, parts == 1)
            defined = [word for word in self.command if word.startswith("--define")]
            self.assertEqual(defined, [upstream.TOGETHER] * (parts == 1))  # nobody would compare the twins of a part
            self.assertEqual(red, asked != ran)
            if parts == 1:
                found, whole = upstream.gathered(".")
                self.assertEqual((sorted(found), whole), ([*rules], True))
                self.assertEqual(found["//b:y_test"]["status"], "PASSED" if len(ran) == 2 else "NO RESULT")
                Path("results-1-of-1.json").unlink()
        self.main("//a:x_test")
        self.assertTrue({*upstream.EVERYTHING}.isdisjoint(self.ran.call_args[0][0]))  # a trial's machine is small
        self.assertIn(upstream.PIPELINED, upstream.EVERYTHING)
        self.assertEqual(upstream.EVERYTHING.count("--nobuild_runfile_links"), 1)
        self.assertNotIn("--nobuild_runfile_manifests", upstream.EVERYTHING)  # local tests need their manifests

    def test_a_machine_that_needs_the_memory_for_the_build(self):
        with (
            mock.patch.object(upstream.sandboxes.os, "sysconf", side_effect=[128 * 2**18, 4096, 256 * 2**18, 4096]),
            mock.patch.object(upstream.sandboxes, "Sandboxes", return_value=IN_MEMORY) as memory,
        ):
            self.assertIsNone(upstream.sandboxes.for_machine())
            memory.assert_not_called()
            self.assertIs(upstream.sandboxes.for_machine(), IN_MEMORY)

    def test_the_sandboxes_in_memory(self):
        ran, folder = [], mock.MagicMock()
        folder.is_mount.side_effect = [False, True]
        room = {"f_blocks": 100, "f_bavail": 60, "f_files": 1000, "f_favail": 900, "f_ffree": 900}
        self.events.write_text("fine")
        with (
            mock.patch.object(upstream.sandboxes.subprocess, "run", lambda command, check: ran.append(command)),
            mock.patch.object(upstream.sandboxes.os, "statvfs", lambda _: mock.Mock(**room)),
            mock.patch.object(upstream.sandboxes, "EVERY", 60),
        ):
            memory = upstream.sandboxes.Sandboxes(folder)
            self.assertEqual([command[:2] for command in ran], [["sudo", "mkdir"], ["sudo", "mount"]])
            self.assertIn(f"size={upstream.sandboxes.GIB}g,", ran[1][5])
            self.assertTrue(memory.options[1].endswith("delete_idle_threads=0"))  # so no old one stays there
            self.assertEqual(memory.options[2], f"--test_tmpdir={upstream.sandboxes.TESTS}")
            memory.look()
            room.update(f_bavail=90)
            memory.look()  # what counts is the fullest moment
            [line] = memory.said(1, self.events)
            self.assertIn("used up to 40% of 64 GiB and 100 files and links (10%)", line)
            room.update(f_blocks=0, f_files=0)
            self.events.unlink()
            self.assertEqual(memory.said(1, self.events), [line])
            room.update(f_blocks=100, f_files=1000)
            with mock.patch.object(upstream.sandboxes.os, "statvfs", side_effect=OSError("no longer mounted")):
                self.assertEqual(memory.said(1, self.events.parent), [line])
            self.events.write_text(f"first\ncp: {upstream.sandboxes.FULL}\nlast")
            self.assertIn("run out of space", memory.said(1, self.events)[0])
            self.assertEqual(memory.said(0, self.events), [line])
            self.events.write_text("fine")
            again = upstream.sandboxes.Sandboxes(folder)  # the second Bazel of the job
            self.assertEqual(len(ran), 2)
            room.update(f_bavail=1)
            self.assertIn("run out of space", again.said(1, self.events)[0])
            room.update(f_bavail=90, f_favail=1, f_ffree=1)
            lines = memory.said(1, self.events)
            self.assertIn("run out of space", lines[0])
            self.assertIn("40% of 64 GiB and 999 files and links (100%)", lines[0])

    def test_when_bazel_dies(self):
        words = "Bazel ended with exit status {} and left {} targets without a result. The log has its last words"
        for status, events, lost in ((37, [], 2), (1, [], 2), (137, [summary("//a:x_test")], 1)):
            said = upstream.report(self.found(*events, ended=status))
            self.assertTrue(said[0].startswith("FAIL 2 targets: "))
            self.assertEqual(said[1:], [words.format(status, lost), f"- EXIT CODE {status}: `bazelisk test`"])
        # But if it only couldn't build some, or a test failed, each has its name.
        for status in (1, 3):
            said = upstream.report(self.found(summary("//a:x_test"), ended=status))
            self.assertEqual(said[1:], ["- NO RESULT: `//a:y_test`", f"- EXIT CODE {status}: `bazelisk test`"])

    def test_a_machine_of_our_own(self):
        with mock.patch.object(on_github, "started", side_effect=SystemExit) as started:
            for words, fields in (
                (["--machine=big"], ["targets=", "machine=big"]),
                (["--machine=big", "--norun_validations", "//compiler"], ["targets=--norun_validations //compiler", "machine=big"]),
                (["//compiler"], ["targets=//compiler"]),
                (["--proof-times=on"], ["targets=", "proof_times=on"]),
            ):
                with self.assertRaises(SystemExit):
                    on_github.test(*words)
                started.assert_called_with("tests.yml", *fields)

    def test_a_test_that_no_machine_ran_is_no_pass(self):
        """A part without AVX-512 leaves some, and the last job runs them. If its results are gone, nobody knows how that went. What
        an earlier attempt of it kept doesn't count: this time another part can have left them, or none."""
        label, left = "//a:x_test", {"status": upstream.NOT_RUN}
        good, bad, lost = {"status": "PASSED"}, {"status": "FAILED"}, [f"  NO RESULT: {label}"]
        passes, whole = "PASS 2 targets: 2 PASSED, ", "FAIL 2 targets: "
        for green, part, uploads, first, others in (  # when the last job kept what, and it went from :10 to :40
            (True, left, [("30", {label: good})], passes, []),
            (True, left, [], whole, lost),
            (True, left, [("30", {"//b:y_test": good})], whole, lost),
            (False, left, [], "FAIL, though no target did, of 2 targets: ", []),  # the last job didn't get to them
            (True, left, [("30", {label: bad})], whole, []),
            (True, left, [("09", {label: good})], whole, lost),
            (True, good, [("09", {label: bad})], passes, []),
            (True, left, [("09", {label: bad}), ("30", {label: good})], passes, []),
            (True, left, [("30", {label: bad}), ("09", {label: good})], whole, []),
            (True, left, [("30", {label: good}), ("30", {label: bad})], whole, lost),
        ):
            last = {"id": 1, "name": "all tests", "started_at": "2027-01-01T00:10:00Z", "completed_at": "2027-01-01T00:40:00Z"}
            of_run = {"run_attempt": 2, "head_sha": "abc"}
            last |= {"run_id": 7, **of_run}
            kept = [
                {"id": number, "name": upstream.REST, "created_at": f"2027-01-01T00:{made}:00Z"}
                for number, (made, _) in enumerate(uploads)
            ]

            listed = {"jobs": [last], "artifacts": kept}

            def github(*command, part=part, listed=listed, of_run=of_run):
                if command[:2] == ("gh", "api"):
                    asked = command[-1].partition("?")[0].partition("actions/runs/7")[2]
                    if not asked:
                        return json.dumps({"id": 7, **of_run, "status": "completed", "conclusion": "failure"})
                    asked = {"/jobs": "jobs", "/artifacts": "artifacts"}[asked]
                    return json.dumps([{asked: listed[asked], "total_count": len(listed[asked])}])
                if command[:3] != ("gh", "run", "download"):
                    return ""
                self.assertEqual(command[command.index("--pattern") + 1], "part-[0-9]*")  # so none of those by its name
                folder = Path(command[command.index("--dir") + 1])
                for number, found in ((1, {label: part}), (2, {"//b:y_test": good})):
                    (folder / f"part-{number}").mkdir()
                    (folder / f"part-{number}/results-{number}-of-2.json").write_text(json.dumps(found))
                return ""

            def zipped(number, uploads=uploads):
                packed = io.BytesIO()
                with zipfile.ZipFile(packed, "w") as file:
                    file.writestr("results-rest-of-1.json", json.dumps(uploads[number][1]))
                return packed.getvalue()

            said = io.StringIO()
            with (
                mock.patch.object(on_github, "started", return_value=(green, "7", "the run", "at abc")),
                mock.patch.multiple(on_github, run=github, tried=github, downloaded=zipped),
                mock.patch.object(merge, "run", github),
                contextlib.redirect_stdout(said),
            ):
                self.assertEqual(bool(on_github.test()), not first.startswith("PASS"))
            lines = said.getvalue().splitlines()
            self.assertTrue(lines[0].startswith(first), lines)
            self.assertEqual([line for line in lines if "NO RESULT: " in line], others)

    def test_times_of_proofs_are_for_a_full_run(self):
        with mock.patch.object(on_github, "started") as started:
            for words in (["//compiler"], ["--machine=big"], ["--checked-by=main", "//compiler"]):
                with self.assertRaisesRegex(SystemExit, "For named targets: --define=proof_times=on"):
                    on_github.test("--proof-times=on", *words)
            with self.assertRaisesRegex(SystemExit, "only for the targets that you name"):
                on_github.test("--proof-times=off")
            started.assert_not_called()

    def test_one_machine_proves_no_two_compilers(self):
        tests, group = [f"{compiler}_verdict_test" for compiler in upstream.COMPILERS], ["//compiler:verdicts"]
        for named, below in ((tests, upstream.COMPILERS), (group, upstream.COMPILERS[1:]), (tests[:1], upstream.COMPILERS[:1])):
            rules = {label: rule("_verdict_test") for label in named}
            for options in ([], ["--norun_validations"]):
                known = {"all_targets": lambda named, rules=rules: rules, "features": mock.Mock(return_value=set())}
                query = mock.Mock(return_value=[*below])
                with mock.patch.multiple(upstream, **known, query=query, hoped=mock.Mock(side_effect=InterruptedError)):
                    if len(below) > 1:
                        self.assertIn("no room", upstream.main(1, 1, *options, *named))
                    else:
                        self.assertRaises(InterruptedError, upstream.main, 1, 1, *options, *named)
                query.assert_called_once()  # of what lies below the named ones, and not of all targets
                self.assertTrue(query.call_args[0][0].endswith(f" intersect deps(set({' '.join(named)}))"))
        with mock.patch.object(upstream, "query", side_effect=[["//not:asked_for"], tests, []]):
            self.assertEqual([*upstream.users({*tests[:2]}).values()], [set(), {*tests[:2]}, set()])

    def test_a_query_over_many_targets_is_no_argument(self):
        labels, asked = [f"//tests/some/folder/of/tests:number_{n}_test" for n in range(7000)], []

        def bazel(command, **_):
            file = next(word.partition("=")[2] for word in command if word.startswith("--query_file="))
            asked.append((max(map(len, command)), Path(file).read_text(encoding="utf-8")))
            return mock.Mock(stdout=f"{upstream.COMPILERS[0]}\n")

        with mock.patch.object(upstream.subprocess, "run", bazel):
            self.assertEqual(upstream.compilers_below(labels), [upstream.COMPILERS[0]])
        longest, expression = asked[0]
        self.assertGreater(len(expression), 131072)  # as much as Linux takes in one argument
        self.assertLess(longest, 1000)
        self.assertIn(f"deps(set({' '.join(labels)}))", expression)

    def main(self, *words, tags=()):
        """What a run of these words says, where no target needs a whole compiler and Bazel does nothing."""
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.log.parent)
        self.ran = mock.Mock(return_value=mock.Mock(returncode=0))
        known = {"all_targets": lambda named: {name: rule("_run_test", *tags) for name in named}, "features": set}
        with mock.patch.multiple(upstream, **known, query=lambda _: []), mock.patch.object(upstream.subprocess, "run", self.ran):
            return upstream.main(1, 1, *words)

    def test_a_named_test_that_this_processor_cannot_run(self):
        with mock.patch.dict(upstream.os.environ, GITHUB_RUN_ID="7"):
            said = self.main("//a:wide_test", tags=["needs_processor"])
        self.assertEqual(
            said, "error: this machine has no AVX-512, which //a:wide_test needs\n  Try another: gh run rerun 7 --failed"
        )
        self.ran.assert_not_called()

    def test_only_a_part_with_such_a_test_gets_gdb(self):
        self.main("//a:x_test")
        self.assertEqual([call.args[0][0] for call in self.ran.mock_calls], ["timeout"])
        self.main("//a:x_test", tags=["needs_gdb"])
        self.assertEqual([call.args[0][0] for call in self.ran.mock_calls], ["sudo", "sudo", "timeout"])
        failed = mock.Mock(return_value=mock.Mock(returncode=100))
        with mock.patch.object(upstream.subprocess, "run", failed), self.assertRaisesRegex(SystemExit, "no gdb"):
            upstream.get_gdb()
        failed.assert_called_once()

    def test_options_are_for_bazel(self):
        self.main("--norun_validations", "//a:x_test")
        self.assertEqual((self.ran.call_args[0][0][-1], Path("targets").read_text()), ("--norun_validations", "//a:x_test"))
        with self.assertRaisesRegex(SystemExit, "only for the targets that you name"):
            on_github.test("--help")

    def test_a_package_that_is_not_there(self):
        good = ("//...", "//compiler", "//compiler:verdicts", "//compiler/backend/link/...", "//library/std:all")
        self.assertEqual([on_github.is_there(target) for target in good], [True] * len(good))
        self.assertFalse(on_github.is_there("//tests/errors/dialect/..."))  # a folder of files that are no package
        for target in ("//compiler/link/...", "//compiler/link:link_test", "//compiler/link"):
            with self.assertRaisesRegex(SystemExit, rf"no package for {target}\n  Look: .*'\*/link/\*BUILD.bazel'"):
                on_github.test("--norun_validations", target)
            with self.assertRaisesRegex(SystemExit, f"no package for {target}\n"):
                on_github.diff(target)

    def test_all_pass(self):
        found = self.found(summary("//a:x_test"), summary("//a:y_test"))
        self.assertEqual(found["//a:x_test"], {"status": "PASSED", "seconds": 1.2})
        self.assertEqual(upstream.report(found), ["PASS 2 targets: 2 PASSED"])
        self.assertEqual(self.shown(found), "PASS 2 targets: 2 PASSED, at abc, development check")

    def test_what_is_only_built(self):
        tests = [summary("//a:x_test"), summary("//a:y_test")]
        # A test isn't done when its program is built.
        for some, status in ((tests, "PASSED"), (tests[1:], "NO RESULT")):
            found = self.found(completed("//a:x_test", success=True), *some, completed("//a:lib", success=True), lib="BUILT")
            self.assertEqual([result["status"] for result in found.values()], [status, "PASSED", "BUILT"])
        found = self.found(*tests, completed("//a:lib", failureDetail={}), lib="BUILT", ended=1)
        self.assertIn("  NO RESULT: //a:lib\n", self.shown(found))

    def test_a_test_that_needs_another_processor(self):
        kinds = [rule("_library"), rule("_run_test"), rule("_run_test", "manual", "needs_processor")]
        self.assertEqual([upstream.hoped(kind, upstream.AVX512 | {"avx2"}) for kind in kinds], ["BUILT", "PASSED", "PASSED"])
        hoped = [upstream.hoped(kind, upstream.AVX512 - {"avx512_vnni"}) for kind in kinds]
        self.assertEqual(hoped[:2], ["BUILT", "PASSED"])
        found = self.found(summary("//a:x_test"), summary("//a:y_test"), completed("//a:wide", success=True), wide=hoped[2])
        lines = "PASS 3 targets: 2 PASSED, 1 BUILT (no AVX-512 to run it), at abc, development check"
        self.assertEqual(self.shown(found), lines)

    def test_each_test_that_was_put_off_has_to_pass(self):
        """Nobody else runs it, and `counted` takes the part's word that it was put off. Bazel is asked for it once more, and a
        smaller answer, or one that only builds it, is no pass."""
        wide, both = rule("_run_test", "manual", "needs_processor"), ["//a:wide", "//a:wider"]
        put_off = {label: {"status": upstream.NOT_RUN} for label in both}
        lost = "error: these were put off for lack of AVX-512, and didn't pass here either: //a:wider"
        more = "error: these ran, and nobody put them off: //b:b_test"
        for why, rules, statuses, said in (
            ("both pass", dict.fromkeys(both, wide), {}, 0),
            ("the query lacks one", {both[0]: wide}, {}, lost),
            ("one is no test any more", {both[0]: wide, both[1]: rule("_library")}, {}, lost),
            ("one has no result", dict.fromkeys(both, wide), {both[1]: "NO RESULT"}, True),
            ("there is another", dict.fromkeys([*both, "//b:b_test"], wide), {}, more),
            ("one fails", dict.fromkeys(both, wide), {both[1]: "FAILED"}, True),
        ):
            # It gives each target the status that was hoped for, or another, as Bazel's events would.
            def results(_, targets, __, statuses=statuses):
                return {label: {"status": statuses.get(label, hoped)} for label, hoped in targets.items()}

            instead = {"all_targets": lambda _, rules=rules: rules, "features": lambda: upstream.AVX512, "results": results}
            instead["compilers_below"] = lambda _: []
            with self.subTest(why), tempfile.TemporaryDirectory() as folder, inside(folder):
                Path("found").mkdir()
                Path("found/results-1-of-1.json").write_text(json.dumps(put_off))
                older = {label: {"status": "PASSED"} for label in both}
                Path("results-rest-of-1.json").write_text(json.dumps(older))
                with (
                    mock.patch.multiple(upstream, **instead),
                    mock.patch.object(upstream.subprocess, "run", return_value=mock.Mock(returncode=0)),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(upstream.rest("found"), said)

    def test_a_test_that_was_put_off_cannot_need_another_word(self):
        """What `rest` reads at its end has to hold as much as what the parts left."""

        def main(_, __, *left):
            Path("results-rest-of-1.json").write_text(json.dumps({label: {"status": "PASSED", "hoped": None} for label in left}))

        with tempfile.TemporaryDirectory() as folder, inside(folder), mock.patch.object(upstream, "main", main):
            Path("found").mkdir()
            Path("found/results-1-of-1.json").write_text(json.dumps({"//a:wide": {"status": upstream.NOT_RUN}}))
            with self.assertRaisesRegex(SystemExit, "^error: results-rest-of-1.json says that //a:wide needs None, and not one of"):
                upstream.rest("found")

    def test_what_the_parts_left_for_another_processor(self):
        run = {"//a:x_test": {"status": "PASSED"}}
        left = {**run, "//a:wide": {"status": upstream.NOT_RUN}}
        missing, asked = "error: not every part has results", [mock.call("rest", 1, "//a:wide")]
        for parts, said, ran in (
            ({}, missing, []),
            ({"1-of-1": run}, 0, []),
            ({"1-of-1": left}, "its word", asked),
            ({"1-of-2": run, "2-of-2": left}, "its word", asked),
            ({"1-of-2": run, "rest-of-1": left}, missing, []),
            ({"1-of-2": {}, "2-of-2": left}, missing, []),
        ):
            with tempfile.TemporaryDirectory() as folder:
                for part, found in parts.items():
                    (Path(folder) / f"results-{part}.json").write_text(json.dumps(found))
                with mock.patch.object(upstream, "main", return_value="its word"):
                    self.assertEqual((upstream.rest(folder), upstream.main.mock_calls), (said, ran))

    def test_more_failures_than_a_verdict_names(self):
        names = [f"{number:02}_test" for number in range(20)]
        found = self.found(summary("//a:19_test", "FAILED"), ended=3, **dict.fromkeys(names, "PASSED"))
        lines = self.shown(found).splitlines()
        self.assertEqual(lines[1:3], ["  EXIT CODE 3: bazelisk test", "  FAILED: //a:19_test"])
        self.assertEqual(lines[9], "  AND 15 MORE: the run's page names them, below each part")

    def test_bazel_that_fails_though_all_pass(self):
        found = self.found(summary("//a:x_test"), summary("//a:y_test"), ended=1)
        self.assertEqual(upstream.report(found), ["FAIL 2 targets: 2 PASSED", "- EXIT CODE 1: `bazelisk test`"])
        lines = "FAIL 2 targets: 2 PASSED, at abc\n  EXIT CODE 1: bazelisk test\n== the job test (1)\nerror: no such name\n"
        self.assertIn(lines, self.shown(found))

    def test_bazel_that_was_killed(self):
        cut = '{"progress": "≡"}'.encode()[:-3]  # inside of the symbol
        for events, first in (([], "NO RESULT"), ([summary("//a:x_test"), cut], "PASSED")):
            found = self.found(*events, ended=124)
            self.assertEqual([result["status"] for result in found.values()], [first, "NO RESULT", "EXIT CODE 124"])
            self.assertIn("  EXIT CODE 124: bazelisk test\n", self.shown(found))
            self.assertIn("  EXIT CODE 124: bazelisk test", self.shown(found, passed=False, log=on_github.tried("git", "nonsense")))

    def test_one_that_fails(self):
        output = {"name": "test.log", "uri": self.log.as_uri()}
        failed = {"id": {"testResult": {"label": "//a:y_test"}}, "testResult": {"status": "FAILED", "testActionOutput": [output]}}
        found = self.found(summary("//a:x_test"), failed, summary("//a:y_test", "FAILED"))
        self.assertIn("- FAILED: `//a:y_test`", upstream.report(found))
        lines = "FAIL 2 targets: 1 PASSED, 1 FAILED, at abc\n  FAILED: //a:y_test\n== //a:y_test\nline 60\n"
        self.assertIn(lines, self.shown(found))

    def test_a_long_stack_report_keeps_the_measured_depth_and_the_limit(self):
        top = ["note: the deepest stack, with the bytes from each call down:", "  4200000 main"]
        end = ["error: the deepest stack is over 4194304 bytes"]
        for length in (55, 500):
            lines = top + [f"  {length - i} callee" for i in range(length)] + end
            self.log.write_text("\n".join(["test header", top[0], "  1 earlier", *lines]) + "\n", encoding="utf-8")
            output = {"name": "test.log", "uri": self.log.as_uri()}
            failed = {
                "id": {"testResult": {"label": "//a:y_test"}},
                "testResult": {"status": "FAILED", "testActionOutput": [output]},
            }
            found = self.found(summary("//a:x_test"), failed, summary("//a:y_test", "FAILED"))
            saved = found["//a:y_test"]["log"]
            self.assertEqual(saved[-1:], end)
            self.assertIn(top[1], self.shown(found))
            self.assertIn(end[0], self.shown(found))
            self.assertNotIn("  1 earlier", saved)
            if length == 55:
                self.assertEqual(saved, lines)
            else:
                self.assertEqual(len(saved), 160)
                self.assertIn("...", saved)

    def test_the_short_stack_ends_with_its_own_shards_failure(self):
        def failed(shard, lines):
            log = self.log.with_name(f"log {shard}")
            log.write_text("\n".join(lines) + "\n")
            result = {"status": "FAILED", "testActionOutput": [{"name": "test.log", "uri": log.as_uri()}]}
            return {"id": {"testResult": {"label": "//a:y_test", "shard": shard}}, "testResult": result}

        stack = ["note: the deepest stack, with the bytes from each call down:", "  4200000 main"]
        stack += ["  callee"] * 300 + ["error: the deepest stack is over 4194304 bytes"]
        found = self.found(failed(1, stack), summary("//a:y_test", "FAILED"))
        self.assertNotIn("== the first shard or run", self.shown(found))
        self.assertEqual(len(found["//a:y_test"]["stack"]), 25)
        later = ["more from the harness"] * 50 + ["error: the harness also failed"]
        found = self.found(failed(2, stack + later), failed(3, ["unrelated failure"] * 8), summary("//a:y_test", "FAILED"))
        shown = self.shown(found)
        self.assertIn("== shard 2", shown)
        self.assertIn("4200000 main", shown)
        self.assertIn(stack[-1], shown)
        self.assertNotIn("unrelated failure", shown)
        self.assertNotIn(later[-1], shown)
        self.assertIn(later[-1], found["//a:y_test"]["log"])
        self.assertIn("unrelated failure", found["//a:y_test"]["log"])
        self.assertEqual(len(found["//a:y_test"]["stack"]), 25)

        # A second stack failure gets its own log. The preview still identifies the first one.
        second = [stack[0], "  4300000 elsewhere", stack[-1]]
        found = self.found(failed(1, stack), failed(2, second), summary("//a:y_test", "FAILED"))
        shown = self.shown(found)
        self.assertIn("== the first shard or run", shown)
        self.assertIn("4200000 main", shown)
        self.assertNotIn("4300000 elsewhere", shown)
        self.assertIn(second[1], found["//a:y_test"]["log"])

        # The short preview starts with the stack. The saved log still has its usual context.
        lines = ["error: could not build the first program", *second]
        found = self.found(failed(1, lines), summary("//a:y_test", "FAILED"))
        self.assertEqual(found["//a:y_test"]["log"], lines)
        self.assertEqual(found["//a:y_test"]["stack"], second)
        for count in (50, 250):
            after = [f"also failed at {i}" for i in range(count)]
            found = self.found(failed(1, second + after), summary("//a:y_test", "FAILED"))
            self.assertEqual(found["//a:y_test"]["log"], second + after[-157:])
            self.assertEqual(found["//a:y_test"]["stack"], second)

        # A passing stack check can be followed by a failure of the program.
        lines = [stack[0], "  500 main", *later, "the program failed"]
        found = self.found(failed(1, lines), summary("//a:y_test", "FAILED"))
        self.assertNotIn("stack", found["//a:y_test"])
        self.assertEqual(found["//a:y_test"]["log"][-1], "the program failed")
        self.assertEqual(upstream.stack_report([*stack, *lines], 25, 5)[-1], stack[-1])

    def test_each_shard_and_run_that_fails_keeps_its_log(self):
        def failed(shard, run=1):
            log = self.log.with_name(f"log {shard} {run}")
            log.write_text(f"this is wrong in {shard}, {run}\n")
            result = {"status": "FAILED", "testActionOutput": [{"name": "test.log", "uri": log.as_uri()}]}
            return {"id": {"testResult": {"label": "//a:y_test", "shard": shard, "run": run}}, "testResult": result}

        found = self.found(summary("//a:x_test"), failed(7), failed(1), failed(2, 3), summary("//a:y_test", "FAILED"))
        log = ["== shard 7", "this is wrong in 7, 1", "== the first shard or run", "this is wrong in 1, 1"]
        log += ["== shard 2, run 3", "this is wrong in 2, 3"]
        self.assertEqual((found["//a:y_test"]["status"], found["//a:y_test"]["log"]), ("FAILED", log))
        self.assertEqual(self.found(failed(1))["//a:y_test"]["log"], ["this is wrong in 1, 1"])  # it may have no other

    def test_a_job_that_fails_beside_a_target(self):
        names = [f"//a:{number:02}_test" for number in range(20)]
        found = {name: {"status": "FAILED", "log": ["a line"] * 60} for name in names}
        for answer, said in (
            ("test (1) failure, antt (2) cancelled\n", "test (1) failure, antt (2) cancelled"),
            ("", "GitHub doesn't say which"),
        ):
            with (
                mock.patch.object(on_github, "started", return_value=(False, "7", "https://a.run", "at abc")),
                mock.patch.object(on_github, "tried", return_value=answer),
                mock.patch.object(upstream, "gathered", return_value=(found, True)),
                mock.patch("builtins.print") as printed,
            ):
                self.assertTrue(on_github.test())
            lines = printed.call_args.args[0].splitlines()
            self.assertEqual(lines[10], f"  JOBS: {said}")
            self.assertEqual(len(["Running: https://a.run", *lines]), 40)

    def test_one_that_was_not_built(self):
        broken = {"id": {"actionCompleted": {"label": "//a:y"}}, "action": {"exitCode": 1, "stderr": {"uri": self.log.as_uri()}}}
        found = self.found(broken, summary("//a:x_test"))
        self.assertIn("- NO RESULT: `//a:y_test`", upstream.report(found))
        self.assertEqual(upstream.report(found)[0], "FAIL 2 targets: 1 PASSED, 1 NO RESULT")
        self.assertIn("FAIL 2 targets: 1 PASSED, 1 NO RESULT, at abc", self.shown(found))
        self.assertIn("== the build of //a:y\nline 0\n", self.shown(found))
        self.assertLessEqual(len(self.shown(found).splitlines()), 38)

    def test_a_failed_step_shows_its_error_before_its_times(self):
        rows = ["rattle-time-v1 y theorem.load 5", "antt-time-v1 7 check 4 5 1 0 2 2", "proof-family-v1 7 end"]
        self.log.write_text("\n".join([*rows * 20, "error: it is wrong", *rows]))
        broken = {"id": {"actionCompleted": {"label": "//a:y"}}, "action": {"exitCode": 1, "stderr": {"uri": self.log.as_uri()}}}
        self.assertEqual(self.found(broken)["the build of //a:y"]["log"], ["error: it is wrong"])

    def test_a_machine_that_ran_no_test(self):
        self.assertTrue(upstream.report({})[0].startswith("FAIL"))
        found = self.found(summary("//a:x_test"), summary("//a:y_test"))
        lines = "at abc\n== the job test (1)\nerror: no such name\n --> a.rt:3"
        for passed, some in ((False, {}), (False, found), (True, found)):
            self.assertEqual(self.shown(some, passed, whole=False), f"FAIL without the results of all targets, {lines}")
        said = "FAIL, though no target did, of 3 targets: 2 PASSED, 1 BUILT (no AVX-512 to run it)"
        found["//a:wide"] = {"status": upstream.NOT_RUN}
        self.assertEqual(self.shown(found, passed=False), f"{said}, {lines}")

    def test_an_error_stays_with_its_job(self):
        log = LOG + "\nmodel\tBuild\t2027-01-01T00:00:00.1Z error: another"
        self.assertEqual(on_github.first_error(log), ["== the job test (1)", "error: no such name", " --> a.rt:3"])

    def test_a_machine_that_was_lost(self):
        page = "X test (1) in 3h\n\nANNOTATIONS\nX The hosted runner lost communication.\ntest (1): .github#1\n"
        for log, page_says, said in (
            ("", page, ["== GitHub's notes on the run", *page.splitlines()[3:]]),
            (LOG, "", ["== the job test (1)", "error: no such name", " --> a.rt:3"]),
        ):
            with mock.patch.object(on_github, "tried", side_effect=[log, page_says]):
                self.assertEqual(on_github.first_error(on_github.failure("7")), said)

    def test_no_part_may_be_missing(self):
        found = {"//a:x_test": {"status": "PASSED"}}
        one, both = ["1-of-1"], ["2-of-2", "1-of-2"]
        for parts, whole in (([], False), (one, True), (both[1:], False), (both, True), (["rest-of-1"], False)):
            with tempfile.TemporaryDirectory() as folder:
                for part in parts:
                    (Path(folder) / part).mkdir()
                    (Path(folder) / part / f"results-{part}.json").write_text(json.dumps(found))
                self.assertEqual(upstream.gathered(folder), (found if parts else {}, whole))
                for file in Path(folder).glob("1*/*"):
                    file.write_text("{}")
                    self.assertFalse(upstream.gathered(folder)[1])

    def test_the_worst_that_a_part_says_counts(self):
        words = ((upstream.NOT_RUN, []), ("PASSED", []), ("FAILED", []), ("FAILED", ["error"]))
        results = [{"status": status, "log": log} for status, log in words]
        for count in (2, 3, 4):
            for said in permutations(results[:count]):
                with tempfile.TemporaryDirectory() as folder:
                    for part, result in enumerate(said, 1):
                        (Path(folder) / str(part)).mkdir()
                        file = Path(folder) / str(part) / f"results-{part}-of-{count}.json"
                        file.write_text(json.dumps({"//a:x_test": result}))
                    self.assertEqual(upstream.gathered(folder), ({"//a:x_test": results[count - 1]}, True))


def answer(status, conclusion="", commit="mine", code=0):
    text = json.dumps({"status": status, "conclusion": conclusion, "headSha": commit})
    return subprocess.CompletedProcess([], code, stdout=text, stderr="no network")


class Waiting(unittest.TestCase):
    def ends(self, *answers):
        with mock.patch.object(on_github.time, "sleep"), mock.patch.object(subprocess, "run", side_effect=answers):
            return on_github.conclusion("1", "mine")

    def test_until_it_ends(self):
        self.assertEqual(self.ends(answer("queued"), answer("", code=1), answer("completed", "success")), "success")

    def test_a_run_of_another_commit_is_no_answer(self):
        with self.assertRaisesRegex(SystemExit, "is at other, and yours at mine"):
            self.ends(answer("completed", "success", "other"), answer(""))

    def test_not_for_ever(self):
        with self.assertRaisesRegex(SystemExit, "no network"):
            self.ends(*[answer("", code=1)] * on_github.PATIENCE)


class Pushing(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.git("init", "--quiet", "--bare", "remote")
        for clone in ("mine", "theirs"):
            self.git("clone", "--quiet", "remote", clone)
            self.git("checkout", "--quiet", "-b", "work", at=clone)
        patch = mock.patch.object(on_github.pinned, "ROOT", self.folder / "mine")
        patch.start()
        self.addCleanup(patch.stop)
        self.commit("first", "mine")
        on_github.push("work")

    def git(self, *arguments, at=""):
        who = ["-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        done = subprocess.run(["git", *who, *arguments], cwd=self.folder / at, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(self, message, at, *how):
        self.git("commit", "--quiet", "--allow-empty", "--message", message, *how, at=at)

    def pushed(self):
        return self.git("log", "--format=%s", "work", at="remote").splitlines()

    def test_an_edited_commit_replaces_the_old_one(self):
        self.commit("first, edited", "mine", "--amend")
        on_github.push("work")
        self.assertEqual(self.pushed(), ["first, edited"])

    def test_a_clone_of_one_branch_can_push_twice(self):
        self.git("config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main", at="mine")
        self.git("update-ref", "-d", "refs/remotes/origin/work", at="mine")
        self.git("push", "--quiet", "origin", "--delete", "work", at="mine")
        for message in ("one", "two"):
            self.commit(message, "mine", "--amend")
            on_github.push("work")
        self.assertEqual(self.pushed(), ["two"])

    def test_work_that_this_branch_never_had_stays(self):
        self.git("pull", "--quiet", "origin", "work", at="theirs")
        self.commit("theirs", "theirs")
        self.git("push", "--quiet", "origin", "work", at="theirs")
        self.commit("mine", "mine")
        self.git("fetch", "--quiet", at="mine")  # as another program may at any time
        with self.assertRaises(SystemExit):
            on_github.push("work")
        self.assertEqual(self.pushed(), ["theirs", "first"])


if __name__ == "__main__":
    unittest.main()
