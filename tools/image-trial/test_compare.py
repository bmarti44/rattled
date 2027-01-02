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

    def test_identical_and_boundary(self):
        def group(t):
            return {k: [99, t, t, 101] for k in c.STEPS}

        self.assertAlmostEqual(c.estimate(group(100))["total"], 0)
        self.assertAlmostEqual(c.summary([group(100.5)] * 5)["total"]["high"], 0.5)
        self.assertGreater(c.summary([group(100), group(101)] * 3)["total"]["high"], 0.5)
        self.assertEqual(c.noise([group(80), group(90)])[0]["base"], [99, 101, 99, 101])

    def test_the_cost_of_a_step_matters(self):
        data = {k: [100, 100, 100, 100] for k in c.STEPS}
        data["base"] = [100, 101, 101, 100]
        data["reports"] = [1, 2, 2, 1]
        est = c.estimate(data)
        self.assertAlmostEqual(est["total"], (782 + 355.898 * 100 / 201) / sum(c.MINUTES.values()))
        del data["os"]
        with self.assertRaises(ValueError):
            c.estimate(data)

    def test_extreme_observation_stays_in(self):
        self.assertGreater(c.interval([0] * 18 + [4])["high"], 0.5)
        self.assertAlmostEqual(c.interval([0, 2])["high"], 13.707)
        with self.assertRaises(ValueError):
            c.interval([1])

    def test_six_in_order(self):
        data = {k: [98, 96, 102, 104, 100, 102] for k in c.STEPS}
        self.assertAlmostEqual(c.estimate(data, (1, 4))["total"], -2)
        self.assertAlmostEqual(c.estimate(data, (2, 3))["total"], 3)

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
            binary.write_text('#!/bin/sh\nprintf abc > "$5"\n')
            binary.chmod(0o700)
            trial = c.Trial(path, path, "A")
            trial.run("A", "base")
            self.assertFalse((path / "outputs").exists())
            answer.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                trial.run("A", "base")


class Evidence(unittest.TestCase):
    def test_a_truncated_record_is_not_a_smaller_workload(self):
        import struct

        import witness

        with tempfile.TemporaryDirectory() as d:
            tape = Path(d) / "frames"
            data = (
                b"K"
                + struct.pack("<QQ", 1, 0)
                + b"D"
                + struct.pack("<QQ", 2, 1)
                + b"X"
                + struct.pack("<4Q", 2, 0, 1, 1)
                + b"\x01xy"
            )
            tape.write_bytes(data)
            self.assertEqual(witness.tally(tape)["questions"], 1)
            tape.write_bytes(data[:-1])
            with self.assertRaises(ValueError):
                witness.tally(tape)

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

    @unittest.skipUnless(c.sys.platform == "linux", "Linux /proc")
    def test_count_concurrent_memory(self):
        import build

        with tempfile.TemporaryDirectory() as d:
            where = Path(d)
            build.run(where, ["/bin/sh", "-c", "sleep 1 & sleep 1 & wait"])
            self.assertGreater(c.json.loads((where / "time.json").read_text())["peak_kib"]["Pss"], 0)

    def test_only_an_orderly_refusal_counts(self):
        from limits import classify

        stack = "deep recursion: checking this needs more than the 1024 MiB of stack"
        memory = "holds 1.2 GiB of memory and swap, over nine tenths of what it can have"
        self.assertEqual(classify(0, "", True), "pass")
        self.assertEqual(classify(1, stack, False), "stack")
        self.assertEqual(classify(1, memory, False), "memory")
        for result in (
            (1, stack, True),
            (1, "syntax error", False),
            (1, stack + " panicked", False),
            (0, memory, True),
            (137, memory, False),
            (-11, stack, False),
            (1, stack + memory, False),
        ):
            with self.assertRaises(ValueError):
                classify(*result)
