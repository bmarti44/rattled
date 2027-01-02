#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Planted differences for the comparison of batch.py. Each has to be named, and two equal runs have none."""

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch
import made

LABEL = "//a/b:b"


H = "0123456789abcdef" * 4


def record(read=(H,), wrote=H, checked='"M"', root="the folders sha256:" + H):
    """As antt-facade/src/records.rs writes it"""
    read = ",".join(f'"{it}"' for it in read)
    return f'{{"checked":[{checked}],"lines":{{}},"read":[{read}],"root":"{root}","wrote":"{wrote}"}}\n'.encode()


def part(content="1", shows=b"hash", seal="2"):
    """A module as an interface carries it"""
    lines = ["antt-checked 98", f"seal {seal}", "module M", "part 0", f"content sha256:{content}", f"digest xxh64:{seal}"]
    return "\n".join(f"--@ {it}" for it in lines).encode() + b"\n--@ body 9\nAPT3" + shows


def stamped(
    compiler="0123456789abcdef",
    hashes=("1", "2"),
    axioms=(),
    contents=b"contents",
    names=("RattleChecker", "std"),
    paths=" A.antt",
    modules=None,
):
    contents = made.interface(contents, {"M": part()} if modules is None else dict(modules))
    lines = "".join(f"{n} {h * 64}{paths}\n" for n, h in zip(names, hashes)) + "".join(f"axiom: {a}\n" for a in axioms)
    return f"rattle {compiler} proof\n".encode() + (3).to_bytes(8, "little") + b"abc" + lines.encode() + b"\0" + contents


def run(**words):
    files = {
        "stamped": {"a/b/b.contracts": batch.taken_apart(stamped(**words), True)},
        "question": {"a/b/b.contracts.cache/Rattle-b-contracts.oantt": "q"},
        "answers": {"a/b/b.theorem.cache x": "s"},
        "goals": {"a/b/b.theorem.cache x-goal": "g"},
        "sums": {"a/b/b.theorem.cache x-variants-HASH": 1},
        "proof": {"a/b/b.theorem.cache/Rattle-b-crate-needs.oantt": "p"},
        "other": {"rattle": "Genrule"},
        "unknown": {},
    }
    return [files, {f"RattleContracts {LABEL}": 1, f"RattleTheorem {LABEL}": 1, f"RattleTyping {LABEL}": 1}, []]


def unread(name, whole):
    """Two modules that don't say the same"""
    return {"x": 1}, {"x": 2}


