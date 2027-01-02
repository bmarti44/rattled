"""The first job list can change after the choice. The division and the independent count cannot."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from contexts import enter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import pace  # noqa: E402
import tests  # noqa: E402


class Saved(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        enter(self, contextlib.redirect_stdout(io.StringIO()))
        self.clock = enter(self, mock.patch.object(pace, "time"))
        enter(self, mock.patch.dict(os.environ, GITHUB_RUN_ID="39", GITHUB_RUN_ATTEMPT="1", GITHUB_ENV="env", GITHUB_SHA="a" * 40))
        jobs = []
        for p, rate in enumerate((0, 81, 127), 1):
            name = f"{pace.MARK}{rate}"
            step = {"name": name, "completed_at": "2027-01-01T10:00:09Z", "conclusion": "success"}
            jobs.append({"name": f"test ({p})", "started_at": "2027-01-01T10:00:00Z", "steps": [step] if rate else []})
        self.jobs = jobs
        self.api = enter(self, mock.patch.object(pace.earlier, "listing", return_value=jobs))
        pace.main("3", "publish")
        self.assertEqual(Path("env").read_text(), "PART_TIMES=0 81 127\n")
        self.api.assert_called_once_with("runs/39/attempts/1/jobs?per_page=100", "jobs")
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.write(pace.FILE)
        self.zip = enter(self, mock.patch.object(pace.earlier, "get", return_value=data.getvalue()))
        self.item = {
            "name": pace.PLAN,
            "id": 42,
            "workflow_run": {"id": 39},
            "expired": False,
            "size_in_bytes": len(data.getvalue()),
            "digest": "sha256:" + hashlib.sha256(data.getvalue()).hexdigest(),
        }
        self.api.return_value = [self.item]
        Path(pace.FILE).unlink()
        self.api.reset_mock()

    def test_late_answers_and_different_views_cannot_reassign_a_part_or_the_list(self):
        self.jobs[0]["steps"] = self.jobs[1]["steps"]
        self.jobs[1]["steps"] = self.jobs[2]["steps"]
        self.assertNotEqual(pace.roster(self.jobs, 3), {2: 81, 3: 127})
        for attempt, role in (("1", "use"), ("2", "use"), ("3", "publish")):
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT=attempt):
                Path("env").unlink()
                pace.main("3", role)
                self.api.assert_called_once_with("runs/39/artifacts?name=test-division&per_page=100", "artifacts")
                self.api.reset_mock()
                self.assertEqual(Path("env").read_text(), "PART_TIMES=0 81 127\n")
                self.assertFalse(Path(pace.FILE).exists())

    def test_delayed_artifact_on_retry_still_uses_the_frozen_values(self):
        self.api.side_effect = [[], [], [self.item]]
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            pace.main("3", "use")
        self.assertEqual(self.clock.sleep.call_args_list, [mock.call(1), mock.call(2)])
        self.assertEqual(self.api.call_args_list, [mock.call("runs/39/artifacts?name=test-division&per_page=100", "artifacts")] * 3)
        self.assertEqual(Path("env").read_text().splitlines(), ["PART_TIMES=0 81 127"] * 2)

    def test_a_part_waits_if_the_job_that_saves_the_division_came_late(self):
        refused = subprocess.CalledProcessError(1, "gh")
        self.api.side_effect = [[]] * 12 + [refused, [], [self.item]]
        pace.main("3", "use")
        self.assertEqual(self.clock.sleep.call_args_list, [mock.call(wait) for wait in (1, 2, 4, *[60] * 11)])
        self.assertEqual(Path("env").read_text().splitlines(), ["PART_TIMES=0 81 127"] * 2)
        # By then the job is lost. A retry has nothing to wait for.
        for attempt, least, most in (("1", 1500, 1800), ("2", 0, 10)):
            self.api.side_effect = None
            self.api.return_value = []
            self.clock.sleep.reset_mock()
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT=attempt), self.assertRaisesRegex(ValueError, "start a new run"):
                pace.main("3", "use")
            waited = sum(call.args[0] for call in self.clock.sleep.call_args_list)
            self.assertTrue(least < waited < most, waited)

    def test_a_missing_job_list_in_attempt_one_freezes_the_original_placement(self):
        def hangs(*_):
            time.sleep(3)
            self.fail("nobody ended the wait")

        for answer in (ValueError("incomplete job list"), subprocess.CalledProcessError(1, "gh"), hangs):
            self.api.side_effect = answer
            with mock.patch.object(pace, "ANSWERS", 0.1, create=True):
                pace.main("3", "publish")
            self.assertEqual(json.loads(Path(pace.FILE).read_text())["times"], "0 0 0")
            self.api.assert_called_once_with("runs/39/attempts/1/jobs?per_page=100", "jobs")
            self.api.reset_mock()
            Path(pace.FILE).unlink()

    def test_no_substitute_if_the_artifact_is_late_gone_ambiguous_or_damaged(self):
        os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        for items in ([], [self.item] * 2, [self.item | {"expired": True}], [self.item | {"workflow_run": {"id": 1}}]):
            self.api.return_value = items
            with self.assertRaises(ValueError):
                pace.main("3", "use")
        self.api.return_value = [self.item]
        with mock.patch.dict(os.environ, GITHUB_SHA="b" * 40), self.assertRaisesRegex(ValueError, "another run"):
            pace.main("3", "use")
        self.zip.return_value = b"changed"
        with self.assertRaisesRegex(ValueError, "digest"):
            pace.main("3", "use")
        with mock.patch.dict(os.environ, REQUIRE_DIVISION="yes", PART_TIMES=""), self.assertRaises(ValueError):
            pace.times(3)

    def test_all_keep_the_first_division_if_attempt_one_ended_before_it_saved_one(self):
        kept = {"name": pace.KEEP, "status": "completed", "conclusion": "success"}
        # So GitHub lists the steps of a job that lost its machine, as in run 53167619358.
        lost = {
            "name": "macos-std",
            "status": "completed",
            "conclusion": "failure",
            "steps": [kept | {"status": "pending", "conclusion": None}],
        }
        never_began = lost | {"conclusion": "skipped", "steps": []}
        calls = [("1", "use"), ("2", "use"), ("2", "publish"), ("3", "use"), ("2", "restore")]

        def answer(jobs, *found):
            left = list(found)
            self.api.side_effect = lambda _, field: jobs if field == "jobs" else left.pop(0) if left else []

        for attempt, role in calls:
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT=attempt, GITHUB_OUTPUT="out"):
                for job in (lost, never_began):
                    with self.subTest(attempt=attempt, role=role, job=job["conclusion"]):
                        answer([*self.jobs, job])
                        Path("env").write_text("")
                        pace.main("3", role)
                        # Nobody shares after a full restart, so that has the usual division of such a run.
                        self.assertEqual(Path("env").read_text(), "" if role == "restore" else "PART_TIMES=0 0 0\n")
                        self.assertFalse(Path("out").exists() or Path(pace.FILE).exists())
                doubt = {
                    "still running": [lost | {"status": "in_progress", "conclusion": None}],
                    "saved and lost": [lost | {"steps": [kept]}],
                    "passed": [lost | {"conclusion": "success", "steps": []}],
                    "not listed": self.jobs,
                    "listed twice": [lost, lost],
                }
                for name, jobs in doubt.items():
                    with self.subTest(name, attempt=attempt, role=role):
                        answer(jobs)
                        with self.assertRaisesRegex(ValueError, "start a new run"):
                            pace.main("3", role)
        # It was saved at the last moment, and GitHub lists it only now.
        answer([lost], [], [], [], [], [self.item])
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            pace.main("3", "use")
        self.assertEqual(Path("env").read_text(), "PART_TIMES=0 81 127\n")
        keeper = (
            (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").split("\n  macos-std:\n")[1].split("\n  arm64:\n")[0]
        )
        self.assertEqual(keeper.count(f"      - name: {pace.KEEP}\n"), 1)

    def test_only_attempt_one_can_publish(self):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("name: test-division\n"), 1)
        publishing = text.split("- name: Keep the division for all parts and retries")[1].split("      - name:")[0]
        self.assertIn("github.run_attempt == 1", publishing)
        self.assertNotIn("overwrite", publishing)
        self.assertIn('pace.py "$PARTS" use', text.split("\n  test:\n")[1].split("\n  antt:\n")[0])
        self.assertIn('pace.py "$PARTS" publish', text.split("\n  macos-std:\n")[1])
        self.assertIn("REQUIRE_DIVISION: ${{ needs.compiler.outputs.sharing }}", text)

    def test_restarting_the_compiler_restores_the_layout_without_restoring_proofs(self):
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2", GITHUB_OUTPUT="out"):
            pace.main("3", "restore")
            self.assertEqual(Path("out").read_text(), "times=0 81 127\n")
            self.api.return_value = []
            with self.assertRaises(ValueError):
                pace.main("3", "restore")
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        self.assertEqual(workflow.count("RESTORED_DIVISION: ${{ needs.compiler.outputs.restored }}"), 2)
        self.assertIn("restored: ${{ steps.restore.outputs.times }}", workflow)
        self.assertIn("SHARING: ${{ needs.compiler.outputs.sharing }}", workflow)

    def test_an_initially_fixed_division_has_a_positive_record(self):
        pace.main("3", "fixed")
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.write(pace.FILE)
        self.zip.return_value = data.getvalue()
        self.item.update(size_in_bytes=len(data.getvalue()), digest="sha256:" + hashlib.sha256(data.getvalue()).hexdigest())
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2", GITHUB_OUTPUT="out"):
            pace.main("3", "restore")
            self.assertFalse(Path("out").exists())
            with self.assertRaises(ValueError):
                pace.main("3", "use")


class Count(unittest.TestCase):
    def test_coverage_against_an_independent_query(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            plan = Path(tmp, "list")
            parts = [["//a:a"], ["//b:b"]]
            labels = {"//a:a": "BUILT", "//b:b": "BUILT"}
            files = [Path(tmp, f"results-{p}-of-2.json") for p in (1, 2)]
            self.assertEqual(len(files), len(labels))
            for file, label in zip(files, labels):
                file.write_text(json.dumps({label: {"status": "BUILT"}}))
            for groups, targets, good in (
                (parts, labels, True),
                (parts, {**labels, "//c:c": "BUILT"}, False),
                (parts, {**labels, "//a:a": "PASSED"}, False),
                ([[*labels], parts[1]], labels, False),
                (parts[::-1], labels, False),
                (parts, labels, True),
            ):
                plan.write_text(json.dumps({"parts": groups, "targets": targets}))
                self.assertEqual(tests.counted(tmp, plan) == 0, good)
            good = plan.read_text()
            plan.write_text(good.replace('"//a:a": "BUILT"', '"//a:a": "PASSED", "//a:a": "BUILT"'))
            with self.assertRaisesRegex(ValueError, "repeated name"):
                tests.counted(tmp, plan)
            plan.write_text(good)
            files[0].write_text('{"//a:a": {"status":"BUILT"}, "//a:a": {"status":"BUILT"}}')
            with self.assertRaisesRegex(ValueError, "repeated name"):
                tests.counted(tmp, plan)
