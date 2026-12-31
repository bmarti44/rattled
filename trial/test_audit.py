#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The verdict on made-up runs, and the comparison of made-up modules. The job starts with these, before it builds anything."""
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import pilot  # noqa: E402

LIMITS, EXPECTED = (audit.read(audit.HERE / name) for name in ("limits.json", "expected.json"))
CRATE = "simplify"
BASE = dict(generation_s=86.0, generation_cpu_s=250.0, check_s=330.0, check_cpu_s=1230.0, peak_mib=10000.0)
NOISE = {"A1": 0.0, "B1": 0.3, "B2": -0.4, "A2": 0.6}


def runs(noise=1, build=0, **added):
    """Four runs with a little noise. `added` says how much more B has of each thing, once or as a pair for B1 and B2."""
    found = {}
    for tag in audit.ORDER:
        row = {}
        for key, value in BASE.items():
            more = added.get(key, 0)
            more = more if isinstance(more, tuple) else (more, more)
            row[key] = value + noise*NOISE[tag] + (more[int(tag[1])-1] if tag[0] == "B" else 0)
        row["command_s"] = row["generation_s"] + row["check_s"] + 2
        row.update(kernels_s=980.0, cpu_lower_s=row["generation_cpu_s"]+row["check_cpu_s"])
        targets = {target: dict(row, declarations=300000 + (EXPECTED[target.split(":")[1]]["names"] if tag[0] == "B" else 0))
                   for target in audit.TARGETS}
        wall = sum(row["command_s"] for row in targets.values()) + (build if tag[0] == "B" else 0)
        found[tag] = dict(targets=targets, build=dict(wall_s=wall, cpu_s=2900.0))
    return found


GAIN = dict(check_s=-12, check_cpu_s=-46)


