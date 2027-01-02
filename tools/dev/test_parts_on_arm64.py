#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the tests on ARM64 are divided between machines, and what notices a test that no machine ran."""

import copy
import gzip
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import shards_for_tests
from test_without_verdicts import RATTLE, runner

SPEC = importlib.util.spec_from_file_location("verdicts", RATTLE / "targets/verdicts.py")
verdicts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verdicts)


def part(group, number, once, every, threads=()):
    counts = {label: runner.FEWER.get(label, runner.TIMES) for label in threads}
    ran = {"group": group, "part": number, "all": every, "once": once, "refused": [], "never": [], "seconds": {}}
    if group == "variants":
        ran["variants"] = {"status": "PASSED", "shards": shards_for_tests.kept(number)}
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

    def test_each_error_test_belongs_to_others_even_outside_the_folders(self):
        compiler = {"name": "//compiler/borrowck/tests:borrow_test", "ruleClass": "_errors_test", "attribute": []}
        self.assertTrue(runner.in_others(compiler))
        self.assertFalse(runner.runs_program(compiler))
        self.assertFalse(runner.in_others(compiler | {"ruleClass": "_theorem_test"}))
        library = compiler | {"name": "//library/std/tests:example"}
        self.assertTrue(runner.in_others(library | {"ruleClass": "_theorem_test"}))
        self.assertFalse(runner.in_others(library | {"ruleClass": "_run_test"}))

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

    def test_a_shard_or_a_program_of_the_longest_test_that_is_lost(self):
        def twice(parts):
            shards = parts[4]["variants"]["shards"]
            shards[2] = shards[1]

        said = self.wrong(twice)
        self.assertEqual(said[:2], ["share 2/2: shard 2 of run 1 is there 2 times", "share 2/2: shard 3 of 4 didn't run in run 1"])
        self.assertTrue(all(it.endswith(" ran in no share") for it in said[2:]))
        self.assertGreater(len(said), 3)
        self.assertEqual(self.wrong(lambda parts: parts[4]["variants"].pop("shards"))[0], "share 2/2: no shard has a log")
        for word in ("FAILED", "BUILT", "PASSED part"):
            said = self.wrong(lambda parts, word=word: parts[4]["variants"].update(status=word))
            self.assertEqual(said, [f"part 2/2 of `variants` is {word}"])

        def one_red_and_one_short(parts):
            parts[3]["variants"]["status"] = "FAILED"
            parts[4]["variants"]["shards"].pop()

        both = ["part 1/2 of `variants` is FAILED", "share 2/2: shard 4 of 4 didn't run in run 1"]
        self.assertEqual(self.wrong(one_red_and_one_short), both)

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

        proofs, prover = {"//a:slow", "//g:x"}, {"//h:slow", "//b:y"}
        for both in (False, True):
            if both:
                prover.add("//g:x")
            found = runner.divide(weights, 4, proofs, prover)
            self.assertEqual(sorted(label for part in found for label in part), sorted(weights))
            for group in (proofs, prover):
                self.assertEqual(sum(group.issubset(part) for part in found), 1)
            self.assertEqual(any((proofs | prover).issubset(part) for part in found), both)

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
            rules = {"//new:x": rule(), "//new:y": rule()}
            times = runner.seconds(rules, {"//new:x"}, set(rules))
            self.assertEqual(times["//new:x"][0], whole[0] + runner.BUILD_PROVER + runner.LIBRARYS_PROOF)
            self.assertEqual(times["//new:y"], whole)
        self.assertEqual((whole[0] - runner.BUILD) / 4, part[0] - runner.BUILD)
        self.assertEqual(whole[1] / 4, part[1])

    def test_a_broken_profile_does_not_cost_the_results_of_a_test(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder, "profile.gz")

            def timed(data):
                with gzip.open(profile, "wt", encoding="utf-8") as file:
                    json.dump(data, file)
                return list(runner.long_proofs(profile))

            self.assertEqual(list(runner.long_proofs(profile)), [])
            for data in ({}, None, {"traceEvents": None}):
                self.assertEqual(timed(data), [])
            proof = {"args": {"mnemonic": "RattleTheorem"}, "name": "Proving //a:b", "dur": 301_000_000}
            broken = [None, {}, {"args": None}, {"args": proof["args"]}, proof | {"name": "unknown"}, proof | {"dur": "long"}]
            events = [*broken, proof | {"dur": 300_000_000}, proof]
            self.assertEqual(timed({"traceEvents": events}), [("//a", 301)])


