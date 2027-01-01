"""Which folders a test job can move, and the common readings from which all jobs decide."""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import pace  # noqa: E402


def job(part, relative, end="00:00:20"):
    step = {"name": f"{pace.MARK}{relative}", "conclusion": "success", "completed_at": f"2027-01-01T{end}Z"}
    return {"name": f"test ({part})", "started_at": "2027-01-01T00:00:00Z", "steps": [{"name": "Get the commit"}, step]}


class Readings(unittest.TestCase):
    def test_the_models_in_run_53146121848_and_another(self):
        self.assertEqual(pace.relative("INTEL(R) XEON(R) PLATINUM 8573C, 2999.2 MHz"), 119)
        self.assertEqual(pace.relative("Intel(R) Xeon(R) 6973P-C, 4023.013 MHz"), 92)
        self.assertEqual(pace.relative("AMD EPYC 9V45 96-Core Processor"), 81)
        self.assertEqual(pace.relative("unknown, 7763 MHz"), 100)

    def test_every_attempt_recomputes_from_the_same_readings_in_order_of_part(self):
        jobs = [job(2, 127, "00:02:00"), {"name": "another job"}, job(1, 81)]
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "env"
            with (
                mock.patch.dict(os.environ, GITHUB_ENV=str(file), GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="3"),
                mock.patch.object(pace.earlier, "listing", return_value=jobs) as asked,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                pace.main("2")
                asked.assert_called_once_with("runs/123/attempts/1/jobs?per_page=100", "jobs")
                self.assertEqual(file.read_text(), "PART_TIMES=81 127\n")
                self.assertEqual(pace.roster(reversed(jobs), 2), {1: 81, 2: 127})

    def test_incomplete_ambiguous_or_staggered_readings_keep_the_old_division(self):
        unknown = job(1, 0)
        repeated = job(1, 81)
        repeated["steps"] += job(1, 127)["steps"]
        failed = job(1, 81)
        failed["steps"][-1]["conclusion"] = "failure"
        queued = {"name": "test (1)", "steps": None}
        for extra in ([], [job(2, 81)], [job(1, 81, "00:02:01")], [unknown], [repeated], [failed], [queued], [job(1, 81)] * 2):
            self.assertEqual(pace.roster([job(2, 92), *extra], 2), {})
        for text in ("", "81", "81 100 -1", "81 99", "81 nonsense"):
            with mock.patch.dict(os.environ, PART_TIMES=text):
                self.assertEqual(pace.times(2), {})

    def test_a_job_still_in_the_queue_cannot_change_the_plan_later(self):
        early = [job(3, 127), job(1, 81)]
        queued = {"name": "test (2)", "status": "queued", "steps": None}
        for other in (queued, job(2, 92, "00:02:01")):
            self.assertEqual(pace.roster([*early, other], 3), {1: 81, 3: 127})
        with mock.patch.dict(os.environ, PART_TIMES="81 0 127"):
            self.assertEqual(pace.times(3), {1: 81, 3: 127})

    def test_only_the_reading_steps_need_access_to_the_job_list(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        parts = workflow.split("\n  test:\n")[1].split("\n  antt:\n")[0]
        independent = workflow.split("\n  macos-std:\n")[1].split("\n  arm64:\n")[0]
        self.assertIn(f"- name: {pace.MARK}${{{{ steps.processor.outputs.time ", parts)
        self.assertLess(parts.index("pace.py host"), parts.index("shares.py prove"))
        self.assertLess(parts.index("shares.py give"), parts.index('pace.py "$PARTS"'))
        self.assertLess(parts.index('pace.py "$PARTS"'), parts.index("shares.py take"))
        self.assertLess(independent.index("kept_antt.py compare"), independent.index('pace.py "$PARTS"'))
        self.assertLess(independent.index('pace.py "$PARTS"'), independent.index("tests.py list"))
        for text, when in ((parts, "env.SHARING"), (independent, "needs.compiler.outputs.sharing")):
            step = text.split("- name: Read the processors of the first attempt\n")[1].split("      - name:")[0]
            self.assertIn(f"if: ${{{{ {when} }}}}", step)
            self.assertIn("GH_TOKEN: ${{ github.token }}", step)
            self.assertIn('run: timeout 15s python3 tools/ci/pace.py "$PARTS"', step)