class Verdict(unittest.TestCase):
    def claim(self, crate=CRATE, limits=LIMITS, **words):
        return audit.compare(runs(**words), limits, EXPECTED)["claims"][crate]

    def test_a_gain_names_the_whole_command(self):
        said = self.claim(**GAIN)
        self.assertRegex(said, r"^gain, as expected: 12\.\d+ s of the AnTT check\. The whole command took \d+\.\d+ s less")

    def test_a_longer_command_is_a_loss_whatever_the_check_shows(self):
        for more in (40, (12.5, 14.5)):
            self.assertEqual(self.claim(generation_s=more, **GAIN), "loss: the whole command takes longer with the patch in both pairs", more)
        # In the second case that is by less than equal runs differ. It counts all the same.
        rows = audit.compare(runs(generation_s=(12.5, 14.5), **GAIN), LIMITS, EXPECTED)["differences"][CRATE]
        self.assertEqual(rows["command_s"]["result"], "not resolved")

    def test_longer_together_is_a_loss_for_both(self):
        for crate in ("resolve", "simplify"):
            self.assertRegex(self.claim(crate, build=60, **GAIN), "^loss: the two theorems together take longer")

    def test_an_unresolved_command_leaves_only_the_check(self):
        for more in ((13, 11), (20, -3), (11.5, 12.5)):
            said = self.claim(generation_s=more, **GAIN)
            self.assertRegex(said, r"^gain, as expected: .*The whole command is not resolved .*no shorter run\.", more)

    def test_each_gain_names_generation_as_its_control(self):
        for more in (0, (9, -3)):
            self.assertRegex(self.claim(generation_s=more, **GAIN), r"Generation, .*, is not resolved \(.* s less\)\.$", more)
        slow = runs()
        for tag in ("A1", "A2"):  # a machine that is slower in A1 and A2
            for row in slow[tag]["targets"].values():
                row.update({key: 1.03*row[key] for key in BASE if key != "peak_mib"}, command_s=1.03*row["command_s"])
        said = audit.compare(slow, LIMITS, EXPECTED)["claims"][CRATE]
        self.assertRegex(said, r"^gain, .*also differs in both pairs \(.*a part of this can be the machine\.$")

    def test_a_longer_check_is_a_loss_even_if_the_command_is_shorter(self):
        for words in (dict(check_s=6, check_cpu_s=20), dict(check_s=-6, check_cpu_s=20), dict(check_s=6)):
            self.assertEqual(self.claim(generation_s=-60, **words), "loss: the AnTT check takes longer with the patch")

    def test_both_clocks_and_both_pairs_have_to_show_it(self):
        for words in (
            dict(check_s=-12),  # processor time unchanged
            dict(check_cpu_s=-46),  # wall time unchanged
            dict(check_s=(-12, 3), check_cpu_s=(-46, 9)),  # the pairs disagree
            dict(check_s=(-9, -1), check_cpu_s=-46),  # B1 and B2 differ by more than the smaller pair
        ):
            self.assertEqual(self.claim(**words), "no gain shown", words)
        self.assertEqual(self.claim(check_s=-2, check_cpu_s=-9, noise=4), "no gain shown")

    def test_memory_counts_what_lies_in_swap(self):
        self.assertRegex(self.claim(peak_mib=600, **GAIN), r"^refused: .* over 5% higher in both pairs$")
        self.assertRegex(self.claim(peak_mib=(600, 400), **GAIN), r"^gain")

    def test_a_gain_beyond_the_estimate_needs_an_explanation(self):
        self.assertRegex(self.claim(check_s=-24, check_cpu_s=-90), r"^not claimed: 2[34]\.\d+ s is more than")
        self.assertRegex(self.claim("resolve", check_s=-24, check_cpu_s=-90), r"^gain, as expected")
        self.assertRegex(self.claim(check_s=-19, check_cpu_s=-70), r"^gain, more than expected")
        self.assertRegex(self.claim(check_s=-4, check_cpu_s=-15), r"^gain, less than expected")

    def test_three_runs_give_differences_and_no_claim(self):
        some = runs(**GAIN)
        del some["A2"]
        result = audit.compare(some, LIMITS, EXPECTED)
        self.assertEqual(result["claims"], {})
        self.assertEqual(result["differences"][CRATE]["check_s"], {"A1_minus_B1": 11.7, "B1_minus_B2": 0.7, "result": "incomplete"})

    def test_different_work_is_refused(self):
        for tag in ("A2", "B2"):
            other = runs()
            other[tag]["targets"][audit.TARGETS[1]]["declarations"] += 1
            self.assertRaises(ValueError, audit.compare, other, LIMITS, EXPECTED)

    def test_processor_time_where_the_check_begins(self):
        series = [[1.0, 100], [2.0, 300], [3.0, 700]]
        self.assertEqual([audit.ticks_at(series, age) for age in (1.5, 2.0, 2.5)], [200, 300, 500])
        self.assertRaises(ValueError, audit.ticks_at, series, 3.0)


def number(value):
    found = b""
    while value > 127:
        found, value = found + bytes([value & 127 | 128]), value >> 7
    return found + bytes([value])


KIND = {word: at for at, word in audit.KINDS.items()}


def made(rows, items=b"items", **head):
    """A checked module with these rows {(kind, name): 32 bytes}, as AnTT writes one."""
    names = sorted({name for _, name in rows})
    shows = b"ARD2" + number(len(names)) + b"".join(number(len(name.encode())) + name.encode() for name in names) + number(len(rows))
    for (kind, name), digest in rows.items():
        shows += bytes([KIND[kind]]) + number(names.index(name)) + digest + b"\0"
    lines = dict({"antt-checked": "98", "module": "M", "axioms": "[]", "limits": "steps 5", "content": "c",
                  "declarations": str(sum(kind == "scope" for kind, _ in rows)), "shows": str(len(shows)), "reads": "complete 1 4"}, **head)
    body = items + shows + b"read"
    return "".join(f"--@ {key} {value}\n" for key, value in lines.items()).encode() + b"--@ body " + str(len(body)).encode() + b"\n" + body


