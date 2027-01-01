#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Planted differences for the comparison of batch.py. Each has to be named, and two equal runs have none."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch  # noqa: E402
import watched  # noqa: E402

LABEL = "//a/b:b"


def stamped(compiler="0123456789abcdef", hashes=("1", "2"), axioms=(), contents=b"contents", names=("RattleChecker", "std"), paths=" A.antt"):
    lines = "".join(f"{n} {h * 64}{paths}\n" for n, h in zip(names, hashes)) + "".join(f"axiom: {a}\n" for a in axioms)
    return f"rattle {compiler} proof\n".encode() + (3).to_bytes(8, "little") + b"abc" + lines.encode() + b"\0" + contents


def run(**words):
    files = {"stamped": {"a/b/b.contracts": batch.taken_apart(stamped(**words))}, "question": {"a/b/b.contracts.cache/Rattle-b-contracts.oantt": "q"},
             "answers": {"a/b/b.theorem.cache x": "s"}, "proof": {"a/b/b.theorem.cache/Rattle-b-crate-needs.oantt": "p"}}
    return [files, {f"RattleContracts {LABEL}": 1, f"RattleTheorem {LABEL}": 1, f"RattleTyping {LABEL}": 1}, []]


class Compared(unittest.TestCase):
    def setUp(self):
        self.a, self.b = run(), run(compiler="f" * 16, hashes=("3", "2"))

    def found(self, a=None, b=None, changed=("RattleChecker",)):
        return [x[0] for x in batch.compared(a or self.a, b or self.b, changed, [LABEL])[0]]

    def test_only_what_may_differ(self):
        self.assertEqual(self.found(), [])
        self.b[0]["proof"] = {"another": "proof"}
        self.assertEqual(self.found(), [])
        self.assertEqual(batch.compared(self.a, self.b, ["RattleChecker"], [LABEL])[1]["proofs that differ"], 2)

    def test_contents_and_head(self):
        other = dict(compiler="f" * 16, hashes=("3", "2"))
        for words in (dict(contents=b"Contents"), dict(contents=b"contents\0"), dict(paths=" B.antt"), dict(names=("RattleChecker", "sta")), dict(axioms=["lem"])):
            self.assertIn("differs after its head, or in it", self.found(b=run(**{**other, **words})), words)
        self.assertIn("other axioms", self.found(b=run(**other, axioms=["lem"])))

    def test_hashes_of_libraries(self):
        self.assertEqual(self.found(b=run(compiler="f" * 16, hashes=("3", "4"))), ["the hash of a library that didn't change"])
        self.assertEqual(self.found(b=run(compiler="f" * 16)), ["the same hash for a library that changed"])
        self.assertEqual(self.found(changed=()), ["the hash of a library that didn't change"])

    def test_questions_answers_and_empty_sets(self):
        for which, name in (("question", "differs"), ("answers", "differs")):
            b = copy.deepcopy(self.b)
            b[0][which] = {k: "other" for k in b[0][which]}
            self.assertEqual(self.found(b=b), [name])
            b[0][which] = {}
            self.assertEqual(self.found(b=b), ["only in one run"])
            a = copy.deepcopy(self.a)
            a[0][which] = {}
            self.assertEqual(self.found(a=a, b=b), ["nothing to compare"])
        empty = [{k: {} for k in self.a[0]}, {}, []]
        self.assertGreaterEqual(len(self.found(a=empty, b=copy.deepcopy(empty))), 6)

    def test_steps_and_missing_outputs(self):
        b = copy.deepcopy(self.b)
        del b[1][f"RattleTheorem {LABEL}"]
        self.assertEqual(self.found(b=b), ["other steps"])
        self.assertIn("no such step", self.found(a=[self.a[0], b[1], []], b=b))
        for step, wanted in (("RattleContracts", []), ("RattleTyping", []), ("RattleTheorem", ["no such step"])):
            runs = [[run[0], {"RattleContracts //other:other": 1, **{f"{s} {batch.PROGRAMS[0]}": 1 for s in ("RattleTheorem",) if s != step}}, []] for run in (self.a, self.b)]
            self.assertEqual([x[0] for x in batch.compared(*runs, ["RattleChecker"], batch.PROGRAMS)[0]], wanted)
        for name, both in (("a/b/b.theorem.cache", ["a step wrote nothing"]), ("a/b/b.contracts.below", ["a step wrote nothing"]), ("a/b/b.tests.theorem.cache", [])):
            a, b = copy.deepcopy(self.a), copy.deepcopy(self.b)
            b[2] = [name]
            self.assertIn("other outputs are missing", self.found(b=b) if name == "a/b/b.tests.theorem.cache" else self.found(a=b, b=self.b))
            a[2] = [name]
            self.assertEqual(self.found(a=a, b=b), both)

    def test_more_than_one_compiler(self):
        b = copy.deepcopy(self.b)
        b[0]["stamped"]["a/b/b.theorem"] = batch.taken_apart(stamped(compiler="e" * 16, hashes=("3", "2")))
        a = copy.deepcopy(self.a)
        a[0]["stamped"]["a/b/b.theorem"] = batch.taken_apart(stamped())
        self.assertEqual(self.found(a=a, b=b), ["stamped by more than one compiler"])

    def test_one_compiler_for_both(self):
        self.assertEqual(self.found(b=run(hashes=("3", "2"))), ["one compiler wrote both"])

    def test_heads_that_cannot_be_read(self):
        good = stamped()
        for bad in (b"", b"rattle x proof\n", good.replace(b"RattleChecker ", b"RattleChecker"), good.replace(b"\0contents", b""), good.replace(b"std ", b"RattleChecker ")):
            with self.assertRaises(ValueError):
                batch.taken_apart(bad)