class Compared(unittest.TestCase):
    def setUp(self):
        self.a, self.b = run(), run(compiler="f" * 16, hashes=("3", "2"))

    def both(self, a=None, b=None, changed=("RattleChecker",), read=unread):
        return batch.compared(a or self.a, b or self.b, changed, [LABEL], read)

    def found(self, *runs, **more):
        return [x[0] for x in self.both(*runs, **more)[0]]

    def test_only_what_may_differ(self):
        self.assertEqual(self.found(), [])
        self.b[0]["proof"] = {"another": "proof"}
        self.assertEqual(self.found(), [])
        self.assertEqual(self.both()[1]["proofs that differ"], 2)

    def test_contents_and_head(self):
        other = dict(compiler="f" * 16, hashes=("3", "2"))
        for words in (
            dict(contents=b"Contents"),
            dict(paths=" A.antt\n"),
            dict(contents=b"contents\0"),
            dict(contents=b"contents" + record()),
            dict(paths=" B.antt"),
            dict(names=("RattleChecker", "sta")),
            dict(axioms=["lem"]),
        ):
            self.assertIn("differs after its head, or in it", self.found(b=run(**{**other, **words})), words)
        self.assertIn("other axioms", self.found(b=run(**other, axioms=["lem"])))

    def test_hashes_in_records(self):
        """Only the hashes in a whole record may differ"""

        def found(one, two):
            return self.found(
                a=run(contents=b"a" + one + b"z"), b=run(compiler="f" * 16, hashes=("3", "2"), contents=b"a" + two + b"z")
            )

        other = H[::-1]
        for words in (dict(read=[other]), dict(wrote=other), dict(root="the folders sha256:" + other)):
            self.assertEqual(found(record(), record(**words)), [], words)
        for words in (dict(read=[H, H]), dict(read=[]), dict(checked='"N"'), dict(root="N")):
            self.assertEqual(found(record(), record(**words)), ["differs after its head, or in it"], words)
        text = f'"{H}"'.encode()
        self.assertEqual(found(text, text.replace(b"0", b"1")), ["differs after its head, or in it"])
        self.assertEqual(found(record()[1:], record(wrote=other)[1:]), ["differs after its head, or in it"])

    def test_carried_modules(self):
        def found(*modules):
            return self.both(b=run(compiler="f" * 16, hashes=("3", "2"), modules=modules))

        bad, counts = found(("M", part(shows=b"HASH", seal="3")))
        self.assertEqual(bad, [])
        self.assertEqual(counts["differ as they may"]["carried modules with other hashes"], {"a/b/b.contracts": ["M"]})
        for modules, wanted in (
            ([("M", part(content="3"))], "a carried module says another thing"),
            ([("M", part(shows=b"hash more"))], "a carried module says another thing"),
            ([("N", part())], "carries other modules"),
            ([("M", part()), ("N", part())], "carries other modules"),
            ([], "carries other modules"),
        ):
            self.assertEqual([it[0] for it in found(*modules)[0]], [wanted], modules)
        whole = stamped()
        for bad in (
            stamped(modules=[("M", part().replace(b"--@ content", b"--@ contents"))]),
            whole[:-8] + (1000).to_bytes(8, "little"),
            whole.replace(b"blocksum", b"blocksu"),
            whole.replace(b"checksum0123", b"checksum1123"),
        ):
            with self.assertRaises(ValueError):
                batch.taken_apart(bad, True)

    def test_hashes_of_libraries(self):
        self.assertEqual(self.found(b=run(compiler="f" * 16, hashes=("3", "4"))), ["the hash of a library that didn't change"])
        self.assertEqual(self.found(b=run(compiler="f" * 16)), ["the same hash for a library that changed"])
        self.assertEqual(self.found(changed=()), ["the hash of a library that didn't change"])

    def test_questions_answers_and_empty_sets(self):
        for which, name in (("question", "differs"), ("answers", "differs"), ("goals", "differs")):
            b = copy.deepcopy(self.b)
            b[0][which] = {k: "other" for k in b[0][which]}
            self.assertEqual(self.found(b=b), [name])
            b[0][which] = {}
            self.assertEqual(self.found(b=b), ["only in one run"])
            a = copy.deepcopy(self.a)
            a[0][which] = {}
            self.assertEqual(self.found(a=a, b=b), ["nothing to compare"])
        empty = [{k: {} for k in self.a[0]}, {}, []]
        self.assertGreaterEqual(len(self.found(a=empty, b=copy.deepcopy(empty))), 7)

    def test_steps_and_missing_outputs(self):
        b = copy.deepcopy(self.b)
        del b[1][f"RattleTheorem {LABEL}"]
        self.assertEqual(self.found(b=b), ["other steps"])
        self.assertIn("no such step", self.found(a=[self.a[0], b[1], []], b=b))
        for step, wanted in (("RattleContracts", []), ("RattleTyping", []), ("RattleTheorem", ["no such step"])):
            runs = [
                [
                    run[0],
                    {
                        "RattleContracts //other:other": 1,
                        **{f"{s} {batch.PROGRAMS[0]}": 1 for s in ("RattleTheorem",) if s != step},
                    },
                    [],
                ]
                for run in (self.a, self.b)
            ]
            self.assertEqual([x[0] for x in batch.compared(*runs, ["RattleChecker"], batch.PROGRAMS, unread)[0]], wanted)
        for name, both in (
            ("a/b/b.theorem.cache", ["a step wrote nothing"]),
            ("a/b/b.contracts.below", ["a step wrote nothing"]),
            ("a/b/b.tests.theorem.cache", []),
        ):
            a, b = copy.deepcopy(self.a), copy.deepcopy(self.b)
            b[2] = [name]
            self.assertIn(
                "other outputs are missing", self.found(b=b) if name == "a/b/b.tests.theorem.cache" else self.found(a=b, b=self.b)
            )
            a[2] = [name]
            self.assertEqual(self.found(a=a, b=b), both)

    def test_files_of_no_known_kind(self):
        for step, wanted in (("RattleTheorem", ["a step of the compiler wrote a file of no known kind"]), ("Genrule", [])):
            a, b = copy.deepcopy(self.a), copy.deepcopy(self.b)
            b[0]["unknown"]["odd"] = step
            self.assertEqual(self.found(a=a, b=b), wanted)
            self.assertEqual(self.both(a, b)[1]["unknown"], [f"{step} odd"])

    def test_more_than_one_compiler(self):
        b = copy.deepcopy(self.b)
        b[0]["stamped"]["a/b/b.theorem"] = batch.taken_apart(stamped(compiler="e" * 16, hashes=("3", "2")), True)
        a = copy.deepcopy(self.a)
        a[0]["stamped"]["a/b/b.theorem"] = batch.taken_apart(stamped(), True)
        self.assertEqual(self.found(a=a, b=b), ["stamped by more than one compiler"])

    def test_one_compiler_for_both(self):
        self.assertEqual(self.found(b=run(hashes=("3", "2"))), ["one compiler wrote both"])

    def test_heads_that_cannot_be_read(self):
        good = stamped()
        for bad in (
            b"",
            b"rattle x proof\n",
            good.replace(b"RattleChecker ", b"RattleChecker"),
            good.replace(b"\0", b""),
            good.replace(b"std ", b"RattleChecker "),
        ):
            with self.assertRaises(ValueError):
                batch.taken_apart(bad, True)