class Modules(unittest.TestCase):
    TOP = "Rattle-resolve-crate-"
    RULES = dict(added=[TOP+"proofs.Answers.X.f-hand"], gone=[TOP+"answers.f-hand"], changed={TOP+"theorems.f": ["body"]})

    def folder(self, found, **other):
        """The modules of one arm. `other` replaces the rows, the items or a line of the head of one of them."""
        for file, rows in found.items():
            owner, data = file.removesuffix(".oantt"), {}
            for at, name in enumerate(rows):
                for part, item in enumerate((f"{owner}.@{{{name}}}", f"{owner}.{name}", f"{owner}.{name}.@unfolding")):
                    data |= {(kind, item): kind[:1].encode()*32 for kind in ("statement", "body", "axioms")}
                    data["place", item] = (3*at+part).to_bytes(8, "big") + bytes(24)
                data |= {("scope", f"{owner}.{name}"): b"c"*32, ("spelling", f"all {name}"): b"s"*32}
            data["spelling", "all ."] = str(sorted(rows)).encode()[:32].ljust(32)
            changes = other.get(file, {})
            data.update(changes.get("rows", {}))
            yield file, made(data, changes.get("items", b"items" + str(sorted(rows)).encode()), **changes.get("head", {}))

    def found(self, change=None, b=None, more=()):
        a = {self.TOP+"answers-'.piece'1.oantt": ["f-goal", "f-hand", "g-goal"], self.TOP+"proofs.Answers.oantt": ["old"],
             self.TOP+"answers-'.piece'3.oantt": ["h"], self.TOP+"proofs.Answers.X.oantt": ["more"], self.TOP+"theorems-'.piece'2.oantt": ["f", "g"], self.TOP+"src.oantt": ["s"]}
        new = {self.TOP+"answers-'.piece'1.oantt": ["f-goal", "g-goal"], self.TOP+"answers-'.piece'3.oantt": ["h"],
               self.TOP+"proofs.Answers.oantt": ["old", "f-goal-grind_first?"],
               self.TOP+"proofs.Answers.X.oantt": ["more", "f-hand"], self.TOP+"theorems-'.piece'2.oantt": ["f", "g"], self.TOP+"src.oantt": ["s"]}
        theorem = self.TOP+"theorems-'.piece'2"
        usual = {theorem+".oantt": dict(rows={("body", theorem+".@{f}"): b"n"*32}, items=b"f mentions the answer by its new name")}
        new = {file: names for file, names in (new | (b or {})).items() if names}
        with tempfile.TemporaryDirectory() as top:
            arms = []
            for arm, files, other in (("A", a, {}), ("B", new, usual | (change or {}))):
                (Path(top, arm)).mkdir()
                arms.append(Path(top, arm))
                for file in ("judged", *more):
                    Path(top, arm, file).write_text(arm)
                for file, data in self.folder(files, **other):
                    Path(top, arm, file).write_bytes(data)
            compared = audit.compare_caches(*arms)
            # What is kept for a later look says the same as the folders themselves.
            self.assertEqual(audit.pack(Path(top, "kept"), *arms), [])
            with tarfile.open(Path(top, "kept")) as kept:
                kept.extractall(Path(top, "again"), filter="data")
            again = audit.compare_caches(*(Path(top, "again", arm) for arm in "AB"))
            self.assertLess(again["modules"], compared["modules"])
            self.assertEqual(again | {"modules": 0}, compared | {"modules": 0})
            self.assertEqual(audit.pack(Path(top, "none"), *arms, most=0), sorted([*compared["different"], *compared["other_files"], *compared["only_in_one"]],
                                                                                 key=lambda name: ("-crate-" not in name, name)))
            return [row[0] for row in audit.unexpected("resolve", compared, ["f-goal"], self.RULES)]

    def test_what_the_patch_has_to_change_is_allowed(self):
        self.assertEqual(self.found(), [])
        for piece in "13":
            self.assertEqual(self.found({self.TOP+f"answers-'.piece'{piece}.oantt": dict(head={"content": "d", "reads": "complete 0 4"})}), [])

    def test_everything_else_is_refused(self):
        answers, source, theorems = (self.TOP+name for name in ("answers-'.piece'1", "src", "theorems-'.piece'2"))
        for change, said in (
            ({answers+".oantt": dict(rows={("body", answers+".@{f-goal}"): b"x"*32})}, "changed"),  # another proof of a named goal
            ({answers+".oantt": dict(rows={("statement", answers+".g-goal"): b"x"*32})}, "changed"),
            ({answers+".oantt": dict(rows={("axioms", answers+".g-goal"): b"x"*32})}, "changed"),
            ({answers+".oantt": dict(rows={("statement", answers+".f-goal.@unfolding"): b"x"*32})}, "changed"),
            ({answers+".oantt": dict(rows={("scope", answers+".f-goal"): b"x"*32})}, "changed"),
            ({answers+".oantt": dict(rows={("spelling", "pub f-goal"): b"x"*32})}, "changed"),
            ({source+".oantt": dict(rows={("spelling", "all ."): b"x"*32})}, "items"),
            ({answers+".oantt": dict(rows={("place", answers+".f-goal"): b"\1"*32})}, "order"),
            ({theorems+".oantt": dict(rows={("body", theorems+".g"): b"x"*32})}, "changed"),
            ({theorems+".oantt": dict(rows={("statement", theorems+".f"): b"x"*32})}, "changed"),
            ({theorems+".oantt": dict(head={"axioms": "[\"choice\"]"})}, "head"),
            ({answers+".oantt": dict(head={"limits": "steps 6"})}, "head"),
            ({answers+".oantt": dict(head={"kernel": "another"})}, "head"),
            ({self.TOP+"answers-'.piece'3.oantt": dict(head={"imports-written": "more"})}, "head"),  # with the same declarations
            ({source+".oantt": dict(head={"content": "d"})}, "another module"),
            ({theorems+".oantt": dict(items=b"other")}, "items"),
        ):
            self.assertIn(said, self.found(change), change)

    def test_another_set_of_declarations_is_refused(self):
        with self.assertRaises(ValueError):
            audit.shown(b"ARD2" + number(1) + number(1) + b"n" + number(1) + b"\1\0" + bytes(32) + b"\0more")
        names, answers = self.TOP+"proofs.Answers.oantt", self.TOP+"answers-'.piece'1.oantt"
        self.assertEqual(self.found(b={self.TOP+"src.oantt": None}), ["file in one only"])
        self.assertEqual(self.found(b={names: ["old"]}), ["added"])  # a name is missing
        self.assertEqual(self.found(b={names: ["old", "f-goal-grind_first?", "g-goal-grind_first?"]}), ["added"])
        self.assertEqual(self.found(b={answers: ["f-goal"]}), ["gone"])
        self.assertEqual(self.found({answers: dict(head={"declarations": "3"})}), ["count"])  # one is gone, so it can't be the same number
        self.assertEqual(self.found(more=["other"]), ["another file"])


