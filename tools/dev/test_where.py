# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Whole-run costs, with partial records as well as complete ones."""

import gzip
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import costs
import sample_report
import samples


class ScheduleTest(unittest.TestCase):
    def test_sampling_is_opt_in_and_the_independent_builds_get_no_extra_access(self):
        workflows = Path(__file__).resolve().parents[2] / ".github/workflows"
        tests = (workflows / "tests.yml").read_text()
        gate = (workflows / "antt.yml").read_text()
        for text in (tests, gate):
            self.assertRegex(text, r"sample_machine:\n +description: [^\n]+\n +type: boolean\n +default: false\n")
            self.assertIn("inputs.sample_machine && !inputs.machine && github.event_name == 'workflow_dispatch'", text)
            self.assertIn("github.ref == 'refs/heads/trial/where'", text)
            for line in text.split("tools/ci/perf-window")[:-1]:
                self.assertTrue(
                    line.endswith(
                        ("if: ${{ env.SAMPLE_MACHINE == 'true' }}\n        run: ", 'if [ "$SAMPLE_MACHINE" = true ]; then ')
                    )
                )
        self.assertIn("sample_machine: ${{ inputs.sample_machine }}", tests)
        self.assertNotIn("perf-window", tests.split("\n  same-compiler:\n")[1].split("\n  test:\n")[0])
        mac = tests.split("\n  macos-std:\n")[1].split("\n  arm64:\n")[0]
        self.assertLess(mac.index("tools/ci/kept_antt.py compare"), mac.index("perf-window"))

    def test_the_limit_is_restored_even_when_the_recorder_fails(self):
        # Run with a private file in place of the setting. No privileged command is present in the script under test.
        text = Path(samples.__file__).with_name("perf-window").read_text()
        script = text.replace("sudo -n /usr/sbin/sysctl --quiet --write", "write_limit")
        script = script.replace("setting=/proc/sys/kernel/perf_event_paranoid", "setting=limit").replace("$EUID", "1001")
        self.assertNotIn("sudo", script)
        stubs = """
        write_limit() {
            echo "${1#*=}" > limit
            echo "$1" >> seen
            if [[ $1 == *=4 && $MODE == restore ]]; then return 1; fi
        }
        python3() {
            [[ $(< limit) == 0 ]] || return 1
            echo "$*" >> seen
            [[ $MODE != start ]] || return 1
            touch processor-samples/opened
        }
        """
        env = {
            "SAMPLE_MACHINE": "true",
            "RUNNER_ENVIRONMENT": "github-hosted",
            "RUNNER_OS": "Linux",
            "GITHUB_REPOSITORY": "bmarti44/rattled",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF": "refs/heads/trial/where",
            "RUNNER_TEMP": ".",
        }
        for mode, code, change in (
            ("ok", 0, {}),
            ("start", 0, {}),
            ("restore", 1, {}),
            ("main", 1, {"GITHUB_REF": "refs/heads/main"}),
            ("off", 1, {"SAMPLE_MACHINE": "false"}),
            ("other", 1, {"RUNNER_ENVIRONMENT": "self-hosted"}),
        ):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                Path(d, "limit").write_text("4\n")
                Path(d, "processor-samples").mkdir()
                done = subprocess.run(
                    ["bash", "-c", stubs + script, "trial", "tools/ci/samples.py", "start"],
                    cwd=d,
                    env=env | change | {"MODE": mode},
                    capture_output=True,
                )
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertEqual(Path(d, "limit").read_text(), "4\n")
                if change:
                    self.assertFalse(Path(d, "seen").exists())
                else:
                    self.assertEqual(
                        Path(d, "seen").read_text().splitlines(),
                        ["kernel.perf_event_paranoid=0", "-B tools/ci/samples.py start", "kernel.perf_event_paranoid=4"],
                    )

    def test_the_job_writing_the_page_can_name_its_steps_before_it_finishes(self):
        timing = {"started_at": "2027-01-01T00:00:00Z", "completed_at": "2027-01-01T00:00:30Z"}
        jobs = [
            {**timing, "name": "compiler", "steps": [], "conclusion": "success"},
            {
                "name": "all tests",
                "started_at": timing["started_at"],
                "completed_at": None,
                "conclusion": None,
                "steps": [{**timing, "name": "Test the rest"}, {"name": "Report", "completed_at": None}],
            },
        ]
        collecting = {}
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "jobs"
            file.write_text("\n".join(map(json.dumps, jobs)))
            done = costs.of_github(file, [], {}, collecting)
        self.assertEqual(list(done), ["compiler"])
        self.assertEqual(collecting["all tests"][2], [("Test the rest", *done["compiler"][:2])])

    def test_every_hosted_job_of_a_full_run_keeps_samples(self):
        workflows = Path(__file__).resolve().parents[2] / ".github/workflows"
        for workflow, expected in (
            ("tests", {"compiler", "compile-antt", "same-compiler", "test", "model", "macos-std", "arm64", "all-tests"}),
            ("antt", {"needed", "checks", "programs", "tests"}),
        ):
            text = (workflows / f"{workflow}.yml").read_text()
            jobs = dict(re.findall(r"(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:|\Z)", text.partition("\njobs:\n")[2]))
            self.assertEqual({job for job, body in jobs.items() if "samples.py" in body}, expected)
            for job in expected:
                body = jobs[job]
                self.assertEqual(body.count("samples.py start"), 1, job)
                self.assertEqual(body.count("samples.py stop"), 1, job)
                before, after = body.split("samples.py stop")
                self.assertLess(before.index("checkout@"), before.index("samples.py start"))
                self.assertRegex(after, r"(?s)upload-artifact@.*costs-(?:samples[^\n]*|\*)\.json\.gz")
                if job == "test":
                    self.assertIn("costs-samples-${{ matrix.part }}.json.gz", after)
                if job == "same-compiler":
                    self.assertIn("Made again, the compiler has the same bytes", before)
        self.assertIn("samples.py", (workflows.parents[1] / "tools/ci/antt-gate").read_text())

    def test_chain_does_not_charge_one_job_for_the_queue_of_another(self):
        jobs = {
            "all tests": (150, 155, []),
            "test (11)": (110, 148, []),
            "test (2)": (25, 80, []),
            "compiler": (0, 22, []),
            "compile-antt": (0, 21, []),
            "antt / needed": (1, 3, []),
            "antt / programs": (4, 23, []),
            "antt / checks (1)": (4, 24, []),
            "antt / tests (1)": (25, 88, []),
        }
        plan = costs.schedule(jobs, {"test (11)": 30})
        self.assertEqual(plan["chain"], ["antt / needed", "antt / checks (1)", "antt / tests (1)", "all tests"])
        self.assertEqual(plan["seconds"], 90)
        self.assertEqual(plan["waits"]["test (11)"], {"dependencies": 22, "gap": 88, "queued": 80})
        self.assertEqual(plan["waits"]["all tests"]["gap"], 2)
        self.assertEqual(costs.schedule({}, {}), {})
        del jobs["all tests"], jobs["antt / tests (1)"]
        self.assertEqual(costs.schedule(jobs, {})["chain"], ["compiler", "test (2)"])

    def test_repeats_have_the_same_kind_and_target(self):
        def command(n, seconds):
            it = costs.Command("step", 0, 1, 4, 3)
            it.items = [("src/file", "RattleContracts", n, seconds), ("file", "TestRunner", 10, 100), ("rustc", "Rustc", 9, 20)]
            return [it]

        jobs = {
            "test (1)": command(2, 10),
            "test (2)": command(1, 20),
            "arm64 (aarch64-linux, plain loads)": command(1, 20),
            "arm64 (aarch64-linux, ordered loads)": command(1, 20),
            "arm64 (aarch64-macos, plain loads)": command(1, 20),
            "macos-std": command(1, 20),
        }
        [row] = costs.repeated(jobs)
        self.assertEqual((row["target"], row["made"]), ("x86", 3))
        self.assertAlmostEqual(row["extra"], 20)


