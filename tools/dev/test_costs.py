# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The ranking of all that ran in a run: with ledgers and without, and from files that are damaged, cut off or missing."""

import contextlib
import gzip
import io
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import costs
import shards_for_tests

SCRATCH = "0a" * 16
OUT = "bazel-out/k8-fastbuild/bin"


def packed(content):
    return gzip.compress((content if isinstance(content, str) else json.dumps(content)).encode())


def profile(*steps, counters=(), waits=(), began=1000.0):
    """Each step is a kind, a name, when it began and how long it ran, in seconds."""
    found = []
    for tid, (kind, name, start, seconds) in enumerate(steps):
        at = {"ph": "X", "tid": tid, "ts": start * 1e6}
        found.append({**at, "cat": "action processing", "name": name, "dur": seconds * 1e6 + 9, "args": {"mnemonic": kind}})
        run = {"cat": "general information", "name": "subprocess.run"}
        if kind == "TestRunner":  # it is outside the sandbox
            run = {"cat": "Local execution process wall time", "name": "a"}
        found.append({**at, **run, "ts": start * 1e6 + 5, "dur": seconds * 1e6})
    for name, values in counters:
        found += [{"ph": "C", "name": name, "ts": at * 1e6, "args": {"cpu": str(value)}} for at, value in enumerate(values)]
    found += [{"ph": "X", "cat": "action resource lock", "name": "a", "ts": a * 1e6, "dur": (b - a) * 1e6} for a, b in waits]
    return {"otherData": {"profile_start_ts": began * 1000}, "traceEvents": found}


def book(**settings):
    kept = {"version": 1, "name": "part-1", "began": 998, "seconds": 12, "processors": 4, "busy": 30, "idle": 18, "looks": []}
    return {**kept, "steps": {}, "tests": {}, "programs": {}, "others": {}, **settings}


class ReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def keep(self, name, content):
        file = self.folder / "found" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content if isinstance(content, bytes) else packed(content))

    def report(self, jobs=None):
        file = None
        if jobs is not None:
            file = self.folder / "jobs"
            file.write_text(jobs if isinstance(jobs, str) else "\n".join(map(json.dumps, jobs)))
        kept, lines = costs.report(self.folder / "found", file)
        self.assertEqual(json.loads(json.dumps(kept)), kept)
        # Whatever is known or not, the parts add up to the whole.
        parts = sum(it["seconds"] for it in kept["items"]) + sum(kept["others"].values()) + kept["unexplained"]
        self.assertAlmostEqual(parts, kept["seconds"], delta=0.1 * (len(kept["items"]) + 3))
        return kept, "\n".join(lines)

    def test_ledgers(self):
        step = {"library/core/core.theorem": [1, 20, "RattleTheorem"]}
        inside = {"hello: core.theorem": 3, "hello: std.theorem": 2, "bash": 1}
        tests = {"//tests/programs:variants_test": [1, 6, inside]}
        looks = [[2, 0], [7, 20], [12, 10]]
        others = {"Bazel": 1, "another job": 5}
        self.keep("part-1/costs-part-1.json.gz", book(busy=35, steps=step, tests=tests, looks=looks, others=others))
        self.keep("part-1/profile-1.gz", profile(waits=[(0, 5), (1, 3)]))
        kinds = {"RattleTheorem": [1, 20.5], "TestRunner": [1, 2], "Other": [1, None]}
        self.keep("part-1/proofs-1.json.gz", {"kinds": kinds, "steps": {}, "tests": {}})
        self.keep("arm64-aarch64-linux-plain/costs-arm64.json.gz", book(name="arm64", steps=step))
        self.keep("arm64-aarch64-linux-plain/profile-1.gz", profile())
        self.keep("costs-antt-tests-2/costs-antt.json.gz", book(name="antt", began=5000, programs={"antt_elab --ignored": [1, 29]}))
        at = {"started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:20:00Z", "conclusion": "success"}
        steps = [
            {"name": "Get the compiler", "started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:16:30Z"},
            {"name": "Test", "started_at": "1970-01-01T00:16:37Z", "completed_at": "1970-01-01T00:16:51Z"},
            {"name": "Keep the results", "started_at": "1970-01-01T00:16:51Z", "completed_at": "1970-01-01T00:20:00Z"},
            {"name": "Not run", "started_at": None, "completed_at": None},
        ]
        jobs = [{"name": "test (1)", "steps": steps, **at}, {"name": "all tests", "steps": [], **at, "conclusion": None}]
        kept, page = self.report([*jobs, {"name": "model", "steps": [], **at}])
        self.assertEqual(kept["problems"], [])
        self.assertEqual(kept["seconds"], 90)  # without the other job on the same machine
        first = {"what": "antt_elab --ignored", "kind": "a program", "seconds": 29, "made": 1, "jobs": ["antt / tests (2)"]}
        both = ["arm64 (aarch64-linux, plain loads)", "test (1)"]
        second = {"what": "library/core/core.theorem", "kind": "RattleTheorem", "seconds": 40, "made": 2, "jobs": both}
        self.assertEqual(kept["items"][:2], [second, first])
        self.assertEqual(kept["others"], {"Bazel": 1})
        self.assertEqual(kept["unexplained"], 3 + 10 + 1)
        self.assertEqual(kept["bazel"], {"RattleTheorem": [20.5, 20], "TestRunner": [2, 6]})
        self.assertEqual(kept["inside"], {"//tests/programs:variants_test": {"hello": 5, "bash": 1}})
        self.assertIn("| 1 | `library/core/core.theorem` | RattleTheorem | 0.7 | 44.4% | 2 | 0.3 | 2 |", page)
        self.assertIn("Inside `//tests/programs:variants_test`, processor minutes: `hello` 0.1, `bash` 0.0", page)
        self.assertNotIn("only Bazel's figures", page)
        self.assertIn("Nothing was measured in 1 of the 2 jobs that had ended: model.", page)
        [arm, antt, model, test] = [
            next(row for row in kept["jobs"] if row["job"].startswith(it)) for it in ("arm", "antt", "mod", "te")
        ]
        self.assertEqual((arm["minutes"], antt["minutes"], model["minutes"], model["measured"]), (None, None, 4, False))
        self.assertEqual((test["minutes"], test["outside"], test["longest"]), (4, 3.8, "Keep the results, 3"))
        # The first look saw nobody at work for 2 s, before Bazel began. In the second all 4 processors were busy.
        self.assertEqual((test["room"], test["busy"]), (0.8, 0.5))
        self.assertEqual((test["waiting"], test["idle"]), (0, 0.3))
        self.assertEqual(len(kept["jobs"]), 4)

    def test_a_job_with_two_commands(self):
        """Part 11 builds large programs while the others prove their shares, and that takes no theorem."""
        early = {"tests/config/large_code.unproved": [1, 20, "RattleBuild"]}
        looks = [[4, 8], [12, 22]]
        self.keep("part-11/costs-prove-11.json.gz", book(name="prove-11", steps=early, looks=looks))
        self.keep(
            "part-11/profile-share-11.gz", profile(("RattleBuild", "Building //tests/config:large_code", 0, 9), waits=[(6, 9)])
        )
        late = {"a.theorem": [1, 25, "RattleTheorem"]}
        self.keep("part-11/costs-part-11.json.gz", book(name="part-11", began=2000, steps=late, looks=looks))
        self.keep("part-11/profile-11.gz", profile(began=2002))
        self.keep("part-11/proofs-11.json.gz", {"kinds": {"RattleTheorem": [1, 25]}, "steps": {}, "tests": {}})
        self.keep("part-1/costs-prove-1.json.gz", book(name="prove-1", steps=late, looks=looks))
        self.keep("part-1/costs-part-1.json.gz", book(name="part-1", began=3000, programs={"a": [1, 30]}))
        self.keep("costs-twins/costs-twins.json.gz", book(name="twins", began=4000, steps={"a.verdict": [1, 7, "RattleVerdict"]}))
        kept, _ = self.report()
        made = {it["what"]: (it["seconds"], it["made"], it["jobs"]) for it in kept["items"]}
        self.assertEqual(made["a.theorem"], (50, 2, ["test (1)", "test (11)"]))
        self.assertEqual(made["a.verdict"], (7, 1, ["test (1)"]))
        self.assertEqual(kept["bazel"], {"RattleTheorem": [25, 25]})
        self.assertEqual([(row["job"], row["room"]) for row in kept["jobs"]], [("test (1)", 2.4), ("test (11)", 1.6)])
        # Of the 10 s that nobody used between the 4th and the 12th second, a step waited for 3 of 8.
        self.assertEqual(kept["jobs"][1]["waiting"], round(10 * 3 / 8 / 60, 1))
        said = "{}: no profile says when a step of {} waited, so that counts as idle otherwise"
        self.assertEqual(kept["problems"], [said.format("costs-twins", "twins"), said.format("part-1", "prove-1")])

    def test_the_longest_step_outside(self):
        """GitHub gives whole seconds, so a ledger can seem to begin in the step before its own."""

        def at(second):
            return f"1970-01-01T00:{second // 60:02}:{second % 60:02}Z"

        steps, start = [], 600
        for name, seconds in (("Take", 400), ("Prove", 90), ("Wait", 300), ("Get ready", 0), ("Test", 100), ("Keep", 5)):
            steps.append({"name": name, "started_at": at(start), "completed_at": at(start + seconds)})
            start += seconds
        jobs = [{"name": "test (1)", "conclusion": "success", "started_at": at(600), "completed_at": at(start), "steps": steps}]
        for late in (-0.4, 0, 0.6, 0.9, 30):
            for number, began in (("prove-1", 1000), ("part-1", 1390)):
                self.keep(
                    f"part-1/costs-{number}.json.gz", book(name=number, began=began + late, seconds=50, programs={"a": [1, 1]})
                )
            kept, _ = self.report(jobs)
            self.assertEqual(kept["jobs"][0]["longest"], "Take, 7", late)

    def test_what_an_earlier_attempt_kept_is_left_out(self):
        """The job ran from the 960th second to the 1200th. Of an artifact all is from one attempt."""
        at = {"steps": [], "started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:20:00Z"}
        job = [{"name": "all tests", "conclusion": "success", **at}]
        said = "costs-all-tests isn't counted: it is from another time than its job, so an earlier attempt kept it"
        for began, counts in ((956, True), (1204, True), (954, False), (1206, False), (600, False)):
            for name, start in (("large", 1000), ("rest", began)):
                ledger = book(name=name, began=start, programs={name: [1, 30]})
                self.keep(f"costs-all-tests/costs-{name}.json.gz", ledger)
            self.keep("costs-all-tests/times-rest.log.gz", b"damaged")
            kept, _ = self.report(job)
            self.assertEqual((kept["seconds"], kept["commands"]), (60, [2, 2]) if counts else (0, [0, 0]), began)
            self.assertEqual([it for it in kept["problems"] if "isn't counted" in it], [said] * (not counts))
            self.assertEqual([(row["job"], row["measured"]) for row in kept["jobs"]], [("all tests", counts)])
            self.assertEqual([it for it in kept["problems"] if "times-rest" in it] != [], counts, "nor does the rest of it count")
            self.assertEqual(self.report()[0]["seconds"], 60, "without GitHub's word on its time nobody can say")

    def test_what_was_kept_before_a_job_that_still_goes_is_left_out(self):
        """A report can be made by hand while a job that was started again runs. It began in the 960th second."""
        at = {"steps": [], "started_at": "1970-01-01T00:16:00Z"}
        ended = {"name": "model", "conclusion": "success", **at, "completed_at": "1970-01-01T00:20:00Z"}
        goes = {"name": "test (2)", "conclusion": None, "completed_at": None, **at}
        said = "part-2 isn't counted: it is from another time than its job, so an earlier attempt kept it"
        for began, counts in ((600, False), (954, False), (956, True), (5000, True)):
            self.keep("part-2/costs-x.json.gz", book(began=began, programs={"x": [1, 30]}))
            kept, _ = self.report([ended, goes])
            self.assertEqual((kept["seconds"], kept["problems"]), (30, []) if counts else (0, [said]), began)
            self.assertEqual([row["minutes"] for row in kept["jobs"]], [4, None] if counts else [4])
            kept, _ = self.report([goes])
            none = "What GitHub says about the jobs is no use: it names no job that has ended"
            self.assertEqual((kept["seconds"], kept["problems"]), (30, [none]) if counts else (0, [none, said]), began)

    def test_a_log_that_nothing_dates_is_left_out(self):
        """If a job that was started again keeps neither a ledger nor a profile, its logs can be an earlier attempt's."""
        at = {"steps": [], "started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:20:00Z"}
        ended = [{"name": "test (4)", "conclusion": "success", **at}]
        variants = "\t".join(["variants-time-v1", "step", "program=a", "user=60", "system=0", "made=5", "kept=0"])
        proofs = packed("rattle-time-v1 a theorem.load 1000000\nrattle-time-v1 a theorem.prove 150000000\n")
        nothing = self.report(ended)[0]
        said = "part-4 isn't counted: nothing in it says when it was made, so an earlier attempt may have kept it"
        for name, content, of in (("variants-4.log", variants.encode(), "variants"), ("times-part-4.log.gz", proofs, "proofs")):
            with self.subTest(name):
                self.keep(f"part-4/{name}", content)
                counted = self.report()[0]
                self.assertNotEqual(counted[of], nothing[of])
                self.assertEqual(counted["problems"], [])
                kept, _ = self.report(ended)
                self.assertEqual((kept[of], kept["problems"]), (nothing[of], [said]))
                self.keep("part-4/costs-part-4.json.gz", book())
                self.assertEqual(self.report(ended)[0][of], counted[of])
                shutil.rmtree(self.folder / "found/part-4")

    def test_what_a_skipped_job_kept_before_is_left_out(self):
        """If a matrix or a called workflow is skipped as a whole, GitHub lists it under one name."""
        at = {"steps": [], "started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:20:00Z"}
        last = {"name": "all tests", "conclusion": None, **at}
        for name, listed, other in (
            ("costs-antt-programs", "antt / programs", "antt / checks (1)"),
            ("costs-antt-programs", "antt", "antt-changed"),
            ("costs-antt-tests-2", "antt / tests", "antt / programs"),
            ("part-2", "test", "test-few"),
            ("arm64-aarch64-linux-plain", "arm64 (${{ matrix.target }}, ${{ matrix.loads }} loads)", "arm64-other"),
        ):
            with self.subTest(name=name, listed=listed):
                self.keep(f"{name}/costs-x.json.gz", book(programs={"x": [1, 30]}))
                self.keep("costs-model/costs-y.json.gz", book(name="y", programs={"y": [1, 30]}))
                self.keep("costs-all-tests/costs-z.json.gz", book(name="z", programs={"z": [1, 30]}))
                ran = [{"name": "model", "conclusion": "success", **at}, last]
                kept, _ = self.report([*ran, {"name": listed, "conclusion": "skipped", **at}])
                self.assertEqual((kept["seconds"], kept["commands"]), (60, [2, 2]))
                said = f"{name} isn't counted: its job was skipped, so an earlier attempt kept it"
                self.assertEqual(kept["problems"], [said])
                self.assertEqual([row["job"] for row in kept["jobs"]], ["all tests", "model"])
                kept, _ = self.report([*ran, {"name": other, "conclusion": "skipped", **at}])
                self.assertEqual((kept["seconds"], kept["problems"]), (90, []), "GitHub doesn't say that this one was skipped")
                shutil.rmtree(self.folder / "found" / name)

    def test_what_is_missing_is_named(self):
        self.keep("part-1/costs-part-1.json.gz", book(programs={"a": [1, 9]}, failed_looks=[3, "OSError('planted')"]))
        at = {"steps": [], "started_at": "1970-01-01T00:16:00Z", "completed_at": "1970-01-01T00:20:00Z"}
        ended = [{"name": f"test ({part})", "conclusion": "success", **at} for part in (1, 2, 3)]
        failed = "part-1: 3 looks of the ledger of part-1 failed, the last with OSError('planted')"
        kept, page = self.report([*ended, {"name": "arm64", "conclusion": "skipped", **at}])
        self.assertEqual(kept["problems"], [failed])
        self.assertIn("Nothing was measured in 2 of the 3 jobs that had ended: test (2), test (3).", page)
        for jobs in ([], [{"name": "all tests", "conclusion": None, **at}]):
            kept, _ = self.report(jobs)
            no_jobs = "What GitHub says about the jobs is no use: it names no job that has ended"
            self.assertEqual(kept["problems"], [no_jobs, failed])

    def test_idle(self):
        looks = [(0, 2, 8), (2, 4, 2), (4, 6, 1), (6, 8, 0), (8, 8, 0), (8, 10, 9)]
        waited = [(1, 3), (3.5, 4), (6, 20)]
        self.assertEqual(costs.idle(looks, waited, 4), (6 * 0.75 + 8, 6 * 0.25 + 7))
        self.assertEqual(costs.idle(looks, [], 4), (0, 21))

    def test_waits_that_overlap_count_once(self):
        found = profile(waits=[(5, 6), (0, 2), (1, 3), (1.5, 1.6)])["traceEvents"]
        self.assertEqual(costs.waits(found), [[0, 3], [5, 6]])

    def without_ledger(self, logic="bazel/checked_logic.logic"):
        """A run from before there were ledgers. `logic` is the folder of the step that checks it."""
        self.keep(
            "part-3/profile-3.gz",
            profile(
                ("RattleTheorem", "Checking the theorem of //library/core:core", 0, 6),
                ("RattleTheorem", "Checking the theorem of //library/std:std", 0, 2),
                ("RattleTheorem", "Checking the theorem of //a:quick [for tool]", 0, 2),
                ("RattleObject", "Running the object step of //a:quick", 0, 1),
                ("RattleBuild", "Building //a:unproved", 0, 1),
                ("RattleLogic", "Checking the logic of //bazel:checked_logic", 0, 1),
                ("TestRunner", "Testing //a:a_test", 1, 8),
                counters=[("CPU usage (total)", [4] * 10), ("CPU usage (Bazel)", [0.5] * 10)],
            ),
        )
        steps = {f"{OUT}/library/core/core.theorem": 9, f"{OUT}/library/std/std.theorem": 5, f"{OUT}/a/b.unproved": 2}
        kinds = {
            "RattleTheorem": [3, 16],
            "TestRunner": [1, 7],
            "RattleObject": [1, 0],
            "Rustc": [1, 1.5],
            "RattleBuild": [1, None],
        }
        tests = {f"/_tmp/{SCRATCH}": {"theorem": 1, "typing": 0.5}, "//a:a_test": {"theorem": 3}}
        steps[f"{OUT}/{logic}"], kinds["RattleLogic"] = 3, [1, 4]
        return {"kinds": kinds, "steps": steps, "tests": tests}

    def test_without_ledgers(self, logic="bazel/checked_logic.logic"):
        self.keep("part-3/proofs-3.json.gz", self.without_ledger(logic))
        kept, page = self.report()
        self.assertEqual(kept["problems"], [])
        # Bazel measured 2 s more of theorems than the samples have, which count by how long each step ran.
        self.assertEqual(
            {item["what"]: item["seconds"] for item in kept["items"]},
            {
                "library/core/core.theorem": 10.2,
                "library/std/std.theorem": 5.4,
                "a/quick.theorem": 0.4,
                "a/quick.object": 0,
                "Building //a:unproved": 0,
                "a/b.unproved": 2,
                logic: 4,
                "Testing //a:a_test": 7,
                "Rustc, not in the profile": 1.5,
                "a Bazel inside a test, 0a0a0a0a": 1.5,
            },
        )
        for kind, (bazel, ours) in kept["bazel"].items():
            self.assertEqual(bazel, ours, kind)
        self.assertEqual(kept["bazel"].keys(), {"RattleTheorem", "TestRunner", "Rustc", "RattleLogic"})
        self.assertIn("Of 1 of the 1 commands only Bazel's figures by kind of step are known. This splits them.", page)
        self.assertAlmostEqual(kept["seconds"], 36, delta=0.1)

    def test_a_run_from_before_the_folder_of_a_logic_had_its_ending(self):
        """Its samples have the old name. With only the new one they once counted beside what Bazel had measured."""
        self.test_without_ledgers("bazel/checked_logic")

    def test_a_profile_that_was_cut_off(self):
        proofs = self.without_ledger()
        self.keep("part-3/proofs-3.json.gz", proofs)
        file = self.folder / "found/part-3/profile-3.gz"
        text = json.dumps({**json.loads(gzip.decompress(file.read_bytes()))}).replace("}, {", "},\n{")
        # So the cut falls behind the text. They are the same each time, since a "}," with a line's end among them ends the events.
        unpackable = random.Random(1).randbytes(3000)
        file.write_bytes(gzip.compress(text.encode() + unpackable)[:-2000])
        kept, _ = self.report()
        self.assertEqual(kept["problems"], ["part-3/profile-3.gz is cut off"])
        self.assertEqual(kept["bazel"]["RattleTheorem"], [16, 16])
        # Without the counters, which come last, only the parts are known.
        cut = text[: text.index('"C"')]
        file.write_bytes(gzip.compress(cut.encode() + unpackable)[:-2000])
        kept, page = self.report()
        self.assertEqual(kept["problems"][1:], ["part-3/profile-3.gz doesn't say what the machine did"])
        self.assertEqual((kept["bazel"]["RattleTheorem"], kept["unexplained"]), ([16, 16], 0))
        self.assertIn("more processor minutes of room nothing says how many were used", page)

    def test_files_that_are_no_use(self):
        good = packed(book(steps={"a": [1, 30, "RattleTheorem"]}))
        self.keep("part-1/costs-part-1.json.gz", good)
        bad = {
            "cut": good[:-20],
            "empty": b"",
            "text": b"no gzip",
            "list": packed([]),
            "null": packed("null"),
            "old": packed(book(version=2)),
            "part": packed({"version": 1}),
            "words": packed(book(busy="many")),
            "steps": packed(book(steps={"a": [1]})),
            "looks": packed(book(failed_looks=3)),
        }
        for name, content in bad.items():
            self.keep(f"part-2/costs-{name}.json.gz", content)
            if name != "part":
                self.keep(f"part-2/profile-{name}.gz", content)
        # Half a file is all that a full disk leaves.
        self.keep("part-4/profile-4.gz", profile())
        self.keep("part-4/proofs-4.json.gz", packed({"kinds": {}, "steps": {}, "tests": {}})[:-20])
        # One that is good but for its samples.
        self.without_ledger()
        self.keep("part-3/proofs-3.json.gz", b"no gzip")
        kept, page = self.report()
        self.assertEqual([item["what"] for item in kept["items"]], ["a"])
        self.assertEqual(kept["seconds"], 30 + 36)
        self.assertEqual(kept["unexplained"], 36 - kept["others"]["Bazel"])
        for name in bad:
            self.assertIn(f"part-2/costs-{name}.json.gz is no use", page)
        self.assertIn("part-3/proofs-3.json.gz is no use", page)
        self.assertIn("part-4/proofs-4.json.gz is no use: Compressed file ended", page)
        self.assertIn("part-3/profile-3.gz: nothing says what each step used, so all of it is unexplained", page)

    def test_the_programs_of_variants_test(self):
        def line(*words):
            return "\t".join(["variants-time-v1", *words]) + "\n"

        def step(program, user, made, kept):
            of = [f"program={program}", "crate=core", "step=theorem", "status=1", "elapsed=9.5"]
            return line("step", *of, f"user={user}", "system=0.5", f"made={made}", f"kept={kept}")

        text = (
            "== variants-time-v1\n"
            + step("a", 60, 5, 0)
            + step("b", 100, 3, 1)
            + line("program", "program=a", "status=0", "elapsed=30")
        )
        self.keep("part-4/variants-4.log", (text + line("later", "x=1") + step("a", "?", 1, 1) + step("b", 9, 9, 9)[:60]).encode())
        self.keep("part-7/variants-7.log", step("a", 59, 0, 4).encode() + b"\xff\n" + line().encode())
        self.keep("part-7/costs-part-7.json.gz", book())
        kept, page = self.report()
        a, b = {"seconds": 120, "elapsed": 30, "made": 5, "kept": 4}, {"seconds": 100.5, "elapsed": 0, "made": 3, "kept": 1}
        self.assertEqual(kept["variants"], {"a": a, "b": b})
        self.assertEqual(kept["problems"], ["part-4/variants-4.log: 2 lines about the time of a program are damaged"])
        self.assertIn("earlier step: `a` 2.0, 5, 4; `b` 1.7, 3, 1", page)

    def test_shards_of_variants_test_that_are_missing_or_there_twice_are_named(self):
        self.keep("part-7/costs-part-7.json.gz", book())
        first, second, third, fourth = shards_for_tests.logs("1/4")
        for shards, wrong in (
            ((fourth, first, third, second), []),  # Bazel's order
            ((first, second, fourth), ["the shards 1, 2, 4 of 4"]),
            ((first, second, second, fourth), ["the shards 1, 2, 2, 4 of 4", "programs of variants_test ran twice"]),
            ((first, second, third, fourth) * 2, []),  # two whole runs
            ((first, second, third, fourth, second), ["the shards 1, 2, 2, 3, 4 of 4", "programs of variants_test ran twice"]),
        ):
            self.keep("part-4/variants-4.log", "\n".join(shards).encode())
            self.keep("part-7/variants-7.log", "\n".join(shards_for_tests.logs("2/4")).encode())
            kept, _ = self.report()
            self.assertEqual(len(kept["problems"]), len(wrong), kept["problems"])
            for problem, words in zip(kept["problems"], wrong):
                self.assertIn(words, problem)
        self.keep("part-7/variants-7.log", "\n".join(shards_for_tests.logs("1/4")).encode())
        self.assertIn("programs of variants_test ran twice", self.report()[0]["problems"][-1])

    def test_what_the_proofs_said_of_their_time(self):
        """Added up over the jobs, the share that a part proves first included. A damaged file leaves the others."""

        def rows(crate, family, elab=60000000):
            return "\n".join(
                [
                    f"INFO: From Checking the theorem of //compiler/{crate}:{crate}:",
                    f"rattle-time-v1 {crate} theorem.load 1000000",
                    f"antt-time-v1 7 check 3 90000000 4 0 {elab} 120000000",
                    f"proof-family-v1 7 begin {crate} 4 0 {elab} 120000000",
                    f"proof-family-v1 7 {family} 4 0 {elab} 120000000 0 9 4 9 9 0 0 3 1 0 0 0",
                    "proof-family-v1 7 end",
                    f"rattle-time-v1 {crate} theorem.prove 150000000\n",
                ]
            )

        self.keep("part-1/costs-part-1.json.gz", book(steps={"a": [3, 30, "RattleTheorem"]}))
        self.assertNotIn("What the proofs cost inside", self.report()[1])
        self.keep("part-1/times-part-1.log.gz", packed(rows("a", "needs.lemma") + rows("b", "goals")))
        self.keep("part-1/times-prove-1.log.gz", packed(rows("a", "needs.lemma", 120000000)))
        self.keep("part-2/times-part-2.log.gz", b"no gzip")
        self.keep("part-3/times-part-3.log.gz", packed(rows("a", "goals") + "antt-time-v1 7 check\n" * 2)[:-9])
        kept, page = self.report()
        self.assertEqual(kept["proofs"]["steps"], {"theorem": 4})
        self.assertEqual(kept["proofs"]["work"][0], ["needs.lemma", "kernel, with preparing", 240, 2])
        self.assertEqual(sum(seconds for *_, seconds, _ in kept["proofs"]["work"]), 60 + 60 + 120 + 60 + 4 * 120)
        self.assertEqual(kept["proofs"]["elapsed"]["theorem"]["generating"], 4 * 60)
        self.assertIn("in these steps: 4 of 4 theorem.", page)
        self.assertIn("| 1 | `needs.lemma` | kernel, with preparing | 4.0 | 30.8% | measured | 2 |", page)
        self.assertIn("| 3 | `needs.lemma` | terms | 2.2 | 17.3% | split by steps | 2 |", page)
        self.assertIn("- theorem, minutes by the clock, over all its steps: AnTT's check 6.0, generating 4.0", page)
        self.assertIn("- In all, elaboration 5.0 and the kernel, with preparing, 8.0 worker minutes, measured", page)
        self.assertIn("what it doesn't count: 5.0 minutes, a difference", page)
        self.assertIn("part-2/times-part-2.log.gz is no use", page)
        self.assertIn("part-3/times-part-3.log.gz is cut off", page)
        self.assertIn("part-3/times-part-3.log.gz: A row of AnTT's is damaged, 2 times", page)

    def test_nothing(self):
        for jobs in (None, "", "no json", "[]", "{}"):
            kept, page = self.report(jobs)
            self.assertEqual((kept["seconds"], kept["items"], kept["jobs"]), (0, [], []))
            self.assertIn("No job left anything to rank", page)
            self.assertEqual("What GitHub says about the jobs is no use" in page, jobs is not None)

    def test_the_page_has_the_costliest(self):
        steps = {f"a/{number}|.theorem": [1, number, "RattleTheorem"] for number in range(1, 101)}
        self.keep("part-1/costs-part-1.json.gz", book(busy=6000, steps=steps))
        with (
            contextlib.redirect_stdout(io.StringIO()) as said,
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(self.folder / "page")}),
        ):
            here = os.getcwd()
            os.chdir(self.folder)
            try:
                costs.main("found")
            finally:
                os.chdir(here)
        page = (self.folder / "page").read_text()
        self.assertEqual(page, said.getvalue())
        self.assertIn("| 1 | `a/100/.theorem` |", page)
        self.assertIn("| 30 | `a/71/.theorem` |", page)
        self.assertNotIn("| 31 |", page)
        self.assertIn(f"|  | 70 others |  | {sum(range(1, 71)) / 60:.1f} |", page)
        self.assertIn("|  | **unexplained** |  | 15.8 | 15.8% |", page)
        self.assertEqual(len(json.loads((self.folder / "costs.json").read_text())["items"]), 100)


if __name__ == "__main__":
    unittest.main()
