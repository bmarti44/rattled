#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Light checks of audit.py and run.py with made-up steps, and that the trial's own files fit together.

`Planted` has the mistakes that the review asked for. Each has to turn the report red."""

import contextlib
import copy
import functools
import json
import pickle
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import audit
import run
from audit import (
    BELOW,
    CORE,
    CRATES,
    FOUR,
    HEADER,
    KNOWN,
    LAYOUT,
    LIMITS,
    MINUTES,
    ORDER,
    PAIRS,
    RESOLVE,
    SMALL,
    STD,
    STEPS,
    STOPPED,
)

import tools

ROOT = Path(__file__).resolve().parent.parent
LISTINGS = "compiler/backend/abi/tables/listings:table_listings"  # nobody has its time
MEMO = "compiler/base/memo:memo"


def record(step, output, pid=7, after="0", **parts):
    parts = dict.fromkeys(audit.PARTS, "0") | parts
    return {
        "pid": pid,
        "words": [step, "x", "bazel-out/k8-fastbuild/bin/" + output, "9"],
        "check": 1,
        "attempt": 0,
        "handed": 1,
        "leaves": "interface",
        "sum": audit.sum_of(parts),
        "parts": parts,
        "bytes": dict.fromkeys(audit.PARTS, 10),
        "terms": 5,
        "after": {"whole": "0", "axioms": after},
        "prover": "p",
        "libraries": [["Rattle.a", "files", parts["libraries"]]],
        "folders": [],
        "caches": [["logic.cache", "3", "9", "c"]],
        "interfaces": [["Rattle.b", parts["below"], "again" + parts["below"], "2", "9"]],
        "places": {"threads": "12", "cache": "out.cache", "here": "/w", "stack": "s"},
        "environment": ["PWD", "RATTLED_HANDED"],
        "times": [["check", 100, 100], ["handed", 1000, 2000], ["hashed", 1100, 2500]],
    }


def log(step, output, status=0, seconds=(10, 38, 2), answered=(9000, 34500), handed=None, answer="i", accepted=1, **parts):
    """A step's lines, as they stand in Bazel's log."""
    handed = handed if handed is not None else record(step, output, **parts)
    lines = ["INFO: From Checking it:", "handed-v1 " + json.dumps(handed)] if handed else []
    if status == 0 or not accepted:
        end = {
            "pid": 7,
            "words": handed["words"],
            "accepted": accepted,
            "interface": answer,
            "check": 1,
            "handed": 1,
            "times": handed["times"] + [["answered", *answered], ["ended", *answered], ["said", *answered]],
        }
        lines.append("handed-end-v1 " + json.dumps(end))
    return (
        "\n".join(
            [*lines, f"handed-time-v1 {step} {output} " + " ".join(map(str, seconds)), f"handed-exit-v1 {step} {output} {status}"]
        )
        + "\n"
    )


def output(crate, step):
    return crate.replace(":", "/") + "." + step


def steps(*all_steps):
    """Each from (crate, step, what else)."""
    return audit.steps("".join(log(step, output(crate, step), **more) for crate, step, more in all_steps))


def written(all_steps, compiler="one"):
    """The hashes of the files that these steps wrote, as run.py has them. The first line names the compiler."""
    files = {}
    for it in all_steps:
        if it["status"] == 0:
            answer = it["ends"][0]["interface"]
            files[it["output"]] = [f"{compiler} {answer}", answer]
            files[it["output"] + ".cache/M"] = [answer, answer]
    return files


def one_run(crates, *, other=(), full=(), before=2.5):
    """What a call says for these crates. `other` has the steps where the compiler hands over something else."""
    its = []
    for crate, step in sorted(
        audit.expected(crates) | {(crate, "typing") for crate in full}, key=lambda it: (it[0], STEPS.index(it[1]))
    ):
        parts = {"below": "1", "answer": "j"} if f"{crate} {step}" in other else {}
        if crate in full and step == "theorem":
            seconds = CRATES[crate]["theorem"]
            handed = record("theorem", output(crate, "theorem"), below=parts.get("below", "0"))
            # A sixth goes before AnTT, a hundredth for the hashing and a tenth after AnTT.
            handed["times"] = [["check", 0, 0], ["handed", 1, int(seconds * 160)], ["hashed", 2, int(seconds * 170)]]
            parts |= {"handed": handed, "seconds": (100, seconds, 0), "answered": (90, int(seconds * 900))}
        elif step == "theorem" and crate not in SMALL:
            parts = {it: parts[it] for it in parts if it != "answer"} | {"status": STOPPED, "seconds": (1, before, 0)}
        its.append((crate, step, parts))
    return steps(*its)


def whole_trial(before=2.5):
    """All calls of a run where all is well, and the hashes of their files. Each caller gets its own, to break it."""
    return pickle.loads(made_up(before))


@functools.cache
def made_up(before):
    full = {
        f"full-{crate.partition(':')[2]}": [it for it in one_run([crate], full=[crate]) if it["step"] != "contracts"]
        for crate in FOUR
    }
    data = {"ahead": one_run(audit.AHEAD), "ahead-again": one_run(audit.AHEAD)}
    for name, its in audit.CONTROLS.items():
        data[name] = steps(
            *(
                (crate, step, dict.fromkeys(parts, "1") | {"status": STOPPED if step == "theorem" else 0})
                for (crate, step), parts in its.items()
            )
        )
    in_full = {(crate, step) for crate in FOUR for step in ("theorem", "typing")}
    data["base"] = [it for it in one_run(CRATES, before=before) if (it["crate"], it["step"]) not in in_full]
    data |= full
    data["again"] = one_run(audit.AGAIN)
    data["threads"] = steps(*((crate, "theorem", {"status": STOPPED}) for crate in audit.AGAIN))
    files = {name: written(data[name]) for name in ("ahead", "ahead-again", "again")}
    files["base"] = written([*data["ahead"], *data["base"], *(it for its in full.values() for it in its)])
    for arm, crates in PAIRS.items():
        data[arm] = one_run(crates, other=KNOWN[arm]["other"])
        files[arm] = written(data[arm], "another")
    again = {key.split(" ")[0] for key in KNOWN["typeck"]["other"]}
    data["typeck-again"] = one_run(again)
    files["typeck-again"] = written(data["typeck-again"])
    files["plain"] = written([it for it in data["base"] if it["crate"] in LIMITS["plain"]])
    return pickle.dumps((data, files))


def the_step(its, crate, step):
    (found,) = (it for it in its if (it["crate"], it["step"]) == (crate, step))
    return found


class Reading(unittest.TestCase):
    def test_a_step(self):
        (it,) = audit.steps("INFO: other words\n" + log("theorem", "a/b/c.theorem"))
        self.assertEqual((it["crate"], it["step"], it["status"], it["seconds"]), ("a/b:c", "theorem", 0, [10, 38, 2]))
        self.assertEqual(audit.spent(it), {"antt": 32, "hashing": 0.5, "all": 40})
        self.assertEqual(audit.spent(it, 0), {"antt": 7.9, "hashing": 0.1, "all": 10})
        self.assertEqual(audit.left([it])["with_hashing"], round(8 / 39.5, 3))

    def test_two_answers(self):
        """With machine code AnTT gets a second project. The time between the two is no work of AnTT's."""
        handed = record("theorem", "a/c.theorem")
        handed["times"] += [["answered", 3000, 6000], ["handed", 4000, 8000], ["hashed", 4100, 8100]]
        (it,) = audit.steps(log("theorem", "a/c.theorem", handed=handed))
        self.assertEqual(audit.spent(it), {"antt": (6000 - 2500 + 34500 - 8100) / 1000, "hashing": 0.6, "all": 40})

    def test_broken_logs(self):
        for text in (
            log("theorem", "a/c.theorem").replace("handed-exit-v1", "x"),
            log("theorem", "a/c.theorem").replace("handed-time-v1", "x"),
            log("theorem", "a/c.theorem", handed=record("theorem", "a/other.theorem")),
        ):
            with self.assertRaises(ValueError):
                audit.steps(text)
        twice = steps((CORE, "theorem", {}), (CORE, "theorem", {}))
        self.assertEqual(len(audit.surroundings(twice)), 1)

    def test_sizes(self):
        found = audit.sizes(steps((CORE, "theorem", {}), (STD, "theorem", {"status": STOPPED}), (CORE, "contracts", {})))
        # Three of the eleven parts stand for files.
        self.assertEqual(
            {name: found["theorem"][name] for name in ("questions", "in_all", "of_that_tables")},
            {"questions": 2, "in_all": 170, "of_that_tables": 20},
        )
        self.assertEqual((found["theorem"]["files_in_the_middle"], found["contracts"]["largest"]), (30, [[CORE, 85]]))


