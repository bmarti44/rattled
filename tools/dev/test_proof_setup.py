# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only elapsed time outside one check contributes to the theorem detail."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import proof_setup

HEADER = "INFO: From Checking the theorem of //library/core:core:"
BEGIN = "rattle-time-v1 core theorem.inputs 0"
CHECK = "antt-time-v1 42 check 4 7000000 123 0 9000000 9500000"
DETAIL = "proof-setup-v1 42 " + " ".join(f"{name}=100000" for name in proof_setup.STEPS)
PROVE = "rattle-time-v1 core theorem.prove 10000000"
END = "rattle-time-v1 core theorem.finish 3000000"
BLOCK = [HEADER, BEGIN, CHECK, DETAIL, PROVE, END]


class Setup(unittest.TestCase):
    def test_disjoint_detail_ignores_workers_and_finish(self):
        lines = [*BLOCK[:3], "antt-time-v1 42 module 2 0 1000000 6000000 m -", *BLOCK[3:]]
        out, bad = proof_setup.report("job 2026-12-01T00:00:00Z " + line for line in lines)
        self.assertEqual(bad, 0)
        self.assertEqual(out[0], "core  prove 10.000  AnTT 7.000  outside 3.000")
        self.assertIn("generate 0.100", out[1])
        self.assertTrue(out[1].endswith("other 1.800"))

    def test_old_log_and_recycled_pid(self):
        unrelated = ["INFO: From Checking the typing of //library/std:std:", CHECK]
        tests = [HEADER, "rattle-time-v1 core theorem.tests 30"]
        out, bad = proof_setup.report([*tests, HEADER, BEGIN, CHECK, PROVE, END, *unrelated, *BLOCK])
        self.assertEqual(bad, 0)
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0], out[1])

    def test_rejects_overlap_truncation_and_ambiguity(self):
        for lines in (
            BLOCK[:-1],
            [HEADER, BEGIN, PROVE, END],
            [HEADER, BEGIN, CHECK, CHECK, PROVE, END],
            [HEADER, BEGIN, CHECK, DETAIL, DETAIL, PROVE, END],
            [HEADER, BEGIN, CHECK, DETAIL.replace("42", "43"), PROVE, END],
            [HEADER, BEGIN, CHECK, DETAIL.replace("hash=", "copy="), PROVE, END],
            [HEADER, BEGIN, CHECK, DETAIL.replace("100000", "1000000"), PROVE, END],
            [HEADER, BEGIN, CHECK, PROVE.replace("core", "std"), END],
            [HEADER, BEGIN, CHECK, PROVE.replace("10000000", "-1"), END],
            [HEADER, BEGIN, CHECK, "INFO: From Checking the typing of //library/std:std:", PROVE, END],
        ):
            with self.subTest(lines=lines):
                self.assertEqual(proof_setup.report(lines), ([], 1))
