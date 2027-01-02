#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Planted gaps for the walk of walk.py: a way into the evidence, a module that is gone, a name that several crates have, and
wrong controls."""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import made
import walk

FINDING, FAR = "RattleDescriptions.Linking.Finding", "RattleStatements.Far"
SLICE = "Rattle-core-mir-'-'"


class Walk(unittest.TestCase):
    """Two crates of one run. Both have a slice of `core` by one name, and only that of `b` names `inherited_index`."""

    def setUp(self):
        self.logic = {"A": self.logics(b"old"), "B": self.logics(b"new")}
        self.crates = {
            "a/b/b.contracts.cache": {"Rattle-b-contracts": ["Prim.Nat"]},
            "a/c/c.contracts.cache": {"Rattle-c-contracts": ["Prim.Nat"]},
            "a/b/b.theorem.cache": {
                "Rattle-b-crate-goals-'.piece'1": [SLICE + ".x", "Rattle-b-contracts.x"],
                SLICE: [FINDING + ".inherited_index"],
            },
            "a/c/c.theorem.cache": {"Rattle-c-crate-goals": [SLICE + ".x"], SLICE: ["Prim.Nat"]},
        }
        self.labels, self.imports = ["//a/b:b", "//a/c:c"], {}

    def logics(self, text, found="Prim.Nat"):
        """The commits change the evidence, and a definition that no goal reaches"""
        return {
            walk.EVIDENCE: [("Evidence", ["Prim.Nat"], [text]), ("relaxed_by", ["Prim.Nat"], [b"1"])],
            FAR: [("find_use", ["Prim.Nat"], [text])],
            FINDING: [("inherited_index", [found], [b"1"]), ("other", ["Prim.Nat"], [b"1"])],
        }

    def found(self, drop=None):
        modules, index = {}, {"labels": self.labels}
        for arm, logic in self.logic.items():
            index[arm] = {
                "l.logic": {"logic": None, "modules": {}},
                **{folder: {"logic": "l.logic", "modules": {}} for folder in self.crates},
            }
            for folder, them in (
                {"l.logic": logic} | {f: {m: [("x", names, [b"1"])] for m, names in it.items()} for f, it in self.crates.items()}
            ).items():
                for name, items in them.items():
                    data = made.module(name, items, self.imports.get(name, ()))
                    digest = hashlib.sha256(data).hexdigest()
                    modules[digest] = data
                    if (folder, name) != drop:
                        index[arm][folder]["modules"][name] = digest
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
            with zipfile.ZipFile(Path(folder) / "modules.zip", "w") as file:
                for digest, data in modules.items():
                    file.writestr(digest, data)
                file.writestr("index.json", json.dumps(index))
            code = walk.main(Path(folder) / "modules.zip")
        return code, out.getvalue()

    def test_nothing_reaches_a_change(self):
        code, out = self.found()
        self.assertEqual(code, 0, out)
        self.assertIn("no goal and no contract reaches a changed definition\ncomplete, and both controls are right", out)
        self.assertEqual(
            out.count(
                "inherited_index asked for | REACHED: [a/b/b.theorem.cache/Rattle-b-crate-goals-'.piece'1]"
                f" > {SLICE}.x > {FINDING}.inherited_index"
            ),
            2,
            out,
        )

    def test_a_change_that_is_reached_is_named_for_a_reader(self):
        self.crates["a/c/c.theorem.cache"][SLICE] = [FAR + ".find_use"]
        code, out = self.found()
        self.assertEqual(code, 0, out)
        self.assertIn(
            f"TO BE LOOKED AT:\n   {FAR}.find_use another body | A: [a/c/c.theorem.cache/Rattle-c-crate-goals]"
            f" > {SLICE}.x > {FAR}.find_use",
            out,
        )

    def test_a_way_into_the_evidence(self):
        for arm in "AB":
            self.setUp()
            self.logic[arm] = self.logics(b"old" if arm == "A" else b"new", found=walk.EVIDENCE + ".Evidence")
            code, out = self.found()
            self.assertEqual(code, 1, out)
            self.assertIn(f"{arm}: a way into the evidence: [a/b/b.theorem.cache/", out)

    def test_a_module_that_is_gone(self):
        for folder, module, name in (
            ("a/b/b.theorem.cache", SLICE, SLICE + ".x"),
            ("l.logic", FINDING, FINDING + ".inherited_index"),
            ("a/b/b.contracts.cache", "Rattle-b-contracts", "Rattle-b-contracts.x"),
        ):
            code, out = self.found(drop=(folder, module))
            self.assertEqual(code, 1, out)
            self.assertIn(f"A: {name} is in no place, or in several", out)  # also if only the other crate has a slice by this name

    def test_a_piece_that_is_gone_and_that_nobody_names(self):
        piece = "Rattle-c-crate-goals-'.piece'1"
        self.crates["a/c/c.theorem.cache"][piece] = ["Prim.Nat"]
        self.imports["Rattle-c-crate-goals"] = [piece]
        self.assertEqual(self.found()[0], 0)
        code, out = self.found(drop=("a/c/c.theorem.cache", piece))
        self.assertEqual((code, f"A: {piece} is in no place, or in several" in out), (1, True), out)

    def test_a_crate_without_goals(self):
        code, out = self.found(drop=("a/c/c.theorem.cache", "Rattle-c-crate-goals"))
        self.assertEqual((code, "A: //a/c:c has no crate-goals" in out), (1, True), out)

    def test_a_name_in_two_other_places(self):
        self.crates["a/d/d.contracts.cache"] = {"Rattle-b-contracts": ["Prim.Nat"]}
        code, out = self.found()
        self.assertEqual((code, "Rattle-b-contracts.x is in no place, or in several" in out), (1, True), out)

    def test_two_jobs(self):
        one = {"labels": ["//a:a"], "A": {"l": {"logic": None, "modules": {"M": "1"}}}, "B": {}}
        two = {"labels": ["//b:b"], "A": {"l": {"logic": None, "modules": {"M": "1"}}, "b": {"logic": "l", "modules": {}}}, "B": {}}
        both = walk.joined([one, two])
        self.assertEqual((both["labels"], list(both["A"])), (["//a:a", "//b:b"], ["l", "b"]))
        two["A"]["l"]["modules"]["M"] = "2"
        with self.assertRaisesRegex(ValueError, "two jobs made other files"):
            walk.joined([one, two])

    def test_controls_and_no_change(self):
        self.crates["a/b/b.theorem.cache"][SLICE] = ["Prim.Nat"]
        self.assertIn(f"the control {FINDING}.inherited_index should be reached", self.found()[1])
        self.setUp()
        del self.logic["A"][walk.EVIDENCE][1]
        self.assertIn("A: the control RattleChecker.Generics.Evidence.relaxed_by should be there and not reached", self.found()[1])
        self.setUp()
        self.logic["B"] = self.logic["A"]
        self.assertIn("no change", self.found()[1])


if __name__ == "__main__":
    unittest.main()
