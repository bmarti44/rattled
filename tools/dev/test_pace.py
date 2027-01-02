"""Which folders a test job can move, and the common readings from which all jobs decide."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from itertools import chain
from pathlib import Path
from unittest import mock

from contexts import inside

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import pace  # noqa: E402
import tests  # noqa: E402


def job(part, relative, end="00:00:20"):
    step = {"name": f"{pace.MARK}{relative}", "conclusion": "success", "completed_at": f"2027-01-01T{end}Z"}
    return {"name": f"test ({part})", "started_at": "2027-01-01T00:00:00Z", "steps": [{"name": "Get the commit"}, step]}


class Readings(unittest.TestCase):
    def test_the_gate_proposes_all_three_machines_or_the_original_shares(self):
        def share(i, model, end="00:00:18"):
            return dict(job(i, model, end), name=f"antt / tests ({i})")

        two = [share(3, "7763"), share(1, "9V74"), job(2, 92)]
        second = share(2, "9V45", "00:00:24")
        with mock.patch.object(pace.earlier, "listing", return_value=[*two, second]) as asked:
            self.assertEqual(pace.gate_offer(123), "9V74 9V45 7763")
            asked.assert_called_once_with("runs/123/attempts/1/jobs?per_page=100", "jobs")
        for extra in (
            [],
            [second, second],
            [dict(second, steps=second["steps"] * 2)],
            [dict(second, status="queued")],
            [dict(second, steps=[dict(second["steps"][-1], conclusion="failure")])],
            [share(2, "unknown")],
        ):
            self.assertEqual(pace.roster(two + extra, 3, gate=True), {})

    def test_a_full_reading_or_another_shares_offer_can_arrive_five_seconds_later(self):
        jobs = [dict(job(i, m), name=f"antt / tests ({i})") for i, m in enumerate(("9V74", "9V45", "7763"), 1)]
        two = [jobs[0], dict(jobs[1], steps=[]), jobs[2]]
        for answers, expected in (([two, [], jobs], "9V74 9V45 7763"), ([two, [], two, [{"id": 42}]], None)):
            with mock.patch.object(pace, "time") as clock, mock.patch.object(pace.earlier, "listing", side_effect=answers) as api:
                clock.monotonic.side_effect = [100, 100]
                self.assertEqual(pace.gate_offer(39), expected)
                clock.sleep.assert_called_once_with(5)
                order = ["jobs", "artifacts", "jobs", "artifacts"]
                self.assertEqual([call.args[1] for call in api.call_args_list], order[: len(answers)])

    def test_the_gate_can_lose_an_offer_but_must_take_the_published_division_before_testing(self):
        gate = (ROOT / ".github/workflows/antt.yml").read_text().split("\n  tests:\n")[1]
        self.assertIn("actions: read", gate)
        caller = (ROOT / ".github/workflows/tests.yml").read_text().split("\n  antt:\n")[1].split("\n\n")[0]
        self.assertIn("actions: read", caller)
        self.assertIn(f"- name: {pace.MARK}${{{{ steps.processor.outputs.model ", gate)
        self.assertLess(gate.index("pace.py gate-host"), gate.index(pace.MARK))
        self.assertLess(gate.index(pace.MARK), gate.index("Get the test programs"))
        offer, upload, take, run = gate.split("Get the test programs")[1].split("      - name:")[1:5]
        for step in (offer, take):
            self.assertIn("GH_TOKEN: ${{ github.token }}", step)
            self.assertNotIn("continue-on-error:", step)
            self.assertNotIn("if:", step)
        self.assertEqual(gate.count("github.token"), 2)
        self.assertIn('echo "deadline=$((EPOCHSECONDS + 90))"', offer)
        self.assertIn('timeout -k 1s 25s python3 -B tools/ci/pace.py gate-offer >> "$GITHUB_OUTPUT"', offer)
        self.assertIn("if: ${{ github.run_attempt == 1 && steps.offer.outputs.publish == 'true' }}", upload)
        self.assertIn("continue-on-error: true", upload)
        self.assertIn("timeout-minutes: 1", upload)
        self.assertIn("uses: actions/upload-artifact@", upload)
        self.assertIn(f"name: {pace.GATE}\n          path: {pace.FILE}\n", upload)
        self.assertIn("overwrite: false", upload)
        self.assertIn("DEADLINE: ${{ steps.offer.outputs.deadline }}", take)
        self.assertIn('timeout -k 1s "${left}s" python3 -B tools/ci/pace.py gate-take >> "$GITHUB_OUTPUT"', take)
        self.assertIn("ANTT_TEST_MACHINES: ${{ steps.division.outputs.machines }}\n", run)

    def test_the_models_in_run_53146121848_and_another(self):
        self.assertEqual(pace.relative("INTEL(R) XEON(R) PLATINUM 8573C, 2999.2 MHz"), 119)
        self.assertEqual(pace.relative("Intel(R) Xeon(R) 6973P-C, 4023.013 MHz"), 92)
        self.assertEqual(pace.relative("AMD EPYC 9V45 96-Core Processor"), 81)
        self.assertEqual(pace.relative("unknown, 7763 MHz"), 100)

    def test_first_attempt_records_the_readings_in_order_of_part(self):
        jobs = [job(2, 127, "00:02:00"), {"name": "another job"}, job(1, 81)]
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "env"
            with (
                inside(directory),
                mock.patch.dict(os.environ, GITHUB_ENV=str(file), GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="1", GITHUB_SHA="c" * 40),
                mock.patch.object(pace.earlier, "listing", return_value=jobs) as asked,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                pace.main("2", "publish")
                asked.assert_called_once_with("runs/123/attempts/1/jobs?per_page=100", "jobs")
                self.assertEqual(json.loads(Path(pace.FILE).read_text())["times"], "81 127")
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
        for text, when, most in ((parts, "env.SHARING", "31m"), (independent, "needs.compiler.outputs.sharing", "30s")):
            step = text.split("- name: Read the processors of the first attempt\n")[1].split("      - name:")[0]
            self.assertIn(f"if: ${{{{ {when} }}}}", step)
            self.assertIn("GH_TOKEN: ${{ github.token }}", step)
            self.assertIn(f'run: timeout {most} python3 tools/ci/pace.py "$PARTS"', step)


class Division(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.costs = Path(self.folder.name) / "folders.json"
        self.needed = {label: {label, f"{label}_test"} for label in tests.COMPILERS}
        names = [f"//p{i:03}" for i in range(400)] + [f"{tests.BESIDE}p{i:03}" for i in range(40)]
        self.folders = {name: [f"{name}:x", f"{name}:y"] for name in [*names, tests.LONELY]}
        self.labels = set(chain(*self.folders.values(), *self.needed.values(), tests.LONG, [tests.NAMES]))
        self.costs.write_text(json.dumps(dict.fromkeys(names, 100) | {"//p100": 1800, tests.VARIANTS: 1000}))
        self.speeds = " ".join(["100"] * 11 + ["81"] * 3 + ["127"] * 3)

    def divide(self, speeds, sharing=True):
        with mock.patch.dict(os.environ, PART_TIMES=speeds), mock.patch.object(tests, "COSTS", self.costs):
            return tests.groups(self.labels, self.needed, 17, sharing)

    def test_whole_folders_move_without_changing_tests_or_parts_with_special_work(self):
        static = self.divide("")
        new = self.divide(self.speeds)
        self.assertNotEqual(static, new)
        self.assertEqual(Counter(chain(*new)), Counter(self.labels) + Counter({tests.VARIANTS: 3}))
        for folder in self.folders.values():
            self.assertEqual(sum(set(folder) <= set(group) for group in new), 1)
        for p in tests.VARIANTS_PARTS:
            self.assertEqual(new[p - 1], static[p - 1])
        for p, group in enumerate(static):
            fixed = self.labels - set(chain(*self.folders.values())) | set(self.folders[tests.LONELY])
            self.assertEqual(fixed.intersection(new[p]), fixed.intersection(group))
        self.assertGreater(sum(map(len, new[11:14])), sum(map(len, new[14:])))
        self.assertEqual(self.divide("100 " * 17), static)
        self.assertEqual(self.divide(self.speeds, False), self.divide("", False))

    def test_only_two_early_machines_can_redistribute_their_work(self):
        static = self.divide("")
        new = self.divide("0 " * 15 + "81 127")
        self.assertEqual(new[:15], static[:15])
        self.assertGreater(len(new[15]), len(static[15]))
        self.assertEqual(Counter(chain(*new)), Counter(chain(*static)))
        self.assertEqual(self.divide("0 0 0 81 0 0 127 " + "0 " * 10), static)

    def test_compiler_and_tool_folders_go_first_to_the_same_machines(self):
        self.labels.update({"//compiler/extra:a", "//tools/extra:b"})
        new = self.divide(self.speeds)
        self.assertIn("//compiler/extra:a", new[0])
        self.assertIn("//tools/extra:b", new[0])

    def test_every_folder_stays_put_on_a_full_restart_even_when_nobody_takes_a_proof(self):
        chosen = self.divide(self.speeds)
        self.assertNotEqual(chosen, self.divide("", sharing=False))
        with mock.patch.dict(os.environ, RESTORED_DIVISION=self.speeds):
            self.assertEqual(chosen, self.divide("", sharing=False))
            self.assertEqual(chosen, self.divide(" ".join(["81"] * 17), sharing=False))

    def test_the_query_for_shared_proofs_and_the_independent_list_agree_on_every_part(self):
        chosen = self.divide(self.speeds)
        rules = dict.fromkeys(sorted(self.labels))
        with (
            mock.patch.dict(os.environ, PART_TIMES=self.speeds),
            mock.patch.multiple(tests, COSTS=self.costs, all_targets=lambda _: rules, users=lambda _: self.needed),
            mock.patch.object(tests, "hoped", return_value="BUILT"),
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(Path, "write_text") as write,
        ):
            tests.planned("17", tests.SHARING)
            self.assertEqual(json.loads(write.call_args.args[0])["parts"], chosen)
            for p, labels in enumerate(chosen, 1):
                self.assertEqual(tests.labels_of(p, 17), labels)