class Refusals(unittest.TestCase):
    label = "//tests:wrong"

    def read(self, ended, *events):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events"
            path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
            return runner.outcomes(path, [self.label], ended)

    def test_the_longest_test_needs_every_shard(self):
        """Its results come from the same reader as on x86-64, with the share that the options name."""
        with tempfile.TemporaryDirectory() as folder:
            first, second, last, fourth, whole = shards_for_tests.passed_events(folder, "2/3")
            for third, share, good in ((last, "2/3", True), (second, "2/3", False), (last, "1/3", False)):
                path = Path(folder) / "events"
                path.write_text("\n".join(map(json.dumps, [first, second, third, fourth, whole])), encoding="utf-8")
                [found] = runner.outcomes(path, [runner.LONG], 0, ["--norun_validations", f"--test_env=VARIANTS={share}"]).values()
                self.assertEqual(found["status"], "PASSED" if good else "INCOMPLETE")

    def test_the_static_image_on_a_mac_needs_the_export_refusal(self):
        build = (RATTLE / "tests/ffi/images/BUILD.bazel").read_text()
        static = build.partition('"static": select({')[2].partition("})")[0]
        self.assertIn('"@platforms//os:macos": ["-Wl,-static"]', static)
        self.assertIn('"//conditions:default": ["-static"]', static)
        self.assertIn('linkopts = options + ["-fuse-ld=bfd"]', build)
        self.label = "//tests/ffi/images:static_test"
        with patch.object(runner, "MISSING", RATTLE / "targets/aarch64-macos/tests/missing.txt"):
            reason = runner.missing()[0][self.label]
        failed = self.read(1)
        self.assertIsNotNone(runner.why_not(self.label, reason, failed))
        failure = {"log": ["Apple builds do not support statically linked binaries"]}
        failed[self.label]["actions"] = [failure]
        self.assertIsNotNone(runner.why_not(self.label, reason, failed))
        failure["log"] = [
            "error: foreign code can't call the export `sum_of_squares` by its name on this target, "
            "so pass it a pointer to the function"
        ]
        self.assertIsNone(runner.why_not(self.label, reason, failed))
        failed[self.label]["status"] = "PASSED"
        self.assertIsNotNone(runner.why_not(self.label, reason, failed))

    def test_only_a_real_failure_counts(self):
        failed = {"id": {"testSummary": {"label": self.label}}, "testSummary": {"overallStatus": "FAILED", "totalRunCount": 1}}
        reason = "the program needs x86"
        self.assertIsNone(runner.why_not(self.label, reason, self.read(3, failed)))
        for ended in (0, 1, 3, 37):
            with self.subTest(ended=ended):
                self.assertIsNotNone(runner.why_not(self.label, reason, self.read(ended)))
        self.assertIsNotNone(runner.why_not(self.label, reason, self.read(37, failed)))
        for status in ("PASSED", "TIMEOUT", "INCOMPLETE", "FAILED_TO_BUILD"):
            failed["testSummary"]["overallStatus"] = status
            self.assertIsNotNone(runner.why_not(self.label, reason, self.read(3, failed)))

    def test_a_build_failure_belongs_to_its_target(self):
        action = {"actionCompleted": {"label": "//library:part"}}
        detail = {"spawn": {"code": "NON_ZERO_EXIT"}}
        target = {"targetCompleted": {"label": self.label}}
        refused = {"id": target, "children": [action], "completed": {"failureDetail": detail}}
        failed = {"id": action, "action": {"exitCode": 1}}
        found = self.read(1, failed, refused)
        self.assertIsNone(runner.why_not(self.label, "the linker refuses it", found))
        self.assertIsNotNone(runner.why_not(self.label, "error: wrong target", found))
        found[self.label]["actions"][0]["log"] = ["error: wrong target"]
        self.assertIsNone(runner.why_not(self.label, "error: wrong target", found))
        found[self.label]["actions"][0]["log"] = []
        found["the build of //unrelated:part"] = {"status": "FAILED", "log": ["error: wrong target"]}
        self.assertIsNotNone(runner.why_not(self.label, "error: wrong target", found))
        for events in ((failed,), (refused,), (failed, refused | {"completed": {}})):
            self.assertIsNotNone(runner.why_not(self.label, "the linker refuses it", self.read(1, *events)))

    def test_one_action_cannot_give_the_reason_for_another_with_the_same_owner(self):
        target = {"targetCompleted": {"label": self.label}}
        first = {"label": "//a:b", "primaryOutput": "one", "configuration": {"id": "abc"}}
        related = {"actionCompleted": first}
        refused = {"id": target, "children": [related], "completed": {"failureDetail": {"message": "failed"}}}
        reason = "error: needs another target"
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "errors"
            log.write_text(reason, encoding="utf-8")
            failure = {"exitCode": 1, "stderr": {"uri": log.as_uri()}}
            good = {"id": related, "action": {"exitCode": 1}}
            for changed in ({"primaryOutput": "two"}, {"configuration": {"id": "def"}}):
                other = {"id": {"actionCompleted": first | changed}, "action": failure}
                for events in ((other, refused), (good, other, refused), (refused, other, good)):
                    self.assertIsNotNone(runner.why_not(self.label, reason, self.read(1, *events)))
            same = {"id": {"actionCompleted": dict(reversed(list(first.items())))}, "action": failure}
            self.assertIsNone(runner.why_not(self.label, reason, self.read(1, refused, same)))


