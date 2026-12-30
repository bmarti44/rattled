# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The records passed from the two processors to the reference model."""

import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "rattle/targets/cpu/arm64/model/tests"
sys.path.insert(0, str(HERE))
import sail_cases as sail  # noqa: E402


class Instructions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "cases.txt"
        self.addCleanup(random.setstate, random.getstate())

    def test_each_kind_is_integer_data_processing(self):
        with mock.patch.object(sail, "PER_KIND", 2):
            rows = []
            for name in sail.KINDS:
                for case in sail.cases.make(name, 2, [name], sail.compare.USABLE):
                    word = case["word"]
                    rows.append(f"{name} {word:x} " + " ".join(["0"] * 67))
            self.path.write_text("\n".join(rows))
            self.assertEqual(len(sail.records(self.path)), 2 * len(sail.KINDS))
            for wrong in [
                ["", *rows[1:]],
                ["sum badinput", *rows[1:]],
                rows[:-1],
                [rows[0], *rows],
                [rows[0] + " f", *rows[1:]],
                [rows[0].replace("logic", "other"), *rows[1:]],
            ]:
                self.path.write_text("\n".join(wrong))
                with self.assertRaises(sail.compare.Broken):
                    sail.records(self.path)

    def test_failure_keeps_the_cases_for_compare_again(self):
        wrong = [{"word": 7, "seed": "sample"}, {"word": 11, "seed": "sample"}]
        with (
            mock.patch.object(sail, "PER_KIND", 2),
            mock.patch.object(sail, "KINDS", ["sum"]),
            mock.patch.object(sail, "Recorder") as recorder,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            recorder.return_value.compare.return_value = ([], wrong)
            with self.assertRaisesRegex(sail.compare.Broken, "sample"):
                sail.record("antt", self.path, "sample")
        self.assertEqual(json.loads(self.path.with_name("differ.json").read_text()), wrong)

    def test_the_processor_record_uses_the_actual_input_and_result(self):
        before = ["1000", "2000", "30f0", *(f"{i:x}" for i in range(31))]
        after = ["9", "30f0", *(f"{i + 2:x}" for i in range(31))]
        end = [*before, "trap", "1004", *after, *(["0"] * 32), "0", "0"]
        case = {"line": "ab010002 c Df0", "kind": "sum", "word": 0xAB010002}
        for mac in [False, True]:
            with mock.patch.object(sail.compare, "IS_MAC", mac):
                fields = sail.line(case, end).split()
                self.assertEqual(fields[:5], ["sum", "ab010002", "1000", "c", "30f0"])
                self.assertEqual(fields[5:36], before[3:])
                expected = after.copy()
                if mac:
                    expected[20] = "12"
                self.assertEqual(fields[36:], expected)
        end[34] = "ill"
        with self.assertRaises(sail.compare.Broken):
            sail.line(case, end)

    def test_missing_words_and_wrong_results_stop_the_comparison(self):
        initial = " ".join(["e", "2000", *(f"{i:x}" for i in range(31))])
        answer = " ".join(["4", "2000", *(f"{i:x}" for i in range(31))])
        self.path.write_text(f"sum ab010002 1000 {initial} {answer}\n")
        with (
            mock.patch.object(sail, "PER_KIND", 1),
            mock.patch.object(sail, "KINDS", ["sum"]),
            mock.patch.object(sail.subprocess, "run") as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.return_value.stdout = answer
            sail.check("model", self.path)
            self.assertEqual(run.call_args.kwargs["input"], f"ab010002 1000 {initial}\n")
            for wrong in ("", answer + "\n" + answer, answer.rsplit(" ", 1)[0]):
                run.return_value.stdout = wrong
                with self.assertRaises(sail.compare.Broken):
                    sail.check("model", self.path)
            for offset, field in [(0, "NZCV"), (1, "SP"), (2, "X0"), (32, "X30")]:
                fields = answer.split()
                fields[offset] = "b"
                run.return_value.stdout = " ".join(fields)
                with self.assertRaisesRegex(SystemExit, field + " is b"):
                    sail.check("model", self.path)