class Listed(unittest.TestCase):
    def test_log(self):
        root = "bazel-out/k8-fastbuild/bin/"

        def log(*steps, between=""):
            with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
                file.write("".join(json.dumps(s, indent=2) + between for s in steps))
                file.flush()
                return batch.listed(Path(file.name))

        def step(outputs, made, **more):
            return {
                "mnemonic": "RattleTheorem",
                "targetLabel": LABEL,
                "listedOutputs": [root + n for n in outputs],
                "commandArgs": ["rattle", "theorem"],
                "actualOutputs": [{"path": root + n, "digest": {"hash": h, "sizeBytes": "1"}} for n, h in made.items()],
                **more,
            }

        found = log(
            step(
                ["b.theorem", "b.theorem.cache"],
                {"b.theorem": "1", "b.theorem.cache/M.oantt": "2"},
                commandArgs=["x", "--checked-logic", root + "a.logic"],
            )
        )
        self.assertEqual(
            found,
            [
                dict(
                    step="RattleTheorem",
                    label=LABEL,
                    logic="a.logic",
                    declared=["b.theorem", "b.theorem.cache"],
                    made={"b.theorem": "1", "b.theorem.cache/M.oantt": "2"},
                )
            ],
        )
        # Bazel writes one right after the other. A line between them may not matter.
        two = step(["x"], {"x": "1"}), step(["y"], {"y": "2"}, targetLabel="//c:c")
        self.assertEqual(log(*two), log(*two, between="\n"))
        self.assertEqual([it["label"] for it in log(*two)], [LABEL, "//c:c"])
        with self.assertRaises(ValueError):
            log(step(["x"], {"x": "1"}), step(["x"], {"x": "2"}))
        with self.assertRaises(ValueError):
            log(two[0], between="\n{\n")
        with self.assertRaises(ValueError):
            log(step(["x"], {"x": "1"}, cacheHit=True))
        for nothing in ((), (step(["x"], {"x": "1"}, exitCode=1),)):
            with self.assertRaises(ValueError):
                log(*nothing)

    def test_kinds(self):
        for name, which in (
            ("x/b.contracts", "stamped"),
            ("x/b.contracts.below", "stamped"),
            ("x/b.tests.theorem", "stamped"),
            ("x/b.typing", "stamped"),
            ("x/b.contracts.cache/Rattle-b-contracts-'.piece'1.oantt", "question"),
            ("x/b.theorem.cache/Rattle-b-crate-goals.oantt", "question"),
            ("x/b.theorem.cache/Rattle-b-specs.Needs.oantt", "question"),
            ("x/b.theorem.cache/Rattle-b-crate-needs-'.piece'12.oantt", "proof"),
            ("x/b.theorem.cache/Rattle-b-crate-needs.oantt", "proof"),
            ("x/b.theorem.cache/Rattle-b-crate-needs.piece'1000014.oantt", "proof"),
            ("x/b.theorem.cache/Rattle-b-crate-answers.piece'3.oantt", "answers"),
            ("x/b.theorem.cache/Rattle-b-crate-goals.piece'10000026.oantt", "question"),
            ("x/b.theorem.cache/Rattle-b-crate-answers-'.piece'1.oantt", "answers"),
            ("compiler/front_logic.logic/RattleChecker.Terms.oantt", None),
            ("x/b.rti", None),
            ("rattle", None),
            ("b.contracts", "stamped"),
        ):
            self.assertEqual(batch.kind(name), which, name)


NEEDS, ANSWERS = "Rattle-b-crate-needs.piece'1", "Rattle-b-crate-answers.piece'2"


