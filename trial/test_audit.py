#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Light checks of audit.py with made-up steps, and that the trial's own files fit together."""

import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path

import audit
import run
from audit import CORE, CRATES, FOUR, HEADER, LAYOUT, LIMITS, ORDER, RESOLVE, SIMPLIFY, STD, STOPPED, WEIGHTS

import tools

ROOT = Path(__file__).resolve().parent.parent


def record(step, output, pid=7, **parts):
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
        "after": {"whole": "0", "axioms": "0"},
        "prover": "p",
        "libraries": [["Rattle.a", "files", parts["libraries"]]],
        "folders": [],
        "caches": [["logic.cache", "3", "9", "c"]],
        "interfaces": [["Rattle.b", parts["below"], "again" + parts["below"], "2", "9"]],
        "places": {"threads": "12", "cache": "out.cache", "here": "/w", "stack": "s"},
        "environment": ["PWD", "RATTLED_HANDED"],
        "times": [["check", 100, 100], ["handed", 1000, 2000], ["hashed", 1100, 2500]],
    }


def log(step, output, status=0, seconds=(10, 38, 2), answered=(9000, 34500), handed=None, **parts):
    """A step's lines, as they stand in Bazel's log."""
    handed = handed if handed is not None else record(step, output, **parts)
    lines = ["INFO: From Checking it:", "handed-v1 " + json.dumps(handed)] if handed else []
    if status == 0:
        end = {
            "pid": 7,
            "words": handed["words"],
            "accepted": 1,
            "interface": "i",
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
    """By crate and step, each from (crate, step, what else)."""
    return audit.steps("".join(log(step, output(crate, step), **more) for crate, step, more in all_steps))


def whole_trial(share=1.0, before=2.5):
    """All calls of a run where so much of the theorem time has equal input."""
    left, base, other = sum(it.get("theorem", 0) for it in CRATES.values()) * share, [], []
    for crate, it in sorted(CRATES.items(), key=lambda it: -it[1].get("theorem", 0)):
        time = it.get("theorem", 0)
        whole = time < LIMITS["in_full_below_s"]
        left -= time
        for its, parts in ((base, {}), (other, {} if left >= 0 else {"below": "1"})):
            its.append((crate, "contracts", {}))
            its.append((crate, "theorem", parts if whole else {"status": STOPPED, "seconds": (1, before, 0), **parts}))
    calls = {
        "base": base,
        "typeck": other,
        "facade": [it for it in base if it[0] in WEIGHTS["below_the_four"]],
        "ahead-again": base[2:4],
        "again": base[:2],
        "threads": base[1:2],
    }
    for crate in FOUR:
        seconds = CRATES[crate]["theorem"]
        its = record("theorem", output(crate, "theorem"))
        # A sixth goes before AnTT, a hundredth for the hashing and a tenth after AnTT.
        its["times"] = [["check", 0, 0], ["handed", 1, int(seconds * 160)], ["hashed", 2, int(seconds * 170)]]
        more = {"handed": its, "seconds": (100, seconds, 0), "answered": (90, int(seconds * 900))}
        calls["full-" + crate.partition(":")[2]] = [(crate, "theorem", more)]
    changed = {"limit": "limits", "clause": "below", "option": "layout", "proof": "libraries", "logic": "logic"}
    for name, part in changed.items():
        calls[name] = [
            (crate, step, {part: "1", "status": STOPPED if step == "theorem" else 0}) for crate, step in audit.CONTROLS[name]
        ]
    return {label: steps(*its) for label, its in calls.items()}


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
        one, other = steps((CORE, "theorem", {}), (STD, "theorem", {}))
        other["handed"][0]["after"]["axioms"] = "1"
        found = audit.compare({(CORE, "theorem"): one}, {(CORE, "theorem"): other})
        self.assertEqual(found, {f"{CORE} theorem": {"equal": True, "after": ["axioms"], "same_result": True}})

    def test_share_counts_what_is_missing_as_unequal(self):
        found = audit.share(
            {f"{CORE} theorem": {"equal": True}, f"{STD} theorem": {"equal": False}}, "theorem", {CORE, STD, RESOLVE}
        )
        total = sum(CRATES[crate]["theorem"] for crate in (CORE, STD, RESOLVE))
        self.assertEqual(found["equal_share"], round(CRATES[CORE]["theorem"] / total, 4))
        self.assertEqual((found["measured"], found["equal"], found["unequal"]), (2, 1, [STD]))

    def test_surroundings(self):
        (good,) = steps((CORE, "theorem", {}))
        self.assertEqual(audit.surroundings([good]), [])
        for change in ({"status": 1}, {"cannot": ["why"]}, {"handed": []}):
            self.assertEqual(len(audit.surroundings([good | change])), 1)
        bad = copy.deepcopy(good) | {"output": "another"}
        bad["handed"][0]["environment"].append("ANTT_CACHE_DEBUG")
        bad["handed"][0]["interfaces"][0][2] = "other bytes"
        self.assertEqual(len(audit.surroundings([good, bad])), 2)

    def test_files(self):
        one = {"a/c.contracts": ["1", "2"], "a/c.theorem.cache/M": ["3", "3"]}
        self.assertEqual(audit.other_files(one, {"a/c.contracts": ["9", "2"]}, True), {"compared": 1, "differ": 0, "in": []})
        self.assertEqual(audit.other_files(one, {"a/c.contracts": ["9", "2"]}, False), {"compared": 1, "differ": 1, "in": ["a/c"]})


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
    def judged(self, **more):
        return audit.report(whole_trial(**more), {})

    def test_all_is_well(self):
        out = self.judged()
        self.assertEqual((out["problems"], out["failed_controls"], out["controls_not_run"]), ([], [], []))
        self.assertEqual(out["verdict"], {"same image": "go on", "another image": "go on", "what is left": "go on"})
        self.assertEqual(out["pairs"]["typeck"]["steps"]["theorem"]["equal_share"], 1)

    def test_the_limits_hold(self):
        self.assertEqual(self.judged(share=0.72)["verdict"]["same image"], "go on")
        self.assertEqual(self.judged(share=0.68)["verdict"]["same image"], "stop")
        self.assertTrue(self.judged(before=80)["verdict"]["what is left"].startswith("unclear"))

    def test_one_step_fails_the_image_pair(self):
        data = whole_trial()
        data["facade"][5]["handed"][0]["parts"]["tables"] = data["facade"][5]["handed"][0]["sum"] = "1"
        self.assertEqual(audit.report(data, {})["verdict"]["another image"], "fails")
        del data["facade"][5]
        self.assertTrue(audit.report(data, {})["verdict"]["another image"].startswith("unclear"))

    def test_some_went_ahead(self):
        data = whole_trial()
        every = audit.report(data, {})
        data["ahead"], data["base"] = data["base"][:9], data["base"][9:]
        self.assertEqual(audit.report(data, {}), every)

    def test_a_run_that_stopped_early(self):
        data = whole_trial()
        out = audit.report({"base": data["base"]}, {})
        self.assertEqual(set(out["verdict"].values()), {"not measured"})
        self.assertIn("limit", out["controls_not_run"])
        self.assertEqual(audit.report({}, {})["left"]["all_theorems"], None)

    def test_a_control_without_effect(self):
        for name in audit.CONTROLS:
            data = whole_trial()
            data[name] = [it for it in data["base"] if (it["crate"], it["step"]) in audit.CONTROLS[name]]
            out = audit.report(data, {})
            self.assertEqual(out["failed_controls"], [name])
            self.assertIn("controls", out["verdict"])

    def test_the_same_twice_differs(self):
        for name in ("ahead-again", "again", "threads", "full-simplify"):
            data = whole_trial()
            data[name][-1]["handed"][0]["parts"]["libraries"] = data[name][-1]["handed"][0]["sum"] = "1"
            self.assertEqual(len(audit.report(data, {})["failed_controls"]), 1)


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
        for crate in {
            *CRATES,
            *WEIGHTS["below_the_four"],
            *run.AGAIN,
            *LIMITS["traced"],
            *LIMITS["plain"],
            HEADER,
            ORDER,
            LAYOUT,
            SIMPLIFY,
        }:
            package, _, name = crate.partition(":")
            self.assertIn(f'name = "{name}"', (ROOT / "rattle" / package / "BUILD.bazel").read_text())
            self.assertIn(crate, CRATES)
        self.assertTrue(set(FOUR) <= set(WEIGHTS["below_the_four"]) <= set(CRATES))
        # What the edits touch may not be below the four, whose steps run after them.
        self.assertFalse({HEADER, ORDER, LAYOUT} & set(WEIGHTS["below_the_four"]))

    def test_the_edits_fit(self):
        for crate, file, old, new in run.EDITS.values():
            self.assertEqual((ROOT / "rattle" / crate.partition(":")[0] / file).read_text().count(old), 1)
            self.assertNotEqual(old, new)

    def test_the_controls_are_explained(self):
        others = {"ahead-again", "again", "threads", "changed-again", "in-full"}
        self.assertEqual(set(LIMITS["controls"]), {*audit.CONTROLS, *others})


if __name__ == "__main__":
    unittest.main()
