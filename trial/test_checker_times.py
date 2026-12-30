# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

import csv
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import checker_times as timers

HEADER = "INFO: From Checking the theorem of //foo/bar:bar.crate:\n"
CHECK = "antt-time-v1 7 check 4 900 21 0 1100 600\n"
PROVE = "rattle-time-v1 bar theorem.prove 2000\n"
COUNTS = "3 12 11 100 10 8 1 88 55 2 14 9 30 18 30 2"
ZERO = " ".join(["0"] * 16)
ROWS = "".join(
    f"antt-parts-v1 7 {kind} {COUNTS if kind == 'declared' else ZERO}\n"
    for kind in ("declared", "holder", "symbol", "aux", "data", "proof", "question")
)
TRIAL = HEADER + CHECK + ROWS + PROVE


def read(raw, baseline=False):
    return timers.read_actions(io.StringIO(raw), baseline)


def cli(raw, *args):
    output = io.StringIO()
    with patch("sys.stdin", io.StringIO(raw)), patch("sys.argv", ["test", "-", *args]):
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            timers.main()
    return list(csv.DictReader(io.StringIO(output.getvalue())))


class TestCheckerTimes(unittest.TestCase):
    def test_aggregate_and_kinds_are_disjoint(self):
        first = HEADER + (CHECK + ROWS) * 2 + PROVE
        action, = read(first)
        row, = action.output(False)
        self.assertEqual(row["checks"], 2)
        self.assertEqual(row["threads"], "4|4")
        self.assertEqual(row["prove_us"], 2000)
        self.assertEqual(row["check_us"], 1800)
        self.assertEqual(row["kernel_worker_us"], 1200)
        self.assertEqual(row["host_other_ns"], 36)
        self.assertEqual(row["exchange_other_ns"], 32)
        split = "decode_ns write_ns host_other_ns finished_load_ns task_ns exchange_other_ns".split()
        self.assertEqual(sum(row[k] for k in split), row["elapsed_ns"])
        kinds = list(action.output(True))
        self.assertEqual(len(kinds), 7)
        self.assertNotIn("prove_us", kinds[0])
        self.assertEqual(sum(k["frame_bytes"] for k in kinds), 176)
        self.assertEqual(kinds[-1]["parts"], 0)

    def test_reused_pid_repeated_action_and_tests(self):
        tests = HEADER.replace(".crate", ".tests") + "rattle-time-v1 bar theorem.tests 50\n"
        other = TRIAL.replace("//foo/", "//other/")
        rows = cli(TRIAL + tests + other + TRIAL, "--fresh", "--target", "//foo/bar:bar.crate")
        self.assertEqual([r["occurrence"] for r in rows], ["1", "2"])
        self.assertEqual([r["parts"] for r in rows], ["3", "3"])
        self.assertNotEqual(rows[0]["line"], rows[1]["line"])
        self.assertEqual(len(cli(TRIAL, "--by-kind")), 7)

    def test_probe_then_test_code(self):
        probe = "rattle-time-v1 bar theorem.tests 50\n"
        rows = cli(HEADER + probe + CHECK + ROWS + PROVE)
        self.assertEqual([r["prove_us"] for r in rows], ["2000"])
        for bad in (probe + "rattle-time-v1 bar theorem.load 7\n", probe + probe, probe + CHECK + ROWS, CHECK + ROWS + probe + PROVE, CHECK + ROWS + PROVE + probe):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read(HEADER + bad)

    def test_legacy_pid_and_typing(self):
        raw = HEADER + CHECK + PROVE.replace(" bar ", " 7 bar ")
        raw += HEADER.replace("theorem", "typing") + CHECK
        rows = cli(raw, "--baseline")
        self.assertEqual([r["prove_us"] for r in rows], ["2000", ""])
        self.assertNotIn("parts", rows[0])
        with self.assertRaises(ValueError):
            read(raw)
        with self.assertRaises(ValueError):
            read(TRIAL, True)

    def test_missing_context_or_mixed_rows(self):
        for raw in [
            CHECK + ROWS + PROVE,
            HEADER + "INFO: From Another action:\n" + CHECK + ROWS + PROVE,
            TRIAL + CHECK + ROWS,
            TRIAL + PROVE,
            TRIAL.replace(PROVE, ""),
            TRIAL.replace(PROVE, PROVE.replace("theorem", "contracts")),
            TRIAL + ROWS,
            TRIAL.replace(ROWS, "antt-parts-v1 7 unavailable\n"),
            TRIAL.replace(ROWS, "antt-parts-v1 7 declared " + COUNTS + "\n"),
            TRIAL.replace(" 7 declared ", " 9 declared "),
            TRIAL.replace(" 7 holder ", " 7 declared "),
            TRIAL.replace(" 7 holder ", "INFO: mixed\n 7 holder "),
        ]:
            with self.subTest(raw=raw[:120]), self.assertRaises(ValueError):
                read(raw)

    def test_bad_counts_and_impossible_timers(self):
        for bad in [
            COUNTS[2:], COUNTS + " 1", COUNTS.replace(" 12 ", " -1 "),
            COUNTS.replace(" 12 ", f" {2**64} "), COUNTS.replace(" 100 ", " 60 "),
            COUNTS.replace(" 18 ", " 91 "), COUNTS.replace(" 1 88 ", " 0 88 "),
            COUNTS[:-1] + "0", "0" + COUNTS[1:],
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read(TRIAL.replace(COUNTS, bad))

    def test_selection_and_freshness_fail_closed(self):
        for raw, flags in [
            (TRIAL.replace("21 0", "21 1"), ["--fresh"]),
            (TRIAL, ["--target", "//foo/bar:bar"]),
            (TRIAL, ["--phase", "logic"]),
            (TRIAL + HEADER + CHECK, []),
            (HEADER + CHECK + PROVE, ["--baseline", "--by-kind"]),
        ]:
            with self.subTest(flags=flags), self.assertRaises(SystemExit):
                cli(raw, *flags)


if __name__ == "__main__":
    unittest.main()