class OnDisk(unittest.TestCase):
    """A run of one crate: its three steps, the logic and the compiler's copy, on the disk and in Bazel's list"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "bin"
        self.steps = [
            self.step(
                "RattleLogic", ["l.logic"], {"l.logic/RattleChecker.oantt": made.module("RattleChecker", []), "l.logic/begun": b"1"}
            ),
            self.step("Genrule", ["rattle"], {"rattle": b"r"}),
        ]
        for step, families in batch.FAMILIES.items():
            modules = {f"Rattle-b-{it}": [] for it in families if it not in ("crate-goals", "crate-needs", "crate-answers")}
            if step == "theorem":
                modules |= {
                    "Rattle-b-crate-goals-'.piece'1": ["RattleChecker"],
                    "Rattle-b-crate-goals-'.piece'70": [],
                    NEEDS: ["Rattle-b-crate-goals-'.piece'70", "Rattle-b-contracts"],
                    ANSWERS: [NEEDS],
                }
            self.steps.append(
                self.step(
                    "Rattle" + step.title(),
                    [f"a/b/b.{step}", f"a/b/b.{step}.cache"],
                    {f"a/b/b.{step}": stamped()}
                    | {
                        f"a/b/b.{step}.cache/{m}.oantt": made.module(m, [("x", ["Prim.Nat"], [b"1"])], imports)
                        for m, imports in modules.items()
                    },
                )
            )

    def step(self, name, declared, files):
        for path, data in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_bytes(data)
        return dict(
            step=name,
            label=LABEL,
            logic=None if name in ("RattleLogic", "Genrule") else "l.logic",
            declared=declared,
            made={path: hashlib.sha256(data).hexdigest() for path, data in files.items()},
        )

    def found(self):
        written = batch.Written(self.root)
        missing = written.add(self.steps)
        return [it[0] for it in batch.incomplete(written, self.steps, [LABEL])], written, missing

    def unlist(self, name):
        for step in self.steps:
            step["made"].pop(name, None)

    def test_a_whole_run(self):
        bad, written, missing = self.found()
        self.assertEqual((bad, missing), ([], []))
        made_, steps, _ = batch.read_run(written, self.steps, missing)
        self.assertEqual(
            {k: len(v) for k, v in made_.items()},
            {"stamped": 3, "question": 9, "answers": 1, "goals": 0, "sums": 0, "proof": 1, "other": 3, "unknown": 0},
        )
        self.assertEqual(steps, {f"{it['step']} {LABEL}": 1 for it in self.steps})

    def test_the_list_has_to_fit_the_disk(self):
        goal = "a/b/b.theorem.cache/Rattle-b-crate-goals-'.piece'1.oantt"
        for plant in (
            lambda: self.unlist(goal),
            lambda: (self.root / goal).unlink(),
            lambda: (self.root / goal).write_bytes(b"other"),
            lambda: (self.root / goal).with_name("more.oantt").write_bytes(b"1"),
        ):
            self.setUp()
            plant()
            with self.assertRaisesRegex(ValueError, "the disk and Bazel's list differ.*(goals-'.piece'1|more).oantt"):
                self.found()

    def test_files_without_a_head(self):
        def read(name, data):
            self.setUp()
            self.steps.append(self.step("RattleTyping", [name], {name: data}))
            _, written, missing = self.found()
            return batch.read_run(written, self.steps, missing)[0]["stamped"][name]

        # As in run 53261684176
        for name, data in (("library/core/core.typing", b"passed\n"), ("library/core/core.tests.theorem", b"")):
            self.assertEqual(read(name, data), hashlib.sha256(data).hexdigest())
        for name, data in (
            ("library/core/core.typing", b""),
            ("library/core/core.typing", b"passed"),
            ("library/core/core.theorem", b"passed\n"),
            ("library/core/core.theorem", b""),
            ("library/core/core.tests.theorem", b"passed\n"),
            ("a/c.typing", b"passed\n"),
            ("a/c.typing", b""),
            ("a/c.theorem", b""),
            ("a/c.contracts.below", b""),
        ):
            with self.subTest(name=name, data=data[:9]), self.assertRaises(ValueError):
                read(name, data)
        for name in ("library/core/core.typing", "library/core/core.tests.theorem"):
            self.assertEqual(read(name, stamped())["compiler"], "0123456789abcdef")

    def test_what_both_runs_lack(self):
        def without(piece):
            self.setUp()
            name = f"a/b/b.theorem.cache/Rattle-b-{piece}.oantt"
            self.unlist(name)
            (self.root / name).unlink()
            return self.found()[0]

        # The list and the disk agree. Only what others say about the module shows that it's gone.
        self.assertEqual(without("crate-goals-'.piece'70"), ["a module that another one imports is in no place, or in several"])
        self.assertEqual(without("crate-theorems"), ["no module of this family"])
        self.assertEqual(without("crate-answers.piece'2"), ["no module of this family"])

    def test_what_is_read_later_is_the_listed_file(self):
        written = self.found()[1]
        name = f"a/b/b.theorem.cache/{NEEDS}.oantt"
        self.assertTrue(written.read(name))
        (self.root / name).write_bytes(b"by a faulty compiler")
        with self.assertRaises(ValueError):
            written.read(name)
        with self.assertRaises(KeyError):
            written.read("a/b/b.theorem.cache/another.oantt")

    def test_one_name_in_two_places(self):
        self.steps.append(
            self.step(
                "RattleTheorem",
                ["a/c.theorem.cache"],
                {"a/c.theorem.cache/Rattle-b-contracts.oantt": made.module("Rattle-b-contracts", [])},
            )
        )
        self.assertEqual(self.found()[0], ["a module that another one imports is in no place, or in several"])

    def test_two_pieces_with_one_answer(self):
        folder = "a/c.theorem.cache"
        pieces = {m: made.module(m, [("x", ["Prim.Nat"], [b"1"])]) for m in (ANSWERS, ANSWERS[:-1] + "3")}
        self.steps.append(self.step("RattleTheorem", [folder], {f"{folder}/{m}.oantt": it for m, it in pieces.items()}))
        _, written, missing = self.found()
        with self.assertRaisesRegex(ValueError, "a name in two pieces"):
            batch.read_run(written, self.steps, missing)

    def test_an_output_of_no_known_kind(self):
        self.steps.append(self.step("RattleTheorem", ["odd"], {"odd": b"1"}))
        _, written, missing = self.found()
        self.assertEqual(batch.read_run(written, self.steps, missing)[0]["unknown"], {"odd": "RattleTheorem"})


class Told(unittest.TestCase):
    """What two modules of one name say. In the first run `needs` is one module, in the second it is divided."""

    FOLDER = "a/b/b.theorem.cache"

    def run_of(self, modules):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        written = batch.Written(Path(folder.name).resolve() / "bin")
        files = {f"{self.FOLDER}/{name}.oantt": made.module(name, *words) for name, words in modules.items()}
        for path, data in files.items():
            (written.root / path).parent.mkdir(parents=True, exist_ok=True)
            (written.root / path).write_bytes(data)
        made_ = {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}
        step = dict(step="RattleTheorem", label=LABEL, logic=None, declared=[self.FOLDER], made=made_)
        self.assertEqual(written.add([step]), [])
        return written, step

    def unlike(self, name, one, two, whole=True, needs=("Rattle-b-crate-needs", NEEDS)):
        """What these two don't have alike. Each is the items, the imports and more lines."""
        runs = [
            self.run_of({name: it, **{m: ([("g", [b"1"], [b"1"]), ("h", [b"1"], [b"1"])],) for m in {own, "Rattle-b-crate-needs"}}})
            for it, own in zip((one, two), needs)
        ]
        return batch.unlike(*(batch.told(it, f"{self.FOLDER}/{name}.oantt", ["RattleTyping"], whole) for it, _ in runs))

    def test_only_the_number_of_a_piece_of_proofs(self):
        name, one = "Rattle-b-crate-theorems", ([("x", ["Prim.Nat"], ["Rattle-b-crate-needs.g", b"text"])],)
        self.assertEqual(self.unlike(name, one, ([("x", ["Prim.Nat"], [NEEDS + ".g", b"text"])],)), [])
        for said, rest in (
            (["Prim.Nat"], [NEEDS + ".h", b"text"]),
            (["Prim.Nat"], [NEEDS + ".g", b"Text"]),
            (["Prim.Nat"], [NEEDS + ".g", b"text", b"more"]),
            (["Prim.Int"], [NEEDS + ".g", b"text"]),
            (["Prim.Nat"], ["Rattle-b-crate-needs.piece'8.g", b"text"]),
        ):
            self.assertEqual(self.unlike(name, one, ([("x", said, rest)],)), [f"{name}.x"], rest)
        self.assertEqual(self.unlike(name, one, ([("y", *one[0][0][1:])],)), [f"{name}.x", f"{name}.y"])

    def test_numbers_that_count(self):
        for one, two in ((b".piece'1", b".piece'2"), ("Rattle-b-crate-goals.piece'1.g", "Rattle-b-crate-goals.piece'2.g")):
            self.assertEqual(
                self.unlike("Rattle-b-crate-code", ([("x", [one], [b"1"])],), ([("x", [two], [b"1"])],)), ["Rattle-b-crate-code.x"]
            )

    def test_lines_of_the_head(self):
        def unlike(one, two, body="Prim.Nat"):
            its = [("x", ["Prim.Nat"], [body])]
            return self.unlike("Rattle-b-crate-x", (its, *one), (its, *two), needs=(NEEDS, NEEDS))

        for line in ("seal 1", "head 1", "digest 1", "saw std.List 1 -", "stands 1 2", "directory 1", "reads complete 1 0"):
            self.assertEqual(unlike(((), [line]), ((), [line.replace("1", "3"), "stands 4"])), [], line)
        for line in ("content sha256:1", "exports sha256:1 sha256:2", "source sha256:1", "a-new-line 1"):
            other = line.replace("1", "3")
            self.assertEqual(unlike(((), [line]), ((), [other])), [f"--@ {line}", f"--@ {other}"])
            self.assertEqual(unlike(((), [line]), ((), [])), [f"--@ {line}"])
        # The hash of what a reader can see covers the names of pieces.
        self.assertEqual(unlike(((), ["content sha256:1"]), ((), ["content sha256:3"]), body=NEEDS + ".g"), [])
        # In a proof by hand two more lines say in which piece a goal stands.
        other = "Rattle-b-crate-needs.piece'7"
        for one, two, same in (
            (f"walked std.List 1 2 n {NEEDS} 3 4 i", "walked std.List 1 2 n", True),
            (f"walked std.List 1 2 n {NEEDS} 3 4 i", f"walked {other} 3 4 i std.List 1 2 n", True),
            (f"walked std.List 1 2 n {NEEDS} 3 4 i", f"walked std.List 1 3 n {NEEDS} 3 4 i", False),
            (f'interface {{"uses": [{{"of": "{NEEDS}.h"}}]}}', f'interface {{"uses": [{{"of": "{NEEDS}.h"}}]}}', True),
            (f'interface {{"uses": [{{"of": "{NEEDS}.h"}}]}}', f'interface {{"uses": [{{"of": "{NEEDS}.g"}}]}}', False),
            (f'interface {{"uses": [], "x": "{NEEDS}.h"}}', f'interface {{"uses": [], "x": "{other}.h"}}', False),
        ):
            self.assertEqual(unlike(((), [one]), ((), [two])) == [], same, (one, two))
        for one, two, same in (
            ("RattleTyping.Givens 1 -", "RattleTyping.Givens 2 -", True),
            ("RattleTyping.Givens 1 -", "RattleTyping.Uses 1 -", False),
            ("RattleTypings.Givens 1 -", "RattleTypings.Givens 2 -", False),
            ("Rattle-b-crate-needs 1 -", "Rattle-b-crate-needs 2 -", True),
            ("Rattle-b-crate-goals 1 -", "Rattle-b-crate-goals 2 -", False),
        ):
            self.assertEqual(unlike((["import " + one],), (["import " + two],)) == [], same, one)

    def test_statements_alone(self):
        one = ([("x", [NEEDS + ".g"], [b"1"])],)
        for two, whole, wanted in (
            ([("x", [NEEDS + ".g"], [b"2"])], False, []),
            ([("x", [NEEDS + ".g"], [b"2"])], True, [f"{ANSWERS[:-8]}.x"]),
            ([("x", [NEEDS + ".h"], [b"1"])], False, [f"{ANSWERS[:-8]}.x"]),
        ):
            self.assertEqual(self.unlike(ANSWERS, one, (two,), whole, needs=(NEEDS, NEEDS)), wanted)

    def test_proofs_by_hand(self):
        """Another body is allowed there, and named"""
        folder = "a/b/b.theorem.cache/"
        for name, said, wanted in (
            ("Rattle-b-crate-proofs.Answers.X", {True: 1, False: 2}, []),
            ("Rattle-b-crate-proofs.Answers.X", {True: 1, False: 1}, ["differs"]),
            ("Rattle-b-crate-theorems", {True: 1, False: 2}, ["differs"]),
        ):
            a, b = run(), run(compiler="f" * 16, hashes=("3", "2"))
            a[0]["question"], b[0]["question"] = ({folder + name + ".oantt": it} for it in "ab")
            bad, counts = batch.compared(
                a, b, ["RattleChecker"], [LABEL], lambda _, whole, said=said: ({"x": said[whole]}, {"x": 2})
            )
            self.assertEqual([it[0] for it in bad], wanted)
            self.assertEqual(len(counts["differ as they may"]["proofs by hand with another body"]), not wanted)

    def test_goals_that_answers_name(self):
        def goals(own, deeper=b"1"):
            needs = [("h", [b"1"], [deeper]), ("g", [b"1"], [own + ".h"]), ("lemma", [b"1"], [deeper])]
            modules = {own: (needs,), "Rattle-b-crate-needs": (needs if own != NEEDS else [],)}
            written, step = self.run_of({ANSWERS: ([("x", [own + ".g"], [b"1"])],), **modules})
            return batch.read_run(written, [step], [])[0]["goals"]

        one = goals("Rattle-b-crate-needs")
        self.assertEqual(list(one), [f"{self.FOLDER} Rattle-b-crate-needs.{it}" for it in "gh"])
        self.assertEqual(one, goals(NEEDS))
        self.assertEqual([k[-1] for k, v in goals(NEEDS, b"2").items() if one[k] != v], ["h"])
        # What an earlier comparison has read counts for nothing.
        written, step = self.run_of({ANSWERS: ([("x", [b"1"], [b"1"])],), NEEDS: ([("g", [b"1"], [b"1"])],)})
        batch.told(written, f"{self.FOLDER}/{NEEDS}.oantt")
        written.plain(self.FOLDER, NEEDS, NEEDS + ".g")
        self.assertEqual(batch.read_run(written, [step], [])[0]["goals"], {})

    def test_goals_that_only_a_proof_by_hand_names(self):
        """Its bytes are the same in both runs, and so is every name."""
        for asks in ("Rattle-b-crate-proofs.Answers.X", "Rattle-b-crate-theorems"):

            def goals(said, asks=asks):
                needs = [("h", [b"1"], [said]), ("g", [b"1"], [NEEDS + ".h"]), ("lemma", [b"1"], [said])]
                theirs = [("x", [NEEDS + ".g"], [NEEDS + ".lemma"])]
                written, step = self.run_of({NEEDS: (needs,), asks: (theirs,), ANSWERS: ([("y", [b"1"], [b"1"])],)})
                return batch.read_run(written, [step], [])[0]["goals"]

            one, two = goals(b"1"), goals(b"2")
            self.assertEqual([it[-1] for it in sorted(one)], ["g", "h"])
            self.assertEqual([it[-1] for it in one if one[it] != two[it]], ["h"])

    def test_names_that_would_be_one(self):
        other = NEEDS[:-1] + "9"
        written, _ = self.run_of(
            {m: ([("g", [b"1"], [b"1"])],) for m in (NEEDS, other)}
            | {"Rattle-b-crate-x": ([("x", [NEEDS + ".g"], [other + ".g"])],)}
        )
        with self.assertRaisesRegex(ValueError, "a name in two pieces"):
            batch.told(written, f"{self.FOLDER}/Rattle-b-crate-x.oantt")


