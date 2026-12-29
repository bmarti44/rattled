#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Exercise the worker protocol, including compiler failure and a build without a worker."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[2] / "rattle/bazel/edit_worker.py"
STAND_IN = r"""#!/usr/bin/env python3
import os
import sys
from pathlib import Path

assert sys.argv[1] == "theorem"
assert sys.argv[-2:] == ["two words", "input.rt"]
if sys.argv[2] != "--incremental":
    assert sys.argv[2] == "--name"
    print("checked once")
    sys.exit(0)
while True:
    text = Path("input.rt").read_text(encoding="utf-8")
    if text == "short":
        print("made: f")
        sys.exit(0)
    if text == "broke":
        print("the compiler stopped", file=sys.stderr)
        sys.exit(2)
    if text == "bad":
        print("wrong" * 40000, file=sys.stderr, flush=True)
    print(f"made: f{os.getpid()}\nmoved:\nfixed:\nagain:")
    print("failed" if text == "bad" else "ok", flush=True)
    if not sys.stdin.readline():
        break
"""


class Worker(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        tool = self.root / "compiler"
        tool.write_text(STAND_IN, encoding="utf-8")
        tool.chmod(0o755)
        self.command = [sys.executable, "-B", WORKER, tool]

    def test_success_and_failure_only_say_what_this_edit_said(self):
        command = [*self.command, "--persistent_worker"]
        with subprocess.Popen(
            command,
            cwd=self.root,
            env=dict(os.environ, RATTLE_EDIT_COUNTS="1"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as worker:

            def check(text, status, name="one", step="theorem"):
                (self.root / "input.rt").write_text(text, encoding="utf-8")
                words = [step, "--name", name, "two words", "input.rt"]
                print(json.dumps(dict(requestId=42, arguments=words)), file=worker.stdin, flush=True)
                result = json.loads(worker.stdout.readline())
                self.assertEqual(result["requestId"], 42)
                self.assertEqual(result["exitCode"], status)
                return result["output"]

            def process(reply):
                return reply.split("made: f")[1].splitlines()[0]

            first = check("right", 0)
            self.assertIn("started", first)
            wrong = check("bad", 1)
            self.assertEqual(wrong.count("wrong"), 40000)
            self.assertEqual(process(first), process(wrong))
            again = check("right", 0)
            self.assertIn("resumed", again)
            self.assertNotIn("wrong", again)
            self.assertEqual(process(first), process(again))
            self.assertIn("started", check("right", 0, name="two"))
            self.assertIn("the compiler stopped", check("broke", 1))
            self.assertIn("complete answer", check("short", 1))
            self.assertIn("started", check("right", 0))
            self.assertIn("only the theorem", check("right", 1, step="verdict"))
            worker.stdin.close()
            self.assertEqual(worker.wait(timeout=10), 0)

    def test_default_protocol_and_quiet_mode(self):
        request = {"arguments": ["theorem", "--name", "one", "two words", "input.rt"]}
        (self.root / "input.rt").write_text("right", encoding="utf-8")
        result = subprocess.run(
            [*self.command, "--persistent_worker"],
            input=json.dumps(request) + "\n",
            cwd=self.root,
            env=dict(os.environ, RATTLE_EDIT_COUNTS=""),
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout), {"exitCode": 0, "requestId": 0, "output": ""})
        self.assertEqual(result.stderr, "")

    def test_a_sandbox_action_reads_the_same_arguments(self):
        for name, words in (("one", "theorem\n--name\ntwo words\n"), ("two", "input.rt\n")):
            (self.root / name).write_text(words, encoding="utf-8")
        answer = subprocess.run(
            [*self.command, "@one", "@two"], cwd=self.root, capture_output=True, text=True, timeout=10, check=True
        )
        self.assertEqual(answer.stdout, "checked once\n")
        self.assertEqual(answer.stderr, "")
