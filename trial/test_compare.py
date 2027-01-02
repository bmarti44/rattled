# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
import copy
import tempfile
import unittest
from pathlib import Path

import compare as c


def fixture():
    return {
        "actions": [
            {
                "mnemonic": "Rattle" + path.rsplit(".", 1)[-1].title(),
                "arguments": ["bin/rattle", path.rsplit(".", 1)[-1], "--threads", "4", "--output", "bin/" + path],
            }
            for _, path in c.ALL.values()
        ]
    }


class Compare(unittest.TestCase):
    def test_explicit_commands_without_omissions(self):
        query = fixture()
        self.assertEqual(set(c.actions(query)), set(c.ALL))
        bad = copy.deepcopy(query)
        bad["actions"][0]["arguments"].append("--no-module-files")
        for item in [bad, {"actions": query["actions"][:-1]}, {"actions": query["actions"] * 2}]:
            with self.assertRaises(ValueError):
                c.actions(item)

    def test_each_question_has_its_own_pair(self):
        order, pairs, _ = c.PARTS["paths"]
        # L takes 100 and drifts by 1 at each run. N takes 2% less than L, and E takes 1% more than N.
        data = {k: [100, 98.98 - 0.49, 98.98 + 0.5, 98.98 + 0.5, 98.98 - 0.49, 102] for k in c.STEPS}
        self.assertAlmostEqual(c.estimate(data, order, pairs["three commits"])["total"], 100 * (196.98 / 202 - 1))
        self.assertAlmostEqual(c.estimate(data, order, pairs["large pages"])["total"], 100 * (198.96 / 196.98 - 1))
        for bad in ({k: v[:4] for k, v in data.items()}, {k: v for k, v in data.items() if k != "os"}):
            with self.assertRaises(ValueError):
                c.estimate(bad, order, pairs["large pages"])

    def test_the_cost_of_a_step_matters(self):
        data = {k: [100, 100, 100, 100] for k in c.STEPS}
        data["base"] = [100, 101, 101, 100]
        data["reports"] = [1, 2, 2, 1]
        est = c.estimate(data, "ABBA", "AB")
        self.assertAlmostEqual(est["total"], (782 + 355.898 * 100 / 201) / sum(c.MINUTES.values()))

    def test_the_table_has_processor_and_clock_time(self):
        # B takes a tenth less of the processor and a fifth less by the clock.
        runs = [dict(cpu=c, system=0.1, wall=w, faults=1, peak_mib=1) for c, w in [(10, 5), (9, 4), (9, 4), (10, 5)]]
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            rows = [dict(number=n, step=step, order="ABBA", runs=runs) for n in range(3) for step in c.STEPS]
            rows += [dict(number="large", step=step, order="ABBA", runs=runs) for step in c.EXTRA]
            (out / "runs.jsonl").write_text("".join(c.json.dumps(row) + "\n" for row in rows))
            blocks = [{step: [run["cpu"] for run in runs] for step in c.STEPS}] * 3
            c.write(out / "intervals.json", {"profile": c.summary(blocks, "ABBA", "AB")})
            c.write(out / "large.json", {})
            text = c.table(out, {"profile": "AB"})
        self.assertIn("|profile (A to B)|-10.00%|-10.00 to -10.00%|", text)
        self.assertIn("|profile (A to B), by the clock|-20.00%|-20.00 to -20.00%||", text)

    def test_interval(self):
        self.assertGreater(c.interval([0] * 18 + [4])["high"], 0.5)
        self.assertAlmostEqual(c.interval([0, 2])["high"], 13.707)
        with self.assertRaises(ValueError):
            c.interval([1])

    def test_the_program_says_its_path(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log"
            log.write_text("engine-pages D\nsomething\nengine-path cut old\n")
            c.check_path("L", "theorem", log)
            c.check_path("A", "theorem", log)
            for arm in "NE":
                with self.assertRaises(ValueError):
                    c.check_path(arm, "theorem", log)
            log.write_text("engine-pages E\nengine-path answer new\n")
            c.check_path("E", "logic", log)
            with self.assertRaises(ValueError):  # a theorem always cuts
                c.check_path("E", "theorem", log)
            log.write_text("")
            with self.assertRaises(ValueError):
                c.check_path("N", "logic", log)

    def test_all_outputs_are_fresh(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "one").touch()
            (root / "two").touch()
            words = ["--output", "one", "--each", "--output", "two"]
            args, pairs = c.outputs(words, root, root / "tmp")
            self.assertEqual(args[1], str(root / "tmp/one"))
            self.assertEqual(args[-1], str(root / "tmp/two"))
            self.assertEqual(len(pairs), 2)
            with self.assertRaises(ValueError):
                c.outputs(words * 2, root, root / "tmp")

    def test_a_real_execution_and_a_mutated_answer(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            arm = path / "A"
            root = arm / "base/execroot/_main/bin/compiler/base"
            root.mkdir(parents=True)
            (arm / "actions.json").write_text(c.json.dumps(fixture()))
            answer = root / "base.theorem"
            answer.write_bytes(b"abc")
            binary = arm / "rattle"
            binary.write_text('#!/bin/sh\n[ "$4" = --output ] && printf abc > "$5"\n')
            binary.chmod(0o700)
            trial = c.Trial(path, path, "A")
            trial.run("A", "base")
            self.assertFalse((path / "outputs").exists())
            answer.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                trial.run("A", "base")


class Evidence(unittest.TestCase):
    def test_control_replaces_only_the_stamps(self):
        import struct

        import witness

        with tempfile.TemporaryDirectory() as d:
            paths = []
            for tag in (b"a", b"b"):
                folder = Path(d) / tag.decode()
                folder.mkdir()
                (folder / "source").write_bytes(tag * 64)
                header = bytearray(120)
                header[:6] = b"\x7fELF\x02\x01"
                struct.pack_into("<Q", header, 32, 64)
                struct.pack_into("<HH", header, 54, 56, 1)
                struct.pack_into("<IIQQQQQQ", header, 64, 4, 0, 120, 0, 0, 24, 24, 4)
                exe = folder / "rattle"
                exe.write_bytes(header + struct.pack("<III", 4, 8, 3) + b"GNU\0" + tag * 8 + b"!" + tag * 64 + b"!" + tag)
                paths.append(exe)
            control = Path(d) / "result"
            witness.controlled(*paths, control)
            self.assertEqual(control.read_bytes(), paths[0].read_bytes()[:-1] + b"b")
            self.assertTrue(paths[1].read_bytes().endswith(b"b" * 8 + b"!" + b"b" * 64 + b"!b"))