class Comparing(unittest.TestCase):
    def test_parts(self):
        one, same, other = steps(
            (CORE, "theorem", {}), (STD, "theorem", {"status": STOPPED}), (RESOLVE, "theorem", {"libraries": "1"})
        )
        self.assertIsNone(audit.differs(one, same))
        self.assertEqual(audit.differs(one, other), ["libraries"])
        self.assertEqual(audit.rows(one, other), {"libraries": {"differ": 1, "of": 1, "first": ["Rattle.a"]}})
        self.assertEqual(audit.surroundings([other]), [])
        other["handed"][0]["sum"] = one["handed"][0]["sum"]
        self.assertEqual(len(audit.surroundings([other])), 1)

    def test_nothing_handed(self):
        (one,) = steps((CORE, "theorem", {}))
        self.assertTrue(audit.differs(one, one | {"handed": []}))
        self.assertFalse(audit.differs(one, one))

    def test_only_what_comes_after(self):
        """That counts as equal input. But what the facade returns goes by it, so the second share leaves it out."""
        key, name = (CORE, "theorem"), f"{CORE} theorem"
        one, other = steps((CORE, "theorem", {}), (STD, "theorem", {"after": "1", "answer": "j"}))
        found = audit.compare({key: one}, {key: other}, {}, {})
        self.assertEqual(found, {name: {"equal": True, "after": ["axioms"], "same_result": False}})
        share = audit.share(found, "theorem", {CORE})
        self.assertEqual((share["equal_share"], share["with_after_share"]), (1, 0))

    def test_results(self):
        one, same, other, stopped, broken = steps(
            (CORE, "theorem", {}),
            (CORE, "theorem", {}),
            (CORE, "theorem", {"answer": "j"}),
            (CORE, "theorem", {"status": STOPPED}),
            (CORE, "theorem", {"status": 1}),
        )
        path = output(CORE, "theorem")
        ours, theirs = (audit.by_output({path: [f"{it} i", "i"], path + ".cache/M": ["m", "m"]}) for it in ("one", "another"))
        self.assertEqual(audit.results(one, same, ours, theirs, other_sources=True), {"same_result": True, "same_files": True})
        self.assertEqual(audit.results(one, same, ours, theirs), {"same_result": True, "same_files": False, "other_files": [path]})
        for more in ({path + ".cache/M": ["n", "n"]}, {path + ".cache/N": ["n", "n"]}):  # another file, and one more
            other_files = {path: ours[path] | more}
            self.assertEqual(audit.results(one, same, ours, other_files)["other_files"], list(more))
        self.assertEqual(audit.results(one, other, {}, {}), {"same_result": False})
        self.assertEqual(audit.results(one, broken, {}, {}), {"same_result": False})
        self.assertEqual(audit.results(one, stopped, ours, {}), {})

    def test_share_counts_what_is_missing_as_unequal(self):
        found = audit.share(
            {f"{CORE} theorem": {"equal": True}, f"{STD} theorem": {"equal": False}}, "theorem", {CORE, STD, RESOLVE}
        )
        total = sum(CRATES[crate]["theorem"] for crate in (CORE, STD, RESOLVE))
        self.assertEqual(found["equal_share"], round(CRATES[CORE]["theorem"] / total, 3))
        self.assertEqual((found["measured"], found["equal"], found["unequal"]), (2, 1, [STD]))
        self.assertEqual(found["not_measured"], [RESOLVE])

    def test_surroundings(self):
        good, stopped = steps((CORE, "theorem", {}), (STD, "theorem", {"status": STOPPED}))
        self.assertEqual(audit.surroundings([good, stopped]), [])
        for change in ({"status": 1}, {"cannot": ["why"]}, {"handed": []}):
            self.assertEqual(len(audit.surroundings([good | change])), 1)
        # A step that is told to stop has to do that at the first question.
        for change in ({"handed": stopped["handed"] * 2}, {"ends": good["ends"]}, {"handed": []}):
            self.assertEqual(len(audit.surroundings([stopped | change])), 1)
        bad = copy.deepcopy(good) | {"output": "another"}
        bad["handed"][0]["environment"].append("ANTT_CACHE_DEBUG")
        bad["handed"][0]["interfaces"][0][2] = "other bytes"
        bad["handed"][0]["bytes"]["carry"] = 0
        bad["handed"][0]["prover"] = "q"
        self.assertEqual(len(audit.surroundings([good, bad])), 4)

    def test_files(self):
        one = {"a/c.contracts": ["1", "2"], "a/c.theorem.cache/M": ["3", "3"]}
        self.assertEqual(audit.other_files(one, {"a/c.contracts": ["1", "2"]}), {"compared": 1, "differ": 0, "in": []})
        self.assertEqual(audit.other_files(one, {"a/c.contracts": ["9", "2"]}), {"compared": 1, "differ": 1, "in": ["a/c"]})

    def test_what_full_runs_have_shown(self):
        self.assertIs(audit.known("typeck", "compiler/typeck:typeck theorem"), False)
        self.assertIs(audit.known("typeck", "compiler/typeck:typeck contracts"), True)
        self.assertIsNone(audit.known("typeck", f"{CORE} typing"))  # its file says only that it passed
        self.assertIs(audit.known("pool", "compiler/pool:pool theorem"), False)
        outside = next(crate for crate in CRATES if crate not in BELOW)
        for key in (f"{outside} contracts", f"{LISTINGS} contracts"):
            self.assertIsNone(audit.known("pool", key))

    def test_what_is_done_again(self):
        strange, other = {"equal": True, "same_result": False}, {"equal": False}
        found = {
            f"{RESOLVE} contracts": strange,
            f"{HEADER} contracts": strange,
            f"{STD} theorem": other,
            f"{CORE} theorem": {"equal": True},
        }
        self.assertEqual(audit.to_do_again("typeck", found), [HEADER, RESOLVE, STD])
        self.assertEqual(audit.to_do_again("pool", found), [HEADER, RESOLVE])
        many = {f"{crate} theorem": other for crate in CRATES}
        self.assertEqual(len(audit.to_do_again("typeck", many)), LIMITS["most_done_again"])
        self.assertEqual(audit.expected([LISTINGS, CORE]), {(LISTINGS, "contracts"), (CORE, "contracts"), (CORE, "theorem")})


