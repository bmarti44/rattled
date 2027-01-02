#!/usr/bin/env python3
"""The last look at a full run: whether its parts together ran every target of the commit, each as often as planned, and whether
each has the word that its kind needs."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import on_github  # noqa: E402
import ready  # noqa: E402
import shards_for_tests  # noqa: E402
import tests as upstream  # noqa: E402

PARTS = 17
# What each of these needs. Two have a name that says the opposite.
ODD = {"//odd:checks": "PASSED", "//odd:program_test": "BUILT", "//wide:x_test": upstream.NOT_RUN}
NOBODY_NEEDS = (None, "", "FAILED", "PASSED part", "BUILT part", "FLAKY", "NO RESULT", True, 1, [], ["PASSED"], {})
WORDS = ("PASSED", "PASSED part", "BUILT", "BUILT part", upstream.NOT_RUN, "FAILED", "FLAKY", "INCOMPLETE", "NO RESULT", "")


def rule(needed):
    """What Bazel's query says of a target that needs this word."""
    tags = {"name": "tags", "stringListValue": ["needs_processor"] if needed == upstream.NOT_RUN else []}
    return {"ruleClass": "_library" if needed == "BUILT" else "_run_test", "attribute": [tags]}


class Counted(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        needed = {compiler: {compiler, f"{compiler}_verdict_test"} for compiler in upstream.COMPILERS}
        self.labels = {f"//p{n:03}:{name}" for n in range(60) for name in ("x_test", "y_test", "program")}
        self.labels.update(upstream.LONG, [upstream.NAMES], *needed.values())
        self.needed = {label: "PASSED" if label.endswith("_test") else "BUILT" for label in sorted(self.labels)} | ODD
        self.labels.update(ODD)
        self.rules = {label: rule(word) for label, word in self.needed.items()}
        known = {"all_targets": lambda _: self.rules, "users": lambda _: needed}
        with mock.patch.multiple(upstream, **known), contextlib.redirect_stdout(None):
            upstream.planned(str(PARTS), upstream.SHARING)
        self.plan = json.loads(Path(f"targets-of-{PARTS}.json").read_text())
        self.found = {part: self.results(part, its) for part, its in enumerate(self.plan["parts"], 1)}

    def results(self, part, its):
        found = {label: {"status": self.needed[label]} for label in its}
        if upstream.VARIANTS in found:
            share = upstream.variants_of(part)
            found[upstream.VARIANTS].update(variants=share, shards=shards_for_tests.kept(share))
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
        self.assertEqual(list(self.plan["targets"]), sorted(self.labels))

    def test_the_list_has_the_word_that_the_kind_of_each_target_needs(self):
        self.assertEqual(self.plan["targets"], self.needed)

    def test_the_parts_cannot_say_themselves_what_a_target_needs(self):
        """A part that takes a test for something to build asks Bazel only to build it, and then its own results agree."""
        for label in (upstream.NAMES, "//odd:checks", "//wide:x_test", "//p007:program"):
            part, needed = self.part_of(label), self.needed[label]
            other = "PASSED" if needed == "BUILT" else "BUILT"
            for said in ({}, {"hoped": other}):
                self.found[part][label] = {"status": other} | said
                self.assertEqual(self.judged(), [f"{label} is {other} in part {part} instead of {needed}"])
            self.found[part][label] = {"status": needed}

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
        said = [f"{upstream.VARIANTS} ran in part {second} as share 1/4", f"{upstream.VARIANTS}, share 1/4 ran as 2/4"]
        self.assertEqual(self.judged(), said)
        del self.found[second][upstream.VARIANTS]["variants"]
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} ran in part {second} as share None"])
        del self.found[second][upstream.VARIANTS]
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} has no result from part {second}"])
        self.plan["parts"][second - 1].remove(upstream.VARIANTS)
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} is planned for [4, 9, 10]"])

    def test_each_shard_and_program_of_the_longest_test_has_to_be_there_once(self):
        part = upstream.VARIANTS_PARTS[1]
        result, its = self.found[part][upstream.VARIANTS], f"{upstream.VARIANTS}, share 2/4: "
        good = result["shards"]
        program = good[2]["says"]["programs"][0]
        result["shards"] = [*good[:2], good[1], good[3]]
        said = self.judged()
        self.assertEqual(said[:2], [its + "shard 2 of run 1 is there 2 times", its + "shard 3 of 4 didn't run in run 1"])
        self.assertIn(f"{upstream.VARIANTS}, {program} ran in no share", said)
        del result["shards"]
        self.assertEqual(self.judged()[0], its + "no shard has a log")
        result["status"] = "FAILED"  # its part has said why, and it lacks programs
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS} is FAILED in part {part} instead of PASSED"])
        result.update(status="PASSED", shards=good)
        good[2]["says"]["programs"].remove(program)
        self.assertEqual(self.judged(), [f"{upstream.VARIANTS}, {program} ran in no share"])

    def test_a_share_that_is_not_good_hides_nothing_of_the_others(self):
        """It lacks programs, and so does the run then. But each of the others still has to have all its shards."""
        label, its = upstream.VARIANTS, f"{upstream.VARIANTS}, share 2/4: shard 4 of 4 didn't run in run 1"
        first, second = upstream.VARIANTS_PARTS[:2]
        self.found[second][label]["shards"].pop()
        self.assertEqual(self.judged()[0], its)
        self.found[first][label]["status"] = "FAILED"
        self.assertEqual(self.judged(), [f"{label} is FAILED in part {first} instead of PASSED", its])
        shares = [self.found[part][label] for part in upstream.VARIANTS_PARTS]
        self.assertEqual(upstream.lost_shards(shares), [its.removeprefix(f"{label}, ")])  # for whoever has no list
        del self.found[first][label]
        self.assertEqual(self.judged(), [f"{label} has no result from part {first}", its])
        # One in a part that was to have none isn't there for whoever counts what ran.
        self.setUp()
        self.found[5][label] = {"status": "NO RESULT"}
        self.assertEqual(self.judged(), [])
        self.found[second][label]["shards"].pop()
        self.assertEqual(self.judged()[0], its)

    def test_a_build_cannot_answer_for_one_of_the_four_shares(self):
        label = upstream.VARIANTS
        shares = [self.found[p][label] for p in upstream.VARIANTS_PARTS]
        for part, share in zip(upstream.VARIANTS_PARTS, shares):
            for word in ("BUILT", "PASSED part"):
                share["status"] = word
                self.assertEqual(self.judged(), [f"{label} is {word} in part {part} instead of PASSED"])
                self.assertFalse(upstream.is_good(label, upstream.all_variants(shares)))
            share["status"] = "PASSED"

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
        self.plan, self.found = {"targets": {}, "parts": [[] for _ in range(PARTS)]}, {part: {} for part in range(1, PARTS + 1)}
        self.assertEqual(self.judged(), ["the list is empty"])

    def test_what_failed_has_a_result_and_words_about_a_build_are_no_target(self):
        """A part is red for both by itself."""
        self.found[5]["the build of //lib:lib"] = {"status": "FAILED"}
        self.assertEqual(self.judged(), [])
        part = self.part_of("//p007:x_test")
        self.found[part]["//p007:x_test"]["status"] = "FAILED"
        self.assertEqual(self.judged(), [f"//p007:x_test is FAILED in part {part} instead of PASSED"])

    def test_only_a_test_with_that_tag_may_wait_for_another_processor(self):
        part = self.part_of("//wide:x_test")
        for word in (upstream.NOT_RUN, "PASSED"):
            self.found[part]["//wide:x_test"]["status"] = word
            self.assertEqual(self.judged(), [])
        part = self.part_of("//p007:x_test")
        self.found[part]["//p007:x_test"]["status"] = upstream.NOT_RUN
        self.assertEqual(self.judged(), [f"//p007:x_test is {upstream.NOT_RUN} in part {part} instead of PASSED"])

    def test_a_list_that_asks_for_a_word_no_target_can_need_is_refused(self):
        """It isn't the fault of a part, so no part is named for it."""
        for label, bad in product(("//p007:x_test", "//p007:program", upstream.VARIANTS), NOBODY_NEEDS):
            said = f"list.json says that {label} needs {bad!r}, and not one of"
            with self.subTest(label, bad=bad), mock.patch.dict(self.plan["targets"], {label: bad}):
                self.assertRaisesRegex(SystemExit, re.escape(said), self.judged)

    def test_many_faults_are_cut_short_but_counted(self):
        self.found = {part: {"//gone:z_test": {"status": "PASSED"}} for part in self.found}
        self.assertEqual(len(self.judged()), 60)

    def test_one_large_machine_has_one_part(self):
        rules = self.rules
        with mock.patch.multiple(upstream, all_targets=lambda _: rules), contextlib.redirect_stdout(io.StringIO()) as out:
            upstream.planned("1")
            Path("found").mkdir()
            everything = {label: {"status": word} for label, word in self.needed.items()}
            everything[upstream.VARIANTS]["shards"] = shards_for_tests.kept()
            Path("found/results-1-of-1.json").write_text(json.dumps(everything))
            self.assertEqual(upstream.counted("found", "targets-of-1.json"), 0)
        self.assertIn(f"PASS {len(rules)} targets, and {len(rules)} results from 1 parts", out.getvalue())

    def test_the_workflow_lists_as_many_parts_as_it_has_and_always_counts(self):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        jobs = dict(re.findall(r"(?ms)^  ([\w-]+):\n(.*?)(?=^  \S|\Z)", text))
        [matrix] = re.findall(r"part: \$\{\{ fromJSON\(inputs\.machine && '\[1\]' \|\| '(.*?)'\) \}\}", jobs["test"])
        self.assertEqual(json.loads(matrix), list(range(1, PARTS + 1)))
        self.assertIn(f"PARTS: ${{{{ inputs.machine && 1 || {PARTS} }}}}\n", jobs["macos-std"])
        self.assertIn('run: tools/ci/measure.py list tools/ci/tests.py list "$PARTS"', jobs["macos-std"])
        [step] = [it for it in jobs["all-tests"].split("\n      - ") if "tools/ci/tests.py counted" in it]
        self.assertIn("if: ${{ !cancelled() && steps.checkout.outcome == 'success' }}\n", step)
        self.assertRegex(step, r"(?m)^        run: tools/ci/tests\.py counted found listed/targets-of-\*\.json$")
        self.assertNotIn("continue-on-error", step)