def sum_of(first, second, body, name="f", said=b"this type"):
    """A named sum, as `named_variants` in proof-terms/src/flow/variant_sums.rt declares it"""
    return f"{name}-variants-{first}-{second}", [said, made.binds("this-value")], [body]


class Sums(unittest.TestCase):
    """Names with the numbers of expressions. In run 53261684176 all were higher by 16 in the second run."""

    FOLDER = "a/b/b.theorem.cache"
    run_of = Told.run_of

    def read(self, *items, goals=("g",), others=()):
        """A crate with these proofs, others in a second piece, and an answer for each goal. antt writes what others name first."""
        left, items = list(items), []
        while left:
            names = {f"{NEEDS}.{it[0]}" for it in left}
            items.append(next(it for it in left if not names - {f"{NEEDS}.{it[0]}"} & {*it[1], *it[2]}))
            left.remove(items[-1])
        answers = [(f"answer-{i}", [f"{NEEDS}.{it}"], [b"1"]) for i, it in enumerate(goals)]
        written, step = self.run_of({NEEDS: (items,), NEEDS[:-1] + "9": (others,), ANSWERS: (answers,)})
        return batch.read_run(written, [step], [])[0]

    def found(self, one, two):
        """Each family in which the two differ, as `compared` says it"""
        a, b = run(), run(compiler="f" * 16, hashes=("3", "2"))
        for mine, its in ((a, one), (b, two)):
            mine[0].update({which: its[which] for which in ("answers", "goals", "sums")})
        return sorted({(it[0], it[1]) for it in batch.compared(a, b, ("RattleChecker",), [LABEL], unread)[0]})

    def test_other_numbers_alone(self):
        def crate(more):
            first, second = f"f-variants-{10 + more}-{20 + more}", f"f-numbered-{5 + more}-{6 + more}-{30 + more}"
            return self.read(
                ("g", [b"1"], [f"{NEEDS}.{first}", f"{NEEDS}.{second}"]),
                sum_of(10 + more, 20 + more, b"a or b"),
                (f"{first}-lemma", [f"{NEEDS}.{first}"], [b"proof"]),
                (second, [b"type", made.binds("this-value"), made.binds("number")], [f"{NEEDS}.{first}"]),
            )

        one, two = crate(0), crate(16)
        self.assertEqual(self.found(one, two), [])
        self.assertEqual((len(one["goals"]), sorted(one["sums"].values())), (3, [1, 1]))
        self.assertEqual(one["goals"], two["goals"])

    def test_a_changed_definition(self):
        """In its body, in its type, in its function's name, in one that it names, and in its lemma"""
        goal = ("g", [b"1"], [f"{NEEDS}.f-variants-10-20"])
        above = ("f-variants-10-20", [b"type", made.binds("this-value")], [f"{NEEDS}.f-variants-1-2"])
        lemma = ("f-variants-10-20-lemma", [f"{NEEDS}.f-variants-10-20"], [b"1"])
        right = self.read(goal, sum_of(10, 20, b"a or b"))
        for other in (sum_of(26, 36, b"a or c"), sum_of(26, 36, b"a or b", said=b"that type"), sum_of(26, 36, b"a or b", "h")):
            two = self.read(("g", [b"1"], [f"{NEEDS}.{other[0]}"]), other)
            self.assertEqual(
                self.found(right, two), [("differs", "goals"), ("only in one run", "goals"), ("only in one run", "sums")]
            )
        one, two = (self.read(goal, above, sum_of(1, 2, it)) for it in (b"a", b"b"))
        self.assertEqual(self.found(one, two), [("differs", "goals"), ("only in one run", "goals"), ("only in one run", "sums")])
        # A lemma is a part of the proof, and may stand in another piece than its sum. It counts where a goal names it.
        for its, wanted in ((("g",), []), (("g", "on-lemma"), [("differs", "goals"), ("only in one run", "goals")])):
            about = ("on-lemma", [b"1"], [f"{NEEDS}.f-variants-10-20-lemma"])
            one, two = (self.read(goal, sum_of(10, 20, b"a"), (*lemma[:2], [it]), about, goals=its) for it in (b"1", b"2"))
            self.assertEqual(self.found(one, two), wanted)

    def test_how_it_may_be_used(self):
        name, goal = "f-variants-10-20", [sum_of(10, 20, b"a"), ("g", [b"1"], [f"{NEEDS}.f-variants-10-20"])]

        def crate(name=name, items=goal, pub=True, **row):
            row = {"name": name, "scope_name": name, "kernel": {"def": f"{NEEDS}.{name}"}, "private": False, "span": [1], **row}
            tables = {"globals": [row], "exports": [{"global": 0, "pub": pub, "spelling": name}]}
            written, step = self.run_of(
                {NEEDS: (items, (), ["interface " + json.dumps(tables)]), ANSWERS: ([("answer", [f"{NEEDS}.g"], [b"1"])],)}
            )
            return batch.read_run(written, [step], [])[0]

        later = [sum_of(26, 36, b"a"), ("g", [b"1"], [f"{NEEDS}.f-variants-26-36"])]
        self.assertEqual(self.found(crate(), crate("f-variants-26-36", later, span=[7])), [])
        for other in (dict(private=True), dict(unfoldable=True), dict(pub=False), dict(kernel={"sealed": f"{NEEDS}.{name}"})):
            self.assertIn(("only in one run", "sums"), self.found(crate(), crate(**other)), other)
        # The same holds for a goal.
        for other, wanted in ((dict(span=[7]), []), (dict(unfoldable=True), [("differs", "goals")])):
            self.assertEqual(self.found(crate("g"), crate("g", **other)), wanted)

    def test_a_goal_about_another_sum(self):
        """It has as many variants, and its definition stands in both runs."""
        sums = [sum_of(10, 20, b"a or b"), sum_of(10, 21, b"a or c")]
        one, two = (self.read(("g", [b"1"], [f"{NEEDS}.f-variants-10-{it}"]), *sums, goals=("g",)) for it in (20, 21))
        self.assertEqual(self.found(one, one), [])
        self.assertEqual(self.found(one, two), [("differs", "goals"), ("only in one run", "goals")])

    def test_equal_ones_are_counted(self):
        sums, goal = [sum_of(10, 20, b"a or b"), sum_of(10, 21, b"a or b")], ("g", [b"1"], [f"{NEEDS}.f-variants-10-20"])
        both, alone = self.read(goal, *sums), self.read(goal, sums[0])
        self.assertEqual((list(both["sums"].values()), list(alone["sums"].values())), ([2], [1]))
        self.assertEqual((self.found(both, both), self.found(both, alone)), ([], [("differs", "sums")]))
        # In another piece it counts too.
        self.assertEqual(self.found(both, self.read(goal, sums[0], others=sums[1:])), [])

    def test_names_that_no_definition_has(self):
        goal = ("g", [b"1"], [f"{NEEDS}.f-variants-10-20"])
        other = NEEDS[:-1] + "9"
        for items, wanted in (
            ([goal], "a sum without its definition"),
            ([goal, sum_of(10, 21, b"a")], "a sum without its definition"),
            ([goal, ("f-variants-10-20-lemma", [b"1"], [b"1"])], "for something else"),
            ([goal, ("f-variants-10-20", [b"no function"], [b"1"])], "for something else"),
            ([goal, ("f-numbered-1-2-3", [b"1", made.binds("this-value")], [b"1"])], "for something else"),
            ([goal, ("f-variants-10-20", [f"{NEEDS}.f-variants-10-20"], [b"1"])], "for something else"),
            ([("f-variants-1-2-more", [b"1"], [b"1"]), goal], "a name almost like that of a sum"),
            ([("f-variants-1-2-3", [b"1"], [b"1"]), goal], "a name almost like that of a sum"),
            ([("f-numbered-1-2-3-4", [b"1"], [b"1"]), goal], "a name almost like that of a sum"),
        ):
            with self.subTest(wanted=wanted, items=[it[0] for it in items]), self.assertRaisesRegex(ValueError, wanted):
                self.read(*items)
        # It's there, but in another piece than the name says.
        with self.assertRaisesRegex(ValueError, "a sum without its definition"):
            self.read(goal, others=[sum_of(10, 20, b"a")])
        circle = [
            (f"f-variants-1-{i}", [b"1", made.binds("this-value")], [f"{m}.f-variants-1-{3 - i}"])
            for i, m in ((1, other), (2, NEEDS))
        ]
        with self.assertRaisesRegex(ValueError, "sums that name each other"):
            self.read(circle[0], others=[circle[1]], goals=())

    def test_other_numbers_stay(self):
        """A goal's number counts, and so does one in a name that no sum has"""
        for one, two in (("f-known-1", "f-known-17"), ("f-variants-1", "f-variants-17"), ("f-ways-1-2", "f-ways-17-18")):
            a, b = (self.read((it, [b"1"], [b"1"]), goals=(it,)) for it in (one, two))
            self.assertEqual(self.found(a, b), [("differs", "answers"), ("only in one run", "goals")])