class Opened(unittest.TestCase):
    def test_a_trace(self):
        begins, done = (f'5 statx(AT_FDCWD</w>, "/rattled-antt-{it}", 0, 0, 0x7) = -1 ENOENT' for it in ("begins", "is-done"))
        trace = [
            '5 open("/etc/before", O_RDONLY) = 3',
            begins,
            '6 openat(AT_FDCWD</w>, "logic.cache/M.oantt", O_RDONLY) = 3</w/logic.cache/M.oantt>',
            '5 open("/proc/self/limits", O_RDONLY) = 3',
            '5 rename("out.cache/a", "/w/out.cache/b") = 0',
            "6 <... openat resumed>) = 3",
            '5 openat(9</w/logic.cache>, "../logic.cache2/x", O_RDONLY) = -1 ENOENT',
            '5 readlink("/proc/self/exe", "/w/program", 99) = 10',
            done,
            '5 open("/etc/later", O_RDONLY) = 3',
        ]
        found = audit.opened(trace, record("theorem", "a/c.theorem"))
        self.assertEqual(found["others"], ["/w/logic.cache2/x"])
        self.assertEqual([it for it in found["known"].values() if it], [1, 2, 1, 1])


class Judging(unittest.TestCase):
    def test_all_is_well(self):
        out = audit.report(*whole_trial())
        self.assertEqual((out["failures"], out["missing"]), ([], []))
        self.assertEqual(out["verdict"], {"the input": "nothing shows that the sum misses one", "what is left": "go on"})
        # What the made-up steps say is what the full runs have shown, so the shares have to be theirs.
        for arm, where in (("typeck", "all"), ("pool", "below_the_four")):
            for step in STEPS[:2]:
                self.assertEqual(out["pairs"][arm]["steps"][step]["equal_share"], KNOWN[arm]["shares"][where][step][1])
            self.assertEqual([it for it in out["pairs"][arm]["beside_them"].values() if isinstance(it, list) and it], [])
        self.assertLess(out["pairs"]["pool"]["among_all_crates"]["theorem"]["equal_share"], 0.31)
        self.assertEqual(out["parts"]["not_shown"], ["prover", "own cache"])

    def test_what_is_left(self):
        self.assertTrue(audit.report(*whole_trial(before=80))["verdict"]["what is left"].startswith("unclear"))
        data, files = whole_trial()
        for crate in FOUR:
            the_step(data[f"full-{crate.partition(':')[2]}"], crate, "theorem")["seconds"][1] *= 3
        self.assertEqual(audit.report(data, files)["verdict"]["what is left"], "stop")
        data, files = whole_trial()
        data["full-simplify"] = steps((audit.SIMPLIFY, "theorem", {"status": 1, "accepted": 0}))
        out = audit.report(data, files)
        self.assertEqual((out["verdict"]["what is left"], len(out["left"]["each"])), ("not measured", 3))
        self.assertEqual((out["verdict"]["the input"], out["missing"][0]), ("fails", f"{audit.SIMPLIFY} in full"))

    def test_a_run_that_stopped_early(self):
        data, files = whole_trial()
        out = audit.report({name: data[name] for name in ("ahead", "base")}, {"ahead": files["ahead"]})
        self.assertEqual(out["verdict"], {"the input": "not complete", "what is left": "not measured"})
        self.assertEqual(out["failures"], [])
        for it in (
            "the control limit",
            "the control again",
            f"{CORE} in full",
            "the pair with typeck: all",
            "the ordinary compiler's files",
        ):
            self.assertIn(it, out["missing"])
        self.assertEqual(audit.report({}, {})["left"]["all_theorems"], None)

    def test_a_pair_that_ran_in_part(self):
        data, files = whole_trial()
        data["pool"].remove(the_step(data["pool"], MEMO, "typing"))
        self.assertEqual(audit.report(data, files)["missing"], [f"the pair with pool: {MEMO} typing"])

    def test_a_crate_that_is_not_on_the_list(self):
        """Others need table_listings, so its contracts are made. A difference there has to be in the report."""
        data, files = whole_trial()
        data["base"] += steps((LISTINGS, "contracts", {}))
        data["typeck"] += steps((LISTINGS, "contracts", {"below": "1"}))
        out = audit.report(data, files)
        self.assertIn(f"{LISTINGS} contracts", out["pairs"]["typeck"]["differences"])
        self.assertEqual(out["missing"], ["the control typeck-again"])
        data["typeck-again"] += steps((LISTINGS, "contracts", {}))
        self.assertEqual(audit.report(data, files)["verdict"]["the input"], "nothing shows that the sum misses one")

    def test_more_than_the_runs_have_shown(self):
        """Where only the sum differs, a key takes less than it could. That is no failure, but the report has to say it."""
        data, files = whole_trial()
        key, its = (MEMO, "theorem"), data["pool"]
        self.assertIs(audit.known("pool", " ".join(key)), True)
        its[its.index(the_step(its, *key))] = steps((*key, {"libraries": "1", "answer": "j"}))[0]
        out = audit.report(data, files)
        self.assertEqual(out["pairs"]["pool"]["beside_them"]["other_sum_same_file"], [" ".join(key)])
        self.assertEqual(out["failures"], [])