class SampleTest(unittest.TestCase):
    def test_the_first_sample_confirms_open_counters_even_on_an_idle_processor(self):
        mark = mock.Mock()
        recorder = samples.Recorder(mark)
        recorder.reader = mock.Mock(stdout=["idle 0 8.100: 001 [unknown]", "rattle 7 8.200: 002 compile"])
        recorder.read()
        mark.touch.assert_called_once_with()
        self.assertEqual(sum(recorder.rows.values()), 1)

    def test_only_the_right_lifetime_gets_a_sample(self):
        command = costs.Command("prove", 500, 20, 4, 6)
        command.intervals = [
            [10, 98, 115, "RattleContracts", "a.contracts", "rattle"],
            [10, 113, 125, "TestRunner", "//tests:variants_test", "bash"],
        ]
        github = (500, 540, [("Prove", 500, 520), ("Keep the results", 520, 540)])
        data = {
            "epoch": 400,
            "symbols": ["", "[unknown]", "antt_judge::make", "memcpy", "antt_elab::work"],
            "rows": [[110, 10, "worker", 2, 4, 1], [114, 10, "worker", 3, 4, 2], [121, 10, "node", 1, 0, 1]],
        }
        self.assertEqual(
            list(sample_report.joined(data, [command], github)),
            [
                (("Prove", "RattleContracts", "a.contracts", "rattle", "kernel", "antt_judge::make"), 1),
                (("Prove", "TestRunner", "//tests:variants_test", "bash", "elaboration", "memcpy"), 2),
                (("Keep the results", "outside ledger", "", "node", "upload step", "[unknown]"), 1),
            ],
        )

    def test_one_leaf_per_sample_across_jobs_and_unseen_seconds_remain_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = {
                "version": 1,
                "epoch": 400,
                "rate": 2,
                "status": "perf",
                "seconds": 10,
                "processors": 4,
                "looks": 200,
                "dropped": 0,
                "counts": {"pgfault": 5, "memory_some": 2.5},
                "waits": {"futex": 3},
                "cpu": 0.1,
                "series": [[100, 30, 7, 2, 1, 4]],
                "symbols": ["", "[unknown]", *(f"function{i}" for i in range(41))],
                "rows": [[100, 10, "rattle", i, 2, 1] for i in range(2, 43)],
            }
            for name in ("part-1", "part-2"):
                (root / name).mkdir()
                (root / name / "costs-samples.json.gz").write_bytes(gzip.compress(json.dumps(data).encode()))
            (root / "part-1" / "costs-samples-damaged.json.gz").write_bytes(b"bad")
            report, lines = costs.report(root)
            stale = root / "old"
            stale.write_bytes(gzip.compress(json.dumps({**data, "began": 1}).encode()))
            with self.assertRaisesRegex(ValueError, "earlier attempt"):
                sample_report.profile(stale, [], (800, 900, []))
        found = report["samples"]
        self.assertEqual(set(found["jobs"]), {"test (1)", "test (2)"})
        self.assertEqual(found["functions"]["function0"], 1)
        self.assertEqual(found["phases"]["unknown"], 19)
        self.assertEqual(sum(found["phases"].values()), 60)
        self.assertEqual(found["counts"]["pgfault"], 10)
        self.assertEqual(len([line for line in lines if line.startswith("| `function")]), 40)
        self.assertIn("samples-damaged", report["problems"][0])

    def test_calculated_phase_table_keeps_test_subprocesses_with_the_test(self):
        rows = [
            ["Test", "TestRunner", "//tests/programs:variants_test", "rattle", "kernel", "a", 30],
            ["Test", "RattleVerdict", "a.verdict", "rattle", "elaboration", "b", 60],
            ["Test", "GitHub's agent", "", "Runner.Worker", "unknown", "[unknown]", 90],
        ]
        lines = sample_report.inside({"test (5)": {"rows": rows}})
        self.assertIn("| `//tests/programs:variants_test` | 0.5 | kernel 0.5 |", lines)
        self.assertIn("| `RattleVerdict` | 1.0 | elaboration 1.0 |", lines)
        self.assertIn("| `GitHub runner` | 1.5 | unknown 1.5 |", lines)

    def test_phases_prefer_the_leaf_to_the_caller(self):
        for name, expected in (
            ("sha256_update", "hashing inputs"),
            ("driver::imports::read", "loading interfaces"),
            ("proof_terms::gen", "making proofs"),
            ("antt_refiner::apply", "elaboration"),
            ("antt_tactics::rewrite", "tactics"),
            ("antt_judge::go", "kernel"),
            ("writev", "writing"),
            ("__x64_sys_read", "system calls"),
            ("do_user_addr_fault", "page faults"),
            ("futex_wait", "locks"),
            ("malloc", "allocator"),
            ("copy_process", "process starts"),
            ("lld::link", "linking"),
            ("deflate", "compression"),
        ):
            self.assertEqual(sample_report.phase(name, "antt_judge::read", "rattle", "Test"), expected, name)

    def test_leaf_and_nearest_distinct_caller_including_last_at_eof(self):
        stream = """      rattle  41  111.500000:
            7f2 antt_judge::go
            7f2 antt_judge::go
            7a1 core::check
            7bb main

      test argument  24  112.250000:  0000 [unknown]
"""
        self.assertEqual(
            list(samples.stacks(stream.splitlines())),
            [
                (111.5, 41, "rattle", "antt_judge::go", "core::check"),
                (112.25, 24, "other", "[unknown]", ""),
            ],
        )
        self.assertEqual(samples.symbol("a::read::h0123456789abcdef"), "a::read")
        for name in ("0x123456789", "/tmp/private", "abc12345"):
            self.assertEqual(samples.symbol(name), "[unknown]")

    def test_fallback_on_a_machine_without_perf(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "stat").write_text("cpu 1 2 3 4 5 6 7 8 0 0\nprocesses 25\n")
            (root / "vmstat").write_text("pgfault 3\npgmajfault 2\n")
            (root / "pressure").mkdir()
            (root / "pressure/memory").write_text("some avg10=0 total=2500000\n")
            self.assertEqual(samples.counts(root), {"pgfault": 3, "pgmajfault": 2, "memory_some": 2.5, "processes": 25})
            self.assertEqual(samples.cpu(root), (19, 4, 5, 8, 3))
            (root / "5/task/5").mkdir(parents=True)
            (root / "5/task/5/wchan").write_text("futex_wait_queue")
            (root / "5/stat").write_text("5 (rattle) S " + "0 " * 10 + "12 1 " + "0 " * 6 + "123")
            self.assertEqual(samples.ticks(root), {(5, 123): ("rattle", 13)})
            (root / "stop").touch()
            with (
                mock.patch.object(samples.shutil, "which", return_value=None),
                mock.patch.object(samples, "ticks", side_effect=[{}, samples.ticks(root)]),
                mock.patch.object(samples.time, "sleep"),
            ):
                samples.watch(root / "stop", root / "out", root)
            kept = json.loads(gzip.decompress((root / "out").read_bytes()))
        self.assertEqual(kept["status"], "perf missing")
        self.assertEqual(kept["waits"], {"futex": 1})
        self.assertEqual(kept["rows"][0][1:], [5, "rattle", 1, 0, 13])
        self.assertEqual(kept["symbols"][1], "[unknown]")
