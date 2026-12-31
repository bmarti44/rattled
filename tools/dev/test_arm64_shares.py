# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the ARM64 jobs with plain and with ordered loads share their proofs, and what each fault leads to."""

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import arm64_shares as pairs  # noqa: E402

ASSEMBLER = "//compiler/backend/x86/assembler:assembler"
SOURCE = "//compiler/cli/source-hash:compiler_source"


def label_of(word, package=""):
    if word.startswith(":"):
        return f"//{package}{word}"
    return word if ":" in word else f"{word}:{word.rpartition('/')[2]}"


def words(tree):
    return {it.value for it in ast.walk(tree) if isinstance(it, ast.Constant) and isinstance(it.value, str)}


class Needs:
    """What a crate needs, from the BUILD files, which Python can read, and from what a target's table adds. It takes all
    branches of a `select`, so it says too much rather than too little."""

    def __init__(self, target):
        self.more, self.packages = {}, {}
        for table in (f"{target}/table.bzl", "cpu/arm64/table.bzl"):
            for call in self.calls(ROOT / "rattle/targets" / table):
                for word in call.keywords:
                    if word.arg == "deps":
                        for crate, needs in zip(word.value.keys, word.value.values):
                            self.more.setdefault(label_of(crate.value), set()).update(map(label_of, words(needs)))

    def calls(self, file):
        return [it for it in ast.walk(ast.parse(file.read_text(encoding="utf-8"))) if isinstance(it, ast.Call)]

    def of(self, label):
        package, _, name = label.removeprefix("//").partition(":")
        if package not in self.packages:
            found = self.packages[package] = {}
            file = ROOT / "rattle" / package / "BUILD.bazel"
            for call in self.calls(file) if file.is_file() else ():
                its = {word.arg: word.value for word in call.keywords}
                if isinstance(its.get("name"), ast.Constant):
                    needs = set().union(*(words(its[part]) for part in ("deps", "logic", "base") if part in its))
                    found[its["name"].value] = {label_of(it, package) for it in needs if it.startswith(("//", ":"))}
        # NAME.tests is the same crate with its tests.
        return self.packages[package].get(name.removesuffix(".tests"), set()) | self.more.get(label, set())

    def below(self, label):
        found, waiting = set(), [label]
        while waiting:
            if (it := waiting.pop()) not in found:
                found.add(it)
                waiting += self.of(it)
        return found


class Plan(unittest.TestCase):
    def test_no_crate_in_the_table_depends_on_the_order_of_loads(self):
        """Its steps would have two keys. Then each job makes them itself, and has too few to make again."""
        for target in pairs.TARGETS:
            needs = Needs(target)
            for label in (label for its in pairs.plan(target).values() for label in its):
                self.assertFalse(needs.below(label) & {ASSEMBLER, SOURCE}, f"{label}, {target}")

    def test_the_needs_that_this_finds_are_those_that_differed(self):
        """In run 52993165883 these had another key with the other loads, the last one on macOS alone."""
        for target in pairs.TARGETS:
            needs = Needs(target)
            for label in ("//compiler/backend/x86/assembler:assembler", "//compiler/backend/runtime:runtime"):
                self.assertIn(ASSEMBLER, needs.below(label))
            file = needs.below("//compiler/cli/executable:executable_file")
            self.assertEqual(ASSEMBLER in file, target == "aarch64-macos")

    def test_the_table_names_crates_that_exist(self):
        for label, seconds in pairs.table().items():
            package, _, name = label.removeprefix("//").partition(":")
            text = (ROOT / "rattle" / package / "BUILD.bazel").read_text(encoding="utf-8")
            self.assertIn(f'"{name.removesuffix(".tests")}"', text, label)
            self.assertLessEqual(set(seconds), {"linux", "macos"})

    def test_each_crate_has_one_maker_and_both_jobs_have_as_much_to_do(self):
        for target in pairs.TARGETS:
            plan, system = pairs.plan(target), target.removeprefix("aarch64-")
            labels = [label for its in plan.values() for label in its]
            self.assertEqual(sorted(labels), sorted(label for label, seconds in pairs.table().items() if system in seconds))
            self.assertFalse(pairs.steps(target, "plain") & pairs.steps(target, "ordered"))
            halves = [sum(pairs.table()[label][system] for label in plan[loads]) for loads in pairs.LOADS]
            self.assertLess(max(halves), 1.02 * min(halves))


if __name__ == "__main__":
    unittest.main()