class Listed(unittest.TestCase):
    def test_log(self):
        root = "bazel-out/k8-fastbuild/bin/"

        def log(*steps, between=""):
            with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
                file.write("".join(json.dumps(s, indent=2) + between for s in steps))
                file.flush()
                return batch.listed(Path(file.name))

        def step(outputs, made, **more):
            return {"mnemonic": "RattleTheorem", "targetLabel": LABEL, "listedOutputs": [root + n for n in outputs],
                    "actualOutputs": [{"path": root + n, "digest": {"hash": h, "sizeBytes": "1"}} for n, h in made.items()], **more}
        files, steps, missing = log(step(["b.theorem", "b.theorem.cache", "b.tests.theorem.cache"], {"b.theorem": "1", "b.theorem.cache/M.oantt": "2"}))
        self.assertEqual({k.split("/bin/")[1]: v for k, v in files.items()}, {"b.theorem": ("RattleTheorem", "1"), "b.theorem.cache/M.oantt": ("RattleTheorem", "2")})
        self.assertEqual((steps["RattleTheorem", LABEL], missing), (1, {"b.tests.theorem.cache"}))
        # Bazel writes one right after the other. A line between them may not matter.
        two = step(["x"], {"x": "1"}), step(["y"], {"y": "2"}, targetLabel="//c:c")
        self.assertEqual(log(*two), log(*two, between="\n"))
        self.assertEqual((len(log(*two)[0]), len(log(*two)[1])), (2, 2))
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
        for name, which in (("x/b.contracts", "stamped"), ("x/b.contracts.below", "stamped"), ("x/b.tests.theorem", "stamped"), ("x/b.typing", "stamped"),
                            ("x/b.contracts.cache/Rattle-b-contracts-'.piece'1.oantt", "question"), ("x/b.theorem.cache/Rattle-b-crate-goals.oantt", "question"),
                            ("x/b.theorem.cache/Rattle-b-specs.Needs.oantt", "question"), ("x/b.theorem.cache/Rattle-b-crate-needs-'.piece'12.oantt", "proof"),
                            ("x/b.theorem.cache/Rattle-b-crate-needs.oantt", "proof"),
                            ("x/b.theorem.cache/Rattle-b-crate-needs.piece'1000014.oantt", "proof"), ("x/b.theorem.cache/Rattle-b-crate-answers.piece'3.oantt", "answers"),
                            ("x/b.theorem.cache/Rattle-b-crate-goals.piece'10000026.oantt", "question"), ("x/b.theorem.cache/Rattle-b-crate-answers-'.piece'1.oantt", "answers"),
                            ("compiler/front_logic.logic/RattleChecker.Terms.oantt", None), ("x/b.rti", None)):
            self.assertEqual(batch.kind(name), which, name)


