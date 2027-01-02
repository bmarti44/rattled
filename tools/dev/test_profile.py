# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The profile job has no authority to publish. A missing sample isn't a timing."""

import json
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import profile_steps as steps  # noqa: E402


def action(path):
    kind = path.split(".")[-1]
    return {"mnemonic": "Rattle" + kind.title(), "arguments": ["bin/rattle", kind, "--output", "bin/" + path, "--threads", "4"]}


class Profile(unittest.TestCase):
    def test_only_five_steps_count_once_and_with_one_worker(self):
        self.assertEqual(len(steps.TRAIN), 5)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in steps.TRAIN:
                args = action(path)["arguments"][1:]
                command, file = steps.training(root, args)
                self.assertEqual(command, [*args[:-1], "1"])
                self.assertEqual(args[-1], "4")
                with self.assertRaises(FileExistsError):
                    steps.training(root, args)
                with self.assertRaises(ValueError):
                    steps.counters(root)
                file.write_bytes(b"counts")
            self.assertEqual(len(steps.counters(root)), 5)
            args = action("library/core/core.theorem")["arguments"][1:]
            self.assertEqual(steps.training(root, args), (args, None))

    def test_measure_the_same_complete_actions(self):
        rows = [action(path) for path in steps.SAMPLE]
        self.assertEqual(set(steps.commands(rows)), set(steps.SAMPLE))
        for broken in [rows[:-1], rows * 2]:
            with self.assertRaises(ValueError):
                steps.commands(broken)
        for extra in ("--no-module-files", "--trial", "args.params", "@file"):
            rows[0]["arguments"].append(extra)
            with self.assertRaises(ValueError):
                steps.commands(rows)
            rows[0]["arguments"].pop()

    def test_measurement_runs_both_orders_and_checks_every_output(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            for arm in "UAB":
                root = work / arm
                root.mkdir()
                rows = [action(path) for path in steps.SAMPLE]
                (root / "actions.json").write_text(json.dumps({"actions": rows}))
                (root / "rattle").write_text(
                    "#!/bin/sh\nset -eu\necho "
                    + arm
                    + " >> "
                    + shlex.quote(str(work / "order"))
                    + '\necho measure > "$3"\nmkdir "$3.files"\necho proof > "$3.files/item.oantt"\n'
                )
                (root / "rattle").chmod(0o755)
                for name in steps.SAMPLE:
                    output = root / "base/execroot/_main/bin" / name
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_text("measure\n")
                    modules = output.with_name(output.name + ".files")
                    modules.mkdir()
                    (modules / "item.oantt").write_text("proof\n")
            for pair, seconds, wins in (("AB", 1, 1), ("UB", 2, 0)):
                ticks = [0, 2, 0, seconds, 0, seconds, 0, 2] * len(steps.SAMPLE)
                with patch.object(steps, "cpu", side_effect=ticks):
                    self.assertEqual(steps.measure(work, 1, pair), wins)
                order = work / "order"
                self.assertEqual(order.read_text().splitlines(), list(pair + pair[::-1]) * len(steps.SAMPLE))
                order.unlink()
            (modules / "item.oantt").write_text("wrong")
            with self.assertRaises(ValueError):
                steps.measure(work, 1, "AB")

    def test_only_manually_requested_and_read_only(self):
        workflow = (ROOT / ".github/workflows/image-profile.yml").read_text()
        for rule in ("on:\n  workflow_dispatch:\n", "permissions:\n  contents: read", "persist-credentials: false"):
            self.assertIn(rule, workflow)
        self.assertNotRegex(workflow, r"(?i)\b(write|push|secrets|pull_request|schedule|workflow_run)\b")


if __name__ == "__main__":
    unittest.main()