class Planted(unittest.TestCase):
    """What has to turn the report red."""

    def failures(self, data, files):
        out = audit.report(data, files)
        self.assertEqual(out["verdict"]["the input"], "fails")
        return out["failures"]

    def test_equal_input_other_result(self):
        key = (HEADER, "contracts")
        for again, why in (("i", "so the sum misses an input"), ("j", "it goes by chance"), (None, "hasn't done it again")):
            data, files = whole_trial()
            the_step(data["typeck"], *key)["ends"][0]["interface"] = "j"
            if again:
                data["typeck-again"] += one_run([HEADER])
                the_step(data["typeck-again"], *key)["ends"][0]["interface"] = again
            found = self.failures(data, files)
            self.assertTrue(found[0].startswith("typeck: equal input, another result") and found[0].endswith(why), found)
            self.assertEqual(len(found), 1 + (again == "j"))

    def test_the_same_compiler_comes_to_something_else(self):
        for name in ("ahead-again", "again", "typeck-again"):
            for what in ("answer", "", ".cache/M"):
                data, files = whole_trial()
                it = next(it for it in data[name] if it["status"] == 0)
                if what == "answer":
                    it["ends"][0]["interface"] = "j"
                else:
                    files[name][it["output"] + what] = ["one j", "j"]
                self.assertEqual(
                    self.failures(data, files),
                    [f"the same compiler, the same input, another result: {name}: {it['crate']} {it['step']}"],
                )

    def test_the_same_compiler_hands_over_something_else(self):
        for name in ("ahead-again", "again", "threads", "typeck-again", "base"):
            data, files = whole_trial()
            # Of the ordinary call only what went ahead of it was made twice.
            it = next(it for it in data[name] if name != "base" or it["crate"] in audit.AHEAD)
            it["handed"][0]["parts"]["libraries"] = "1"
            it["handed"][0]["sum"] = audit.sum_of(it["handed"][0]["parts"])
            self.assertIn(f"the control {'after-the-edits' if name == 'base' else name} failed", self.failures(data, files))

    def test_a_call_that_lacks_a_step(self):
        for name in ("ahead-again", "again", "threads", "typeck-again", *audit.CONTROLS):
            data, files = whole_trial()
            data[name] = data[name][:-1] if name in audit.CONTROLS else data[name][:1]
            out = audit.report(data, files)
            self.assertEqual((out["verdict"]["the input"], out["missing"]), ("not complete", [f"the control {name}"]))

    def test_other_files_of_the_ordinary_compiler(self):
        data, files = whole_trial()
        path = next(iter(files["plain"]))
        files["plain"][path] = ["other", files["plain"][path][1]]
        self.assertEqual(self.failures(data, files), ["the ordinary compiler wrote other files: " + path.partition(".")[0]])
        files["plain"] = {"elsewhere": ["1", "1"]}
        self.assertEqual(audit.report(data, files)["missing"], ["the ordinary compiler's files"])

    def test_the_same_sum_where_full_runs_had_other_files(self):
        data, files = whole_trial()
        key = ("compiler/typeck:typeck", "theorem")
        data["typeck"][data["typeck"].index(the_step(data["typeck"], *key))] = steps((*key, {"status": STOPPED}))[0]
        self.assertEqual(self.failures(data, files), ["typeck: the same sum, but two full runs had other files: " + " ".join(key)])
        # What only the work after AnTT reads explains it.
        the_step(data["typeck"], *key)["handed"][0]["after"]["axioms"] = "1"
        out = audit.report(data, files)
        self.assertEqual(out["pairs"]["typeck"]["beside_them"]["same_sum_other_file_explained"], [" ".join(key)])
        self.assertEqual(out["failures"], [])

    def test_a_control_without_effect(self):
        for name in audit.CONTROLS:
            data, files = whole_trial()
            data[name] = one_run({crate for crate, _ in audit.CONTROLS[name]})
            self.assertEqual(self.failures(data, files), [f"the control {name} failed"])

    def test_an_observer_that_hashes_nothing_for_one_part(self):
        for part in audit.PARTS:
            for counts in (False, True):
                data, files = whole_trial()
                for its in data.values():
                    for record in (record for it in its for record in it["handed"]):
                        record["parts"][part] = "nothing"
                        record["sum"] = audit.sum_of(record["parts"])
                        record["bytes"][part] *= counts
                out = audit.report(data, files)
                self.assertIn(part, out["parts"]["not_shown"])
                # No control moves two of the parts. There only the bytes show it.
                self.assertEqual(out["verdict"]["the input"] == "fails", not counts or part not in ("prover", "own cache"))