PROVED = batch.PROOF_TERMS
BLOCK = f"""INFO: From Checking the theorem of {PROVED}:
antt-time-v1 7 check 4 9000000 20 0 1 2
proof-family-v1 7 begin proof_terms 1 0 0 42
proof-family-v1 7 needs.callee 41 0 1000000 8000000 9 9 300 5000 0 0 0 0 0 0 0 0
proof-family-v1 7 answers 3 0 2000000 4000000 9 9 70 900 0 0 0 0 0 0 0 0
proof-family-v1 7 end
"""
OTHER = f"INFO: From Checking the typing of {PROVED}:\nantt-time-v1 8 check 4 1 2 0 1 2\n"


def timed(seconds, callee, peak=9000):
    return dict(command_s=seconds, check_s=seconds - 50, processor_s=4 * seconds, peak_mib=peak, elab_steps=370, kernel_steps=callee + 900,
                families={"needs.callee": dict(elab_steps=300, kernel_steps=callee), "answers": dict(elab_steps=70, kernel_steps=900)})


def four():
    runs = {"B1": timed(390, 4000), "A1": timed(400, 5000), "A2": timed(402, 5000), "B2": timed(391, 4000)}
    return runs, {tag: {"theorem": tag[0], "typing": "0"} for tag in runs}


class Ordered(unittest.TestCase):
    def test_reads_only_the_theorem_step(self):
        block = watched.own_block("INFO: x\n" + OTHER + BLOCK + OTHER, PROVED)
        rows = watched.families(block, "proof_terms")
        self.assertEqual((rows["needs.callee"]["kernel_s"], rows["needs.callee"]["kernel_steps"], rows["answers"]["elab_steps"]), (8.0, 5000, 70))
        for log in (OTHER, BLOCK + BLOCK):
            with self.assertRaises(ValueError):
                watched.own_block(log, PROVED)
        for log, crate in ((BLOCK, "resolve"), (BLOCK.replace("needs.callee", "needs.other"), "proof_terms")):
            with self.assertRaises(ValueError):
                watched.families(log, crate)

    def test_refuses_a_second_theorem(self):
        def step(name, at):
            return [dict(name="Checking the theorem of " + name, cat="action processing", ts=at, dur=10, pid=1, tid=1),
                    dict(name="subprocess.run", ph="X", ts=at + 1, dur=8, pid=1, tid=1)]
        self.assertAlmostEqual(watched.theorem_times(step(PROVED + ".tests", 0) + step(PROVED, 20), PROVED), 8e-6)
        for trace in (step(PROVED, 0) + step("//a:b", 20), step("//a:b", 0), step(PROVED, 0)[:1]):
            with self.assertRaises(ValueError):
                watched.theorem_times(trace, PROVED)

    def test_says_what_is_less(self):
        found = batch.ordered(*four())
        self.assertEqual(found["problems"], [])
        self.assertEqual(found["steps_less_by_family"], {"needs.callee": [0, 1000]})
        self.assertEqual(found["differences"]["command_s"], dict(saved=[10, 11], equal_runs_differ=2, says="less"))
        self.assertEqual(found["differences"]["peak_mib"]["says"], "not resolved")
        runs, written = four()
        runs["B2"]["command_s"] = 401
        self.assertEqual(batch.ordered(runs, written)["differences"]["command_s"]["says"], "not resolved")
        runs["B1"]["peak_mib"] = runs["B2"]["peak_mib"] = 9500
        self.assertEqual(batch.ordered(runs, written)["differences"]["peak_mib"]["says"], "more")

    def test_names_what_is_wrong(self):
        runs, written = four()
        del runs["A2"]
        self.assertEqual(batch.ordered(runs, written)["problems"], ["A2 is missing"])
        runs, written = four()
        written["B2"]["typing"] = "1"
        self.assertEqual(batch.ordered(runs, written)["problems"], ["two runs of B wrote another typing"])
        runs, written = four()
        runs["A2"] = timed(402, 5001)
        self.assertEqual(batch.ordered(runs, written)["problems"], ["two runs of A take other steps"])
        runs, written = four()
        for tag in ("B1", "B2"):
            runs[tag] = timed(390, 5000)
        self.assertEqual(batch.ordered(runs, written)["problems"], ["the change changed no step"])


if __name__ == "__main__":
    unittest.main()
