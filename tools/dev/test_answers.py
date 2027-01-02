# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Planted faults in the account of fresh calls and earlier answers."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from contexts import enter, inside
from receipts_for_tests import row, write

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import answers

Q, A, OTHER = "a" * 64, "b" * 64, "c" * 64


class Accounts(unittest.TestCase):
    def setUp(self):
        self.root = Path(enter(self, tempfile.TemporaryDirectory()))
        enter(self, inside(self.root))
        enter(self, mock.patch.dict(os.environ, GITHUB_RUN_ID="77"))
        enter(self, mock.patch.object(answers.kept_proofs, "RATTLE", self.root))
        self.tell = enter(self, mock.patch.object(answers.earlier, "tell"))
        self.allowed = {(45, "1", Q): A}
        self.folder = self.root / "accounts"
        self.folder.mkdir()
        (self.root / "verdicts").mkdir()

    def make(self, role="1", mode="take", calls="11", asked=None, decisions=None):
        if asked is None:
            asked = ["1"]
        if decisions is None:
            decisions = [[Q, A, 45], [OTHER, A, 0]]
        identity = ["abcdefgh", "bazel-out/k8-opt/bin", "main.theorem"]
        outputs = [identity[1] + "/" + identity[2]]
        actions = [[*identity, calls, asked, decisions]]
        report = dict(
            role=role, run=77, mode=mode, actions=actions, errors=[], receipts=[[*identity, "made", outputs]], outputs=outputs
        )
        (self.folder / f"questions-{role}.json").write_text(json.dumps(report), encoding="utf-8")

    def count(self, mode="take", jobs=("1",)):
        return answers.audit(self.folder, 77, jobs, mode, self.allowed, {})

    def test_a_step_can_take_once_and_ask_once(self):
        self.make()
        self.assertEqual(self.count(), {"1": {OTHER: A}})
        self.tell.assert_called_once_with("AnTT answers in run 77 — 1 fresh, 1 taken.", "- 1 from run 45")

    def test_a_hit_that_ran_anyway_or_a_lost_call_is_red(self):
        for calls, asked in [("11", ["0", "1"]), ("11", ["0"]), ("11", []), ("111", ["1"]), ("1", ["1"])]:
            self.make(calls=calls, asked=asked)
            with self.subTest(calls=calls, asked=asked), self.assertRaises(ValueError):
                self.count()

    def test_no_unconfirmed_or_protected_hit(self):
        for mode in ["fill", "weekly", "observe"]:
            self.make(mode=mode)
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "unexpected hit"):
                self.count(mode)
        self.make()
        for allowed in [{}, {(44, "1", Q): A}, {(45, "2", Q): A}, {(45, "1", Q): OTHER}]:
            self.allowed = allowed
            with self.subTest(allowed=allowed), self.assertRaisesRegex(ValueError, "unconfirmed"):
                self.count()

    def test_one_missing_job_or_a_contradiction_across_jobs(self):
        self.make()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.count(jobs=("1", "macos"))
        self.make("macos", calls="1", asked=["0"], decisions=[[Q, OTHER, 0]])
        with self.assertRaisesRegex(ValueError, "two answers"):
            self.count(jobs=("1", "macos"))
        self.assertIn(Q, Path("library-disagreement.txt").read_text(encoding="utf-8"))

    def test_receipts_include_verdicts_and_exclude_whole_step_handovers(self):
        it = row("made", "main.theorem")
        write(self.root, it, "began")
        write(self.root, it)
        write(self.root, row("taken", "other.theorem", OTHER))
        for number in [it.id, "abcdefgh"]:
            step = self.root / "trace" / number
            step.mkdir(parents=True)
            for file, data in [("calls", "1"), ("asked", "0\n"), ("answers", "- - 0\n")]:
                (step / file).write_text(data, encoding="utf-8")
        self.leave_verdict(it)
        answers.report(self.root, "1", "observe")
        Path("questions-1.json").rename(self.folder / "questions-1.json")
        self.assertEqual(self.count("observe"), {"1": {}})
        self.tell.assert_called_once_with("AnTT answers in run 77 — 2 fresh, 0 taken.")
        (self.root / "trace/abcdefgh").rename(self.root / "unmatched")
        self.red("unreceipted")
        (self.root / "verdicts/abcdefgh.made").unlink()
        self.red("unfinished")
        (self.root / "verdicts/abcdefgh.began").unlink()
        self.red("unaccounted output")

    def red(self, reason):
        answers.report(self.root, "1", "observe")
        Path("questions-1.json").replace(self.folder / "questions-1.json")
        with self.assertRaisesRegex(ValueError, reason):
            self.count("observe")

    def leave_verdict(self, it):
        folder = self.root / it.configuration
        folder.mkdir(parents=True)
        for name in [it.step, "other.theorem", "main.verdict", "twin.verdict"]:
            (folder / name).write_bytes(b"proof")
        for what, sha in [("began", "-"), ("made", A)]:
            (self.root / f"verdicts/abcdefgh.{what}").write_text(
                f"{it.configuration}\nmain.verdict\n-\n-\n-\n{sha}  main.verdict\n{sha}  twin.verdict\n", encoding="utf-8"
            )

    def test_empty_calls_have_no_reason_for_a_made_theorem(self):
        self.make(calls="", asked=[], decisions=[])
        self.make("2")
        self.allowed[45, "2", Q] = A
        with self.assertRaisesRegex(ValueError, "calls"):
            self.count(jobs=("1", "2"))

    def test_replacing_an_action_or_changing_configuration_is_red(self):
        self.make()
        file = self.folder / "questions-1.json"
        for change in ("duplicate", "configuration", "receipt", "output"):
            data = json.loads(file.read_bytes())
            identity = ["12345678", "bazel-out/k8-opt/bin", "second.theorem"]
            out = identity[1] + "/" + identity[2]
            data["receipts"].append([*identity, "made", [out]])
            data["outputs"].append(out)
            data["actions"].append([*identity, *data["actions"][0][3:]])
            if change == "duplicate":
                data["actions"][1] = data["actions"][0]
            elif change == "configuration":
                data["actions"][1][1] = "bazel-out/other/bin"
            elif change == "receipt":
                data["receipts"][1][0] = "abcdefgh"
            else:
                data["outputs"].pop()
            file.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.count()
            self.make()

    def test_a_partial_account_catches_a_named_refusal_even_when_a_job_is_lost(self):
        self.make("2", "weekly", calls="11", asked=["0"], decisions=[[Q, "-", 0]])
        with self.assertRaisesRegex(ValueError, "fresh refusal"):
            answers.audit(self.folder, 77, {"1", "2"}, "weekly", {}, {Q: A})
        self.assertIn(Q, Path("library-disagreement.txt").read_text(encoding="utf-8"))

    def test_lost_trace_files_do_not_hide_a_completed_refusal(self):
        trace = self.root / "trace/abcdefgh"
        trace.mkdir(parents=True)
        (trace / "answers").write_text(f"broken row\n{Q} - 0\n", encoding="ascii")
        answers.report(self.root, "1", "weekly")
        Path("questions-1.json").rename(self.folder / "questions-1.json")
        with self.assertRaisesRegex(ValueError, "fresh refusal"):
            answers.audit(self.folder, 77, {"1"}, "weekly", {}, {Q: A})

    def test_parts_and_cross_builds(self):
        self.assertEqual(len(answers.roles("")), 23)
        self.assertEqual(len(answers.roles("big")), 7)
        self.assertIn("aarch64-macos-plain", answers.roles(""))