class Running(unittest.TestCase):
    def test_every_call_has_its_minutes_in_their_order(self):
        """run.py from the first call to the last, over what the made-up steps say."""
        data, files = whole_trial()
        labels = []

        def call(arm, label, crates, steps=STEPS, **_):
            labels.append(label)
            arm.trial.calls[label] = {"problems": len(audit.surroundings(data.get(label, [])))}
            return audit.by_step(data.get(label, []))

        nothing = mock.Mock(return_value=None)
        with (
            mock.patch.multiple(
                run.Arm, call=call, manifest=lambda _, label, __: files.get(label, {}), forget=nothing, drop=nothing
            ),
            mock.patch.multiple(run, note=nothing, print=nothing, create=True),
            mock.patch.object(run.Arm, "edited", lambda *_: contextlib.nullcontext()),
            mock.patch.object(run.Trial, "traces", nothing),
            mock.patch.object(run.shutil, "copy2", nothing),
        ):
            run.Trial(Path("work")).run()
        self.assertEqual(labels, [label for label in MINUTES if label != "pool-again"])

    def test_no_call_takes_the_time_of_a_later_one(self):
        self.assertLessEqual(sum(MINUTES.values()), LIMITS["minutes_in_all"])
        trial = run.Trial(Path("work"))
        ends = [trial.end_of(label) - trial.began for label in MINUTES]
        self.assertEqual(ends, sorted(ends))
        self.assertAlmostEqual(ends[-1], 60 * LIMITS["minutes_in_all"])
        for end, minutes, before in zip(ends, MINUTES.values(), [0, *ends]):
            self.assertGreaterEqual(end - before, 60 * minutes - 1e-6)
        self.assertLess(trial.end_of("try-stop") - time.monotonic(), 60 * LIMITS["minutes_to_try"] + 1)

    def test_an_edit_is_undone(self):
        def texts(tree):
            return {it.relative_to(tree): it.read_text() for it in tree.rglob("*") if it.is_file()}

        for name, (crate, *edits) in run.EDITS.items():
            with tempfile.TemporaryDirectory() as folder:
                tree, package = Path(folder), crate.partition(":")[0]
                for file, old, _ in edits:
                    if old is not None:
                        (tree / package / file).parent.mkdir(parents=True, exist_ok=True)
                        (tree / package / file).write_text((ROOT / "rattle" / package / file).read_text())
                arm, before = run.Arm(mock.Mock(work=tree), "base", tree), texts(tree)
                with contextlib.suppress(KeyError), arm.edited(name):
                    after = texts(tree)
                    raise KeyError
                self.assertEqual(texts(tree), before)
                self.assertEqual(len(after), len(edits))
                self.assertFalse(before.items() & after.items())
                # It never edits a text that it doesn't know.
                (tree / package / edits[0][0]).write_text("another text")
                with self.assertRaises(ValueError), arm.edited(name):
                    pass