class Verdicts(unittest.TestCase):
    def test_each_refusal_has_one_line_and_its_exact_reason(self):
        reason = 'a\tb\n//more:answers\tverdict\n"quoted"'
        found = {"//a:x": None, "//a:y": reason, "//a:z": "verdict"}

        def listed(_):
            return {"//a:y": reason, "//a:z": "verdict"}, [], 1, list(found), []

        with tempfile.TemporaryDirectory() as folder, patch.object(verdicts, "listed", listed), patch("builtins.print"):
            file = Path(folder, "answers.tsv")
            verdicts.write_answers(file, found)
            self.assertEqual(len(file.read_text(encoding="utf-8").splitlines()), len(found))
            self.assertFalse(verdicts.read_all("target", file))
            self.assertTrue(verdicts.read_all("target", file, file))
            verdicts.write_answers(file, {"//a:y": reason, "//a:z": "verdict"})
            self.assertTrue(verdicts.read_all("target", file))
            verdicts.write_answers(file, found | {"//a:y": " ".join(reason.split())})
            self.assertTrue(verdicts.read_all("target", file))
            file.write_text("//a:x\tnull\n", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "unknown answer"):
                verdicts.read_all("target", file)


class Variants(unittest.TestCase):
    """The test that divides its programs by itself."""

    # A Mac's own is Bash 3.2, and another may come first there. Both have to divide alike.
    BASHES = sorted({os.path.realpath(bash) for bash in ("/bin/bash", shutil.which("bash"))})

    def setUp(self):
        programs = RATTLE / "tests/programs"
        text = (programs / "variants.sh").read_text(encoding="utf-8")
        sources = re.findall(r'^source "\$scripts/(.*)"$', text, re.MULTILINE)
        every = [text] + [(programs / name).read_text(encoding="utf-8") for name in sources]
        self.names = [name for each in every for name in re.findall(r"^check_(\w+)\(\) ", each, re.MULTILINE)]
        self.divides = re.search(r'^seconds=".*?^esac$', text, re.MULTILINE | re.DOTALL)[0]
        self.seconds = re.search(r'^seconds="(.*?)"$', text, re.MULTILINE | re.DOTALL)[1].split()

    def chosen(self, variants, **settings):
        functions = "".join(f"check_{name}() {{ :; }}\n" for name in self.names)
        command = ["-euo", "pipefail", "-c", f"{functions}{self.divides}\necho $programs"]
        env = os.environ | {"VARIANTS": variants} | settings
        ran = [subprocess.run([bash, *command], env=env, check=True, capture_output=True, text=True) for bash in self.BASHES]
        self.assertEqual(len({it.stdout for it in ran}), 1)
        return ran[0].stdout.split()

    def test_bazel_runs_each_program_of_its_machine_once(self):
        for part in ["", "hello", *(f"{n}/4" for n in range(1, 5))]:
            shards = [self.chosen(part, TEST_TOTAL_SHARDS="4", TEST_SHARD_INDEX=str(i)) for i in range(4)]
            self.assertEqual(sorted(name for shard in shards for name in shard), sorted(self.chosen(part)))
            if part != "hello":
                self.assertTrue(all(shards))
        for bad in ({"TEST_TOTAL_SHARDS": "4"}, {"TEST_SHARD_INDEX": "1"}, {"TEST_TOTAL_SHARDS": "4", "TEST_SHARD_INDEX": "4"}):
            with self.assertRaises(subprocess.CalledProcessError):
                self.chosen("1/4", **bad)

    def test_no_shard_of_a_share_is_empty(self):
        count = len(self.names)
        for part, shards, good in (("", count, True), ("", count + 1, False), ("4/4", 20, False), ("hello", count + 1, True)):
            last = {"TEST_TOTAL_SHARDS": str(shards), "TEST_SHARD_INDEX": str(shards - 1)}
            with self.subTest(part=part, shards=shards):
                if good:
                    self.assertEqual(len(self.chosen(part, **last)), part == "")
                    continue
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    self.chosen(part, **last)
                self.assertEqual(failed.exception.returncode, 2)
                self.assertIn(f"no program is left for shard {shards} of {shards}", failed.exception.stderr)

    def test_each_program_is_in_one_part(self):
        self.assertGreater(len(self.names), 50)
        for parts in range(1, 6):
            found = [self.chosen(f"{part}/{parts}") for part in range(1, parts + 1)]
            self.assertEqual(sorted(name for names in found for name in names), sorted(self.names))
        self.assertEqual(sorted(self.chosen("")), sorted(self.names))
        self.assertEqual(self.chosen("hello"), ["hello"])

    def test_the_longest_come_first_and_apart(self):
        self.assertEqual(len(self.seconds) % 2, 0)
        takes = dict(zip(self.seconds[::2], map(int, self.seconds[1::2])))
        self.assertEqual({*takes} - {*self.names}, set())
        slowest = sorted(takes, key=lambda name: (-takes[name], name))[:3]
        self.assertEqual([self.chosen(f"{part}/3")[0] for part in (1, 2, 3)], slowest)

    def test_a_part_must_have_a_program(self):
        for part in ("0/3", "4/3", "1/0", "1/x", "2/3/4", f"1/{len(self.names) + 1}"):
            with self.subTest(part=part):
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    self.chosen(part)
                self.assertEqual(failed.exception.returncode, 2)
                self.assertIn(f"VARIANTS={part}", failed.exception.stderr)

    def test_a_selection_has_to_name_a_program(self):
        self.assertEqual(self.chosen(" hello  cat "), ["hello", "cat"])
        for named in (" ", "  \t\n"):
            for shard in ("0", "3"):
                with self.subTest(named=named, shard=shard):
                    with self.assertRaises(subprocess.CalledProcessError) as failed:
                        self.chosen(named, TEST_TOTAL_SHARDS="4", TEST_SHARD_INDEX=shard)
                    self.assertEqual(failed.exception.returncode, 2)
                    self.assertIn("VARIANTS names no program", failed.exception.stderr)


if __name__ == "__main__":
    unittest.main()