class Spread(unittest.TestCase):
    def test_each_in_its_place(self):
        """In processes of their own, which know what stands here"""
        here = {it: it * it for it in range(40)}
        self.assertEqual(batch.spread(lambda it: here[it], range(40)), list(here.values()))
        with self.assertRaises(KeyError):
            batch.spread(lambda it: here[it], range(41))


class Refusals(unittest.TestCase):
    """As Bazel and compiler/cli/rattle/src/sources.rt write them"""

    def block(self, label, *said, step="theorem"):
        head = f"ERROR: /w/BUILD.bazel:6:15: Checking the {step} of {label} failed: (Exit 1): rattle failed: error executing X\n\n"
        return head + "".join(said) + f"\nfound {len(said)} errors\nINFO: From Checking the typing of //d:d:\n"

    def refused(self, name, reason="the two types differ"):
        return (
            f"error: compiler bug: the proof generated for `{name}` doesn't check, unless it needs a larger `--max-type-depth`\n"
            f"   --> a.rt:1:1\n    |\n      in Bazel, that is the crate's `needs_type_depth`\n    antt says: {reason}\n"
        )

    def test_each_refusal_belongs_to_its_step(self):
        other = "error: no room left\n"
        text = self.block("//a:a", self.refused("f"), self.refused("g", "it differs")) + self.block("//b:b", other)
        text += self.block("//c:c", self.refused("h"), step="contracts") + "ERROR: Build did NOT complete successfully\n"
        refused, bad = batch.refusals(text)
        self.assertEqual(refused, {"//a:a": [["f", "the two types differ"], ["g", "it differs"]]})
        self.assertEqual([it[1:3] for it in bad], [["contracts", "//c:c"], ["theorem", "//b:b"]])
        # A refusal without antt's reason is none, and it doesn't borrow the next one's.
        text = self.block("//a:a", self.refused("f").split("    antt says")[0], "error: another\n    antt says: no\n")
        self.assertEqual((batch.refusals(text)[0], len(batch.refusals(text)[1])), ({}, 1))


if __name__ == "__main__":
    unittest.main()