class Renaming(unittest.TestCase):
    def test_a_build_id(self):
        def image(own, notes=1):
            data = b"\x7fELF\x02\x01".ljust(32, b"\0") + struct.pack("<QQIHHHHHH", 64, 0, 0, 64, 56, 2, 0, 0, 0)
            note = (struct.pack("<III", 4, 8, 1) + b"GNU\0" + bytes(8)) + (struct.pack("<III", 4, 20, 3) + b"GNU\0" + own) * notes
            data += struct.pack("<IIQQQQQQ", 1, 0, 0, 0, 0, 9, 9, 1) + struct.pack(
                "<IIQQQQQQ", 4, 0, 176, 0, 0, len(note), len(note), 4
            )
            return data + note + b"code" + own

        with tempfile.TemporaryDirectory() as folder:
            old, new, result = (Path(folder, name) for name in ("old", "new", "result"))
            old.write_bytes(image(b"a" * 20))
            new.write_bytes(image(b"b" * 20))
            tools.rename(old, new, result)
            self.assertEqual(result.read_bytes(), image(b"a" * 20)[:-20] + b"b" * 20)
            for wrong in (image(b"a" * 20), image(b"b" * 20, notes=0), image(b"b" * 20, notes=2), b"other"):
                new.write_bytes(wrong)
                with self.assertRaises(SystemExit):
                    tools.rename(old, new, result)