class Words(unittest.TestCase):
    """Whoever reads results takes only the word that the kind of a target needs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)

    def good(self, said):
        """Whether a report is green. If not, it has to name what isn't good, or say that something is gone."""
        red = any("//" in line for line in said[1:]) or said[0].startswith("FAIL without the results of all targets")
        self.assertEqual(said[0].startswith("PASS"), not red, said)
        return said[0].startswith("PASS")

    def green(self, *parts, needed):
        """Which readers find the results of these parts good."""
        place, numbers = Path(tempfile.mkdtemp(dir=".")), range(1, len(parts) + 1)
        for number, its in zip(numbers, parts):
            file = place / f"part/{number}/results-{number}-of-{len(parts)}.json"
            file.parent.mkdir(parents=True)
            file.write_text(json.dumps(its))
        counted = place / "part"
        if len(parts) == len(upstream.VARIANTS_PARTS):  # the four shares have their own places among the 17
            counted, its = place / "all", dict(zip(upstream.VARIANTS_PARTS, parts))
            counted.mkdir()
            parts = [its.get(part, {}) for part in range(1, PARTS + 1)]
            for part, results in enumerate(parts, 1):
                (counted / f"results-{part}-of-{PARTS}.json").write_text(json.dumps(results))
        (place / "list.json").write_text(json.dumps({"targets": needed, "parts": [list(its) for its in parts]}))

        def main(_, __, *left):
            Path("results-rest-of-1.json").write_text(json.dumps({label: {"status": "PASSED"} for label in left}))

        def development():
            found, whole = upstream.gathered(place / "part")
            return self.good(on_github.verdict(True, whole, found, "", str))

        def release(*names, **how):
            row, run = ready.Row(1), SimpleNamespace(name="the run", folder=place)
            run.artifact = lambda name: place / "part" / name.split("-")[1]
            ready.Report.results(None, row, run, names, **how)
            return not row.missing

        kind = "variants" if len(numbers) > 1 else "programs"
        readers = {
            "counted": lambda: upstream.counted(counted, place / "list.json") == 0,
            "the parts": lambda: all([self.good(upstream.report(its)) for its in parts if its]),
            "rest": lambda: upstream.rest(place / "part") == 0,
            "./dev test": development,
            "a release on x86-64": lambda: release(*(f"part-{number}" for number in numbers), whole=True),
            "a release on ARM64": lambda: release(*(f"{kind}-{number}-{len(numbers)}" for number in numbers)),
        }

        def reads(reader):
            try:
                return readers[reader]()
            except SystemExit as ended:  # the file says something that can't be
                self.assertRegex(str(ended), r"^error: .*\.json says that //\S+ needs .*, and not one of PASSED")
                return False

        with contextlib.redirect_stdout(None), mock.patch.object(upstream, "main", main):
            return {reader for reader in readers if reads(reader)}

    def test_each_word_in_the_place_of_each_other(self):
        every = self.green({"//a:a": {"status": "BUILT", "hoped": "BUILT"}}, needed={"//a:a": "BUILT"})
        self.assertEqual(len(every), 6)
        for label, needed in {upstream.NAMES: "PASSED", "//p:program": "BUILT", **ODD}.items():
            for word in WORDS:
                right = every if word in (needed, needed == upstream.NOT_RUN and "PASSED") else set()
                if word == upstream.NOT_RUN:  # a release wants it run
                    right = {it for it in right if "release" not in it}
                found = {"//a:a": {"status": "BUILT", "hoped": "BUILT"}, label: {"status": word, "hoped": needed}}
                with self.subTest(label, needed=needed, word=word):
                    self.assertEqual(self.green(found, needed={"//a:a": "BUILT", label: needed}), right)

    def test_no_other_word_can_be_needed(self):
        """Else a result or the list could call FAILED right. Null isn't the same as an old result, which says nothing."""
        for label, good in {upstream.NAMES: "PASSED", "//p:program": "BUILT", upstream.VARIANTS: "PASSED"}.items():
            shards = {"shards": shards_for_tests.kept()} if label == upstream.VARIANTS else {}
            every = self.green({label: {"status": good, "hoped": good} | shards}, needed={label: good})
            self.assertEqual(len(every), 6)
            others = ("BUILT", upstream.NOT_RUN) if label == upstream.VARIANTS else ()
            for bad in (*NOBODY_NEEDS, *others):
                for word in {good, bad} if isinstance(bad, str) else {good}:
                    with self.subTest(label, bad=bad, word=word):
                        found = {label: {"status": word, "hoped": bad} | shards}
                        for needed in (good, bad):
                            self.assertEqual(self.green(found, needed={label: needed}), set())
                        # Only the run itself has the list. The others can't know that it is wrong.
                        found = {label: {"status": word, "hoped": good} | shards}
                        self.assertEqual(self.green(found, needed={label: bad}), every - {"counted"} if word == good else set())
                        found = {label: {"status": word} | shards}
                        self.assertNotIn("counted", self.green(found, needed={label: bad}))

    def test_no_word_of_a_share_hides_that_it_lacks_a_shard(self):
        """The four become one result, which doesn't keep what each of them said that it needs."""
        label, numbers = upstream.VARIANTS, range(1, 5)
        readers = {lost: {"the parts"} for lost in (1, 2)}  # a part counts its shards before it writes that it PASSED
        readers[0] = {"counted", "the parts", "rest", "./dev test", "a release on x86-64", "a release on ARM64"}
        words = [{}, *({"hoped": word} for word in ("PASSED", "BUILT", upstream.NOT_RUN, None, "FAILED"))]
        for number, lost, said in product(numbers, readers, words):
            shares = [{"status": "PASSED", "variants": f"{n}/4", "shards": shards_for_tests.kept(f"{n}/4")} for n in numbers]
            shares[number - 1] |= said
            del shares[number - 1]["shards"][:lost]
            with self.subTest(share=number, lost=lost, said=said):
                right = readers[lost] if said.get("hoped", "PASSED") == "PASSED" else set()
                self.assertEqual(self.green(*({label: share} for share in shares), needed={label: "PASSED"}), right)

    def test_no_share_says_anything_of_its_shards(self):
        """So it was before they were counted. Results that say what they need are newer."""
        label, readers = upstream.VARIANTS, {"the parts", "rest", "./dev test", "a release on x86-64"}
        for count, said in product((1, 4), ({}, {"hoped": "PASSED"})):
            arm64 = {"a release on ARM64"} if count > 1 else set()  # which always has it in shares
            for newer in range(count):
                shares = [{"status": "PASSED"} | ({"variants": f"{n}/{count}"} if count > 1 else {}) for n in range(1, count + 1)]
                shares[newer] |= said
                with self.subTest(count=count, newer=newer, said=said):
                    found = self.green(*({label: share} for share in shares), needed={label: "PASSED"})
                    self.assertEqual(found & (readers | arm64 | {"counted"}), {"the parts"} if said else readers | arm64)

    def test_results_from_before_they_said_what_they_need(self):
        """The list still knows it. Others can only refuse a word that nobody gives to what is good."""
        needed = {upstream.NAMES: "PASSED", "//p:program": "BUILT", "//wide:x_test": upstream.NOT_RUN}
        for word in WORDS:
            found = {label: {"status": needed[label]} for label in needed} | {upstream.NAMES: {"status": word}}
            right = {"the parts", "rest", "./dev test"} if word in ("PASSED", "BUILT", upstream.NOT_RUN) else set()
            if word == "PASSED":
                right.add("counted")
            with self.subTest(word):
                self.assertEqual(self.green(found, needed=needed), right)

    def test_the_longest_test_has_to_pass_in_whatever_form(self):
        label, shares = upstream.VARIANTS, [f"{n}/4" for n in range(1, 5)]
        forms = {
            "before shards, whole": [{}],
            "before shards, in four": [{"variants": share} for share in shares],
            "whole": [{"shards": shards_for_tests.kept()}],
            "in four": [{"variants": share, "shards": shards_for_tests.kept(share)} for share in shares],
        }
        for form, parts in forms.items():
            for bad in range(len(parts)):
                for word in WORDS:
                    its = [{label: {"status": word if n == bad else "PASSED"} | it} for n, it in enumerate(parts)]
                    with self.subTest(form, bad=bad, word=word):
                        right = {"the parts", "rest", "./dev test", "a release on x86-64", "a release on ARM64"}
                        right = right | (set() if "before" in form else {"counted"}) if word == "PASSED" else set()
                        self.assertEqual(self.green(*its, needed={label: "PASSED"}), right)

    def test_a_release_counts_what_passed_and_nothing_that_was_only_built(self):
        row = ready.Row(1)
        found = dict.fromkeys(("//a:x_test", "//a:checks", "//a:more", "//a:x_test with ordered loads"), "PASSED")
        found |= {"//a:y_test": "BUILT", "//a:program": "BUILT"}
        ready.Report.count(None, row, "tests", {label: {"status": word} for label, word in found.items()}, "")
        self.assertEqual(row.facts, ["3 tests passed"])


if __name__ == "__main__":
    unittest.main()