class Refusal(unittest.TestCase):
    LINE = "ERROR: /home/r/BUILD.bazel:7:15: Checking the theorem of {label} failed: (Exit 1): rattle failed: error executing\n\n"
    SAID = ("error: `{function}` has goals that its tactic doesn't prove\n   --> {folder}/{source}:171:5\n"
            "    goal {goal}, line 177 : some type\n\nfound 1 error\n")

    def log(self, said=SAID, **words):
        found = "INFO: Analyzed 2 targets.\n"
        for label, (_, _, _, function, goal, source) in pilot.FALSE.items():
            found += (self.LINE + said).format(**(dict(label=label, function=function, goal=goal, source=source, folder=label[2:].split(":")[0]) | words))
        return found + "INFO: Found 2 targets...\nERROR: Build did NOT complete successfully\n"

    def test_only_the_false_goal_is_refused(self):
        for label in pilot.FALSE:
            self.assertTrue(pilot.check_rejection(self.log(), label))
            for wrong in (self.log(goal="returns"), self.log(function="other"), self.log(source="src/other.rt"), self.log(label="//other:other"),
                          self.log(said=self.SAID.replace("found 1", "found 2")), self.log(said=self.SAID+"thread panicked at x\n"),
                          self.log(said=self.SAID.replace("some type\n", "some type\n    goal returns, line 9 : more\n"))):
                self.assertFalse(pilot.check_rejection(wrong, label), wrong)


if __name__ == "__main__":
    unittest.main()