class Itself(unittest.TestCase):
    def test_the_crates_are_there(self):
        for crate in {*CRATES, *BELOW, *audit.AHEAD, *audit.AGAIN, *LIMITS["plain"]}:
            package, _, name = crate.partition(":")
            self.assertIn(f'name = "{name}"', (ROOT / "rattle" / package / "BUILD.bazel").read_text())
            self.assertIn(crate, CRATES)
        self.assertTrue(set(FOUR) <= set(BELOW) <= set(CRATES))

    def test_the_edits_fit(self):
        for crate, *edits in run.EDITS.values():
            for file, old, _ in edits:
                path = ROOT / "rattle" / crate.partition(":")[0] / file
                self.assertEqual(path.read_text().count(old) if old else path.exists(), bool(old))

    def test_the_known_results_fit(self):
        self.assertEqual(set(KNOWN) - {"what"}, set(PAIRS))
        for arm, crates in PAIRS.items():
            its = KNOWN[arm]["other"], KNOWN[arm]["unknown"]
            self.assertFalse(set(its[0]) & set(its[1]))
            for key in (*its[0], *its[1]):
                crate, step = key.split(" ")
                self.assertTrue(crate in crates and step in CRATES[crate], key)
            where = KNOWN[arm]["among"]
            for step in STEPS:
                time_of = {crate: CRATES[crate][step] for crate in crates if step in CRATES[crate]}
                same = sum(it for crate, it in time_of.items() if audit.known(arm, f"{crate} {step}"))
                unknown = sum(it for crate, it in time_of.items() if audit.known(arm, f"{crate} {step}") is None)
                for share, now in zip(KNOWN[arm]["shares"][where][step], (same, same + unknown)):
                    self.assertAlmostEqual(share, now / sum(time_of.values()), 3)

    def test_the_controls_are_explained(self):
        others = {*audit.REPEATS, "after-the-edits", *(f"{arm}-again" for arm in PAIRS), "none"}
        self.assertEqual(set(LIMITS["controls"]), {*audit.CONTROLS, *others})
        self.assertEqual({LAYOUT, ORDER, HEADER} - {crate for its in audit.CONTROLS.values() for crate, _ in its}, set())


if __name__ == "__main__":
    unittest.main()
