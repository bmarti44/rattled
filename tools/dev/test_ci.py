#!/usr/bin/env python3
"""The scripts that only GitHub's machines run, as far as they can be tested without one."""

import concurrent.futures
import contextlib
import fnmatch
import functools
import gzip
import hashlib
import importlib.util
import io
import itertools
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import threading
import time
import unittest
import warnings
import zipfile
from collections import Counter
from pathlib import Path
from unittest import mock

from contexts import enter

CI = Path(__file__).resolve().parents[1] / "ci"
sys.path.insert(0, str(CI))
import costs  # noqa: E402
import diff  # noqa: E402
import earlier  # noqa: E402
import kept_proofs  # noqa: E402
import measure  # noqa: E402
import merge  # noqa: E402
import projects  # noqa: E402
import proof_costs  # noqa: E402
import second_reading  # noqa: E402
import speed  # noqa: E402
import tests  # noqa: E402


class Scripts(unittest.TestCase):
    def test_an_early_image_counts_only_with_the_fresh_sources(self):
        script = (CI / "get-compiler").read_text()
        prepare = script[script.index("toolchain_ready=") : script.index("# The image for the two files")]
        both = script[script.index("begin_comparison() {") : script.index("# stage NUMBER BUILDER")]
        stand_ins = r"""
            set -euo pipefail
            mkdir -p build/{kept,stage2} bootstrap/mounts
            echo old > build/kept/antt
            echo exit 0 > bootstrap/mounts/generate.sh
            chmod +x bootstrap/mounts/generate.sh
            workspace=build/work image=build/result musl=target quick=(quick)
            SECONDS=500
            same() { [ "$case" = warm ]; }
            unset JOBS
            : "${BASHPID:=$$}"
            renice() { :; }
            install() {
                if [ "$1" = -D ]; then shift; fi
                mkdir -p "$(dirname "$2")"
                cp "$1" "$2"
            }
            rustup() {
                echo "$*" >> installed
                if [ "$case" = unavailable ]; then return 35; fi
                if [ "$case" = installing ]; then
                    trap 'touch ../rattle/build/installer-ended; exit 1' TERM
                    kill -TERM $$
                    for _ in {1..200}; do sleep 0.05; done
                    touch ../rattle/build/timeout
                    return 39
                fi
            }
            cargo() { grep -q "target add $musl" installed; }
            lay_out_image() { :; }
            build_antt() {
                echo built >> build/built
                if [ "$case" = slow ] && [ ! -f build/started ]; then return 36; fi
                if [ "$case" = stopped ] && [ -n "${JOBS-}" ]; then return 40; fi
                mkdir -p build/cargo/release
                echo fresh > build/cargo/release/antt
                case $case in
                    broken) return 31;;
                    interrupt|terminate)
                        hold checking;;
                    overlap) [ "$JOBS" = 2 ] && touch build/overlap;;
                esac
            }
            hold() {
                trap 'touch "build/$1-ended"; exit 1' TERM
                if [ "$1" = checking ]; then
                    if [ "$case" = interrupt ]; then kill -INT $$; else kill -TERM $$; fi
                else
                    echo 'Compiling antt-facade '
                fi
                for _ in {1..200}; do sleep 0.05; done
                touch build/timeout
                return 37
            }
            generate_sources() {
                mkdir -p build/compiler
                if [ -s build/cargo/release/antt ]; then
                    echo verified > build/compiler/file
                else
                    if [ "$case" = refused ]; then return 32; fi
                    if [ "$case" = changed ]; then
                        echo other > build/compiler/file
                    else
                        echo verified > build/compiler/file
                    fi
                fi
            }
            compile_with_prover() {
                cat build/compiler/file > build/stage2/input
                if [ "$case" = partial ] && [ ! -e build/cargo/release/antt ]; then
                    touch build/stage2/partial
                    return 33
                fi
            }
            build_image() {
                if [ "$case" = stopped ]; then return 34; fi
                if [ "$case" = slow ]; then sleep 0.2; fi
                touch build/started
                case $case in
                    killed)
                        # Kill just the builder's leader, leaving its child alive in the same group.
                        python3 -c '
            import os, signal, time
            from pathlib import Path
            leader = os.getppid()
            if leader <= 1 or leader != os.getpgrp():
                raise RuntimeError("expected a separate builder group")
            def end(*_):
                Path("build/child-ended").touch()
                raise SystemExit
            signal.signal(signal.SIGTERM, end)
            Path("build/child").write_text(str(os.getpid()))
            print("Compiling antt-facade ", flush=True)
            os.kill(leader, signal.SIGKILL)
            time.sleep(8)
            Path("build/timeout").touch()
            '
                        return 41;;
                    broken|interrupt|terminate) hold image;;
                    overlap)
                        echo 'Compiling antt-facade '
                        for _ in {1..100}; do
                            [ ! -f build/overlap ] || break
                            sleep 0.05
                        done
                        [ -f build/overlap ] || return 38;;
                    *) echo 'Compiling antt-facade ';;
                esac
                mkdir -p "$CARGO_TARGET_DIR/$musl/release"
                echo early > "$CARGO_TARGET_DIR/$musl/release/image"
                if [ "$case" = failed ]; then return 34; fi
            }
            make_image() {
                if ! same build/inputs; then cargo_builds_antt; fi
                echo ordinary > "$image"
            }
        """
        for case in (
            "same",
            "slow",
            "changed",
            "refused",
            "partial",
            "failed",
            "stopped",
            "killed",
            "broken",
            "installing",
            "interrupt",
            "terminate",
            "overlap",
            "unavailable",
            "warm",
            "release",
            "trial",
            "finished",
        ):
            mode = case if case in ("release", "trial", "finished") else "compare"
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "antt").mkdir()
                (root / "rattle").mkdir()
                build = root / "rattle/build"
                done = subprocess.run(
                    ["bash", "-c", textwrap.dedent(stand_ins) + prepare + both],
                    cwd=root / "rattle",
                    env=dict(os.environ, case=case, mode=mode),
                    start_new_session=True,
                    capture_output=True,
                    timeout=15,
                )
                expected = {
                    "broken": 31,
                    "unavailable": 35,
                    "interrupt": 130,
                    "terminate": 143,
                    "installing": 143,
                    "killed": 1,
                }.get(case, 0)
                if case == "killed":
                    self.assertTrue((build / "child-ended").exists(), done.stderr)
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int((build / "child").read_text()), 0)
                self.assertEqual(done.returncode, expected, done.stderr)
                self.assertFalse(list(build.glob("compare.*")))
                self.assertFalse((build / "timeout").exists())
                if case in ("broken", "interrupt", "terminate"):
                    self.assertTrue((build / "image-ended").exists(), done.stderr)
                    self.assertIn(b"Compiling antt-facade ", done.stderr)
                if case in ("interrupt", "terminate"):
                    self.assertTrue((build / "checking-ended").exists(), done.stderr)
                if case == "installing":
                    self.assertTrue((build / "installer-ended").exists(), done.stderr)
                if case not in ("warm", "unavailable", "installing"):
                    self.assertEqual((root / "antt/installed").read_text(), "toolchain install\ntarget add target\n")
                    self.assertEqual((build / "built").read_text(), "built\n")
                else:
                    self.assertFalse((build / "built").exists())
                if expected:
                    self.assertFalse((build / "result").exists())
                    continue
                self.assertEqual(
                    (build / "result").read_text().strip(), "early" if case in ("same", "slow", "overlap") else "ordinary"
                )
                self.assertEqual((build / "stage2/input").read_text(), "verified\n")
                self.assertFalse((build / "stage2/partial").exists())

    def test_an_interrupt_stops_the_image_and_the_busy_stage(self):
        boot = (CI.parents[1] / "rattle/bootstrap.sh").read_text(encoding="utf-8")
        together = boot[
            boot.index("stages='' optimized=''") : boot.index("link build/stage3/rattle build/stage4 rattle --image $image")
        ]
        stand_ins = r"""
            set -euo pipefail
            quick_image=quick
            link() { :; }
            hold() {
                for i in {1..80}; do sleep 0.05; done
                echo late > timeout
                exit 42
            }
            build_image() {
                trap 'echo stopped > image-ended; exit 0' TERM
                echo ready > image
                if [ "$signal" = image ]; then
                    while [ ! -e busy ]; do sleep 0.01; done
                    return 55
                fi
                if [ "$signal" = success ]; then return 0; fi
                hold
            }
            optimize() {
                while [ ! -e image ]; do sleep 0.01; done
                if [ "$signal" = failed ]; then return 43; fi
                if [ "$signal" = success ]; then echo "$2" >> finished; return 0; fi
                trap 'echo stopped > stage-ended; exit 0' TERM
                (
                    trap 'kill -TERM "$$"; sleep 0.3; echo stopped > worker-ended; exit 0' TERM
                    echo yes > busy
                    hold
                ) >/dev/null 2>&1 &
                while [ ! -e busy ]; do sleep 0.01; done
                if [ "$signal" != image ]; then kill -s "$signal" "$$"; fi
                hold
            }
        """
        for how, status in (("TERM", 143), ("INT", 130), ("failed", 43), ("image", 55), ("success", 0)):
            with self.subTest(how=how), tempfile.TemporaryDirectory() as folder:
                result = subprocess.run(
                    ["bash", "-c", stand_ins + together],
                    cwd=folder,
                    env=dict(os.environ, signal=how),
                    start_new_session=True,
                    capture_output=True,
                    timeout=12,
                )
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertFalse(Path(folder, "timeout").exists())
                if not status:
                    self.assertEqual(
                        Path(folder, "finished").read_text().splitlines(), ["build/stage3", "build/stage4", "build/stage5"]
                    )
                    continue
                if how != "image":
                    self.assertTrue(Path(folder, "image-ended").exists())
                if how != "failed":
                    self.assertTrue(Path(folder, "stage-ended").exists())
                    self.assertTrue(Path(folder, "worker-ended").exists())

    def test_bootstrap_waits_for_the_other_compilers_when_a_step_fails(self):
        script = r"""
            source bootstrap/steps.sh
            unchecked() { :; }
            crates() { echo first second third; }
            source_step() {
                if [ "$3:$4" = "$BROKEN" ]; then return 43; fi
                case $3:$4 in
                    first:object) sleep 0.1; echo done > "$2/$3";;
                    third:object) sleep 0.4; echo done > "$2/$3";;
                esac
            }
            compile compiler "$1" src
        """
        for broken in ("second:interface", "second:object"):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory() as folder:
                cmd = ["bash", "-euo", "pipefail", "-c", script, "bootstrap", folder]
                result = subprocess.run(cmd, cwd=CI.parents[1] / "rattle", env=dict(os.environ, BROKEN=broken), timeout=10)
                self.assertEqual(result.returncode, 43)
                self.assertTrue(Path(folder, "first").exists())
                if broken == "second:object":
                    self.assertTrue(Path(folder, "third").exists())

    def test_bootstrap_waits_for_every_optimizer_even_if_some_finish_at_once(self):
        # Run the actual scheduler and optimize_crate. Only looking up the synthetic crates and compiling are stand-ins.
        script = r"""
            source bootstrap/steps.sh
            compile() { :; }
            unchecked() { :; }
            dependencies() { :; }
            crates() { printf 'crate%s\n' {1..9}; }
            step() {
                [ "$4" = object ] && [ "$5" = -O3 ] || exit 41
                echo "$3" >> "$2/started"
                if [ "$3" = "$DELAYED" ]; then sleep 0.1; fi
                echo "$3" >> "$2/ended"
                if [ "$3" = "$BROKEN" ]; then return "$CODE"; fi
            }
            optimize compiler "$1" -O3
        """
        for jobs, delayed, broken, code in (
            (1, "", "", 0),
            (4, "", "", 0),
            (4, "crate9", "", 0),
            (4, "", "crate8", 42),
            (4, "crate2", "crate2", 127),
        ):
            with self.subTest(jobs=jobs, delayed=delayed, broken=broken), tempfile.TemporaryDirectory() as folder:
                names = [f"crate{number}" for number in range(9, 0, -1)]
                for size, name in enumerate(reversed(names), 1):
                    Path(folder, f"{name}.bodies").write_bytes(b"x" * size)
                env = dict(os.environ, JOBS=str(jobs), DELAYED=delayed, BROKEN=broken, CODE=str(code))
                command = ["bash", "-euo", "pipefail", "-c", script, "bootstrap", folder]
                run = subprocess.run(command, env=env, cwd=CI.parents[1] / "rattle", capture_output=True, timeout=15)
                self.assertEqual(run.returncode, code, run.stderr)
                started, ended = (Path(folder, part).read_text().splitlines() for part in ("started", "ended"))
                self.assertCountEqual(started, ended)
                if not broken:
                    self.assertCountEqual(ended, names)
                else:
                    self.assertIn(broken, ended)
                if jobs == 1:
                    self.assertEqual(started, names)

    def test_a_program_for_speed_has_its_plain_lines_in_plain_rattle_alone(self):
        text = "// plain: #[unconfined]\npub fn main() {\n    sum += it.join().unwrap(); // plain: sum += it.join();\n}\n"
        self.assertEqual(speed.in_plain(text), "#[unconfined]\npub fn main() {\n    sum += it.join();\n}\n")

    def test_the_speed_of_a_build_that_prints_something_else_is_no_result(self):
        with tempfile.TemporaryDirectory() as folder:
            measured = speed.Measured(Path(folder), {"one": None, "other": None})
            measured.results["sort"] = {"one": {"run": []}, "other": {"run": []}}
            with mock.patch.object(speed, "measure", side_effect=[({"seconds": 1}, "a"), ({"seconds": 1}, "b")]):
                measured.run_once("sort", 0)
        self.assertEqual(measured.wrong, ["sort: other prints something else than one"])

    def test_speed_is_red_if_anything_was_wrong_and_only_then(self):
        for wrong in ([], ["sort: other prints something else than one"]):

            def compiled(measured, rounds, wrong=wrong):
                measured.results["inflate"] = {}
                measured.wrong += wrong

            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                program = Path(folder, "ours", *speed.READY.values())
                program.parent.mkdir(parents=True)
                program.touch()
                words = ["speed.py", f"{folder}/upstream", f"{folder}/ours", f"{folder}/work", "1", "1"]
                with (
                    mock.patch.object(sys, "argv", words),
                    mock.patch.multiple(speed, said=mock.Mock(), facts=mock.Mock(return_value={}), report=lambda *_: "a table"),
                    mock.patch.object(speed.Measured, "compile", compiled),
                    mock.patch.object(speed.Measured, "run"),
                    self.assertRaises(SystemExit) if wrong else contextlib.nullcontext() as ended,
                ):
                    speed.main()
                kept = json.loads(Path(folder, "work/speed.json").read_text(encoding="utf-8"))
            self.assertEqual(kept["wrong"], wrong)
            if wrong:
                self.assertIn(wrong[0], ended.exception.code)

    def test_each_command_gets_a_limit_and_the_usual_share_of_the_processors(self):
        command = ["tools/ci/tests.py", "1", "17"]
        with (
            mock.patch.object(measure, "memory_kib", return_value={"MemTotal": 16 * 2**20}),
            mock.patch.object(measure, "BOOTED", Path(__file__).parent),
            mock.patch.object(measure, "servers", return_value=[]),
            mock.patch.object(measure.subprocess, "run") as run,
        ):
            for name in ("part-1", "antt", "model", "trial"):
                with measure.fenced(name, command) as words:
                    self.assertEqual(words[-len(command) :], command)
                    self.assertIn("--property=MemoryMax=15204352K", words)
                    self.assertIn("--property=CPUWeight=100", words)
                    self.assertIn(f"--unit=rattled-{name}-{os.getpid()}.scope", words)
            run.assert_not_called()

    SERVERS, LIMIT = staticmethod(measure.servers), staticmethod(measure.limit_kib)

    def a_machine(self, *servers):
        """Like /proc and /sys/fs/cgroup, with a scope and what a job's own steps run in. Only the scope has a limit."""
        top = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, top)
        for group, limit in (
            ("system.slice", "max"),
            ("system.slice/agent.service", "max"),
            ("system.slice/a.scope", "15569256448"),
        ):
            (top / "cgroup" / group).mkdir(parents=True, exist_ok=True)
            (top / "cgroup" / group / "memory.max").write_text(limit + "\n")
        for number, (name, folder, group) in enumerate(servers, 100):
            (top / "proc" / str(number)).mkdir(parents=True)
            words = [
                name,
                "--add-opens=java.base/java.lang=ALL-UNNAMED",
                "-jar",
                f"--output_base={folder}/base",
                f"--workspace_directory={folder}",
                "",
            ]
            (top / "proc" / str(number) / "cmdline").write_text("\0".join(words))
            (top / "proc" / str(number) / "cgroup").write_text(f"0::/system.slice/{group}\n")
        (top / "proc/99").mkdir(parents=True)  # it ends while it's read
        for name, new in (
            ("servers", functools.partial(self.SERVERS, top / "proc")),
            ("limit_kib", functools.partial(self.LIMIT, root=f"{top}/cgroup")),
            ("memory_kib", lambda: {"MemTotal": 16 * 2**20}),
        ):
            patch = mock.patch.object(measure, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        environment = mock.patch.dict(os.environ, RUNNER_TEMP="/jobs/one/_temp")
        environment.start()
        self.addCleanup(environment.stop)
        return top / "proc"

    def test_where_the_servers_of_this_job_run(self):
        ours, project = "/jobs/one/rattled/rattled/rattle", "/jobs/one/_temp/project"
        self.a_machine(
            ("bazel(rattle)", ours, "agent.service"),
            ("bazel(rattle)", ours, "agent.service"),  # a step that is still called like its server
            ("bazel(project)", project, "a.scope"),
            ("bazel(rattle)", "/jobs/two/rattled/rattled/rattle", "agent.service"),
            ("java", "/jobs/one/_temp/other", "agent.service"),  # no server, whatever its options
        )
        found = measure.servers()
        self.assertEqual([(it.folder, it.limited()) for it in found], [(project, True), (ours, False)])
        self.assertEqual(
            [str(it) for it in found],
            [
                f"The Bazel server of {project} runs in /system.slice/a.scope, with at most 14.5 GiB of memory",
                f"The Bazel server of {ours} runs in /system.slice/agent.service, with no limit on its memory",
            ],
        )

    def test_a_limit_counts_if_it_leaves_enough(self):
        place = self.a_machine().with_name("cgroup") / "system.slice/a.scope/below"
        self.assertEqual(measure.limit_kib("/system.slice/a.scope/below"), 15204352)  # by the group above it
        place.mkdir()
        for own, least in ((2**31, 2**21), (2**40, 15204352)):
            (place / "memory.max").write_text(f"{own}\n")
            self.assertEqual(measure.limit_kib("/system.slice/a.scope/below"), least)
        self.assertIsNone(measure.limit_kib("/system.slice/agent.service"))
        self.assertIsNone(measure.limit_kib(""))
        for limit, enough in ((15204352, True), (15204351, True), (15204353, False), (None, False)):
            self.assertIs(measure.Server("a", "b", "/c", limit).limited(), enough)

    def test_a_server_that_ends_while_it_is_read(self):
        """Its scope ends with it, so nobody can say any more which limit it had."""
        proc = self.a_machine(("bazel(a)", "/jobs/one/a", "a.scope"))
        self.assertEqual(len(measure.servers()), 1)
        with mock.patch.object(measure, "limit_kib", side_effect=lambda _: (proc / "100/cmdline").write_text("")):
            self.assertEqual(measure.servers(), [])

    def test_only_a_server_without_the_limit_has_to_end(self):
        """And nobody starts one to end it. What a server inside has loaded saves the next command half a minute."""
        folder = "/jobs/one/a"
        for group, asked in ((None, 0), ("a.scope", 0), ("agent.service", 1)):
            with self.subTest(group=group), contextlib.redirect_stdout(io.StringIO()) as said:
                proc = self.a_machine(*([("bazel(a)", folder, group)] if group else []))
                with mock.patch.object(measure.subprocess, "Popen") as ask:
                    ask.return_value.wait.side_effect = lambda _, proc=proc: shutil.rmtree(proc / "100")
                    measure.end_unlimited()
                self.assertEqual(ask.call_count, asked)
                if asked:
                    command = ["bazelisk", f"--output_base={folder}/base", "shutdown"]
                    self.assertEqual(ask.call_args, mock.call(command, cwd=folder, start_new_session=True))
                    self.assertRegex(
                        said.getvalue(), r"no limit on its memory. So it has to end first\n.*It ended in \d+\.\d seconds"
                    )

    def test_a_server_that_does_not_end(self):
        """Bazel may be waiting for its lock, or say that all is well."""
        self.a_machine(("bazel(a)", "/jobs/one/a", "agent.service"))
        late = mock.Mock(pid=77)
        late.wait.side_effect = [subprocess.TimeoutExpired("bazelisk", 0), None]
        for asking, killed in ((late, 1), (mock.Mock(pid=77), 0)):
            with (
                self.subTest(killed=killed),
                mock.patch.object(measure, "ENDS", 0),
                mock.patch.object(measure, "BOOTED", Path(__file__).parent),
                mock.patch.object(measure.subprocess, "Popen", return_value=asking),
                mock.patch.object(measure.os, "killpg") as kill,
                contextlib.redirect_stdout(io.StringIO()),
                self.assertRaisesRegex(SystemExit, "error: The Bazel server of .* didn't end within 0 seconds"),
                measure.fenced("part-1", ["a"]),
            ):
                self.fail("the command would have started")
            self.assertEqual(kill.call_args_list, [mock.call(77, measure.signal.SIGKILL)] * killed)

    def test_a_server_that_starts_without_the_limit_later(self):
        proc = self.a_machine(("bazel(a)", "/jobs/one/a", "a.scope"))
        guard = measure.Guard("others 1/3")
        with mock.patch.object(measure.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()) as said:
            for _ in range(2):
                guard.look()
            self.assertFalse(guard.fault)
            run.assert_not_called()
            (proc / "100/cgroup").write_text("0::/system.slice/agent.service\n")
            for _ in range(2):
                guard.look()
        unit = f"rattled-others-1-3-{os.getpid()}.scope"
        self.assertEqual(run.call_args_list, [mock.call(["sudo", "systemctl", "stop", "--no-block", unit])])
        self.assertRegex(guard.fault, "^error: The Bazel server of .* no limit on its memory, though .* So the command was stopped")
        self.assertEqual(said.getvalue().splitlines(), [f"[measure] {it}" for it in guard.found])
        self.assertEqual(len(guard.found), 2)

    def test_a_limit_that_is_raised_by_less_than_the_line_shows(self):
        proc = self.a_machine(("bazel(a)", "/jobs/one/a", "a.scope"))
        guard = measure.Guard("part-1")
        with mock.patch.object(measure.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            guard.look()
            self.assertFalse(guard.fault)
            limit = proc.with_name("cgroup") / "system.slice/a.scope/memory.max"
            limit.write_text(f"{int(limit.read_text()) + 2**20}\n")
            guard.look()
        self.assertEqual(len(guard.found), 1)  # the same words
        run.assert_called_once()
        self.assertRegex(guard.fault, r"at most 14\.5 GiB of memory, though .* has 15204352 KiB and not 15205376\. So the command")

    def test_what_a_server_without_the_limit_does_to_the_result(self):
        """A look sees it while the command runs. A short command ends before the first look, so there is one more at the end."""
        warnings.simplefilter("ignore", ResourceWarning)  # measure.py leaves its pipe to the end of the program
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(enter(self, tempfile.TemporaryDirectory()))
        outside = measure.Server("/a", "/b", "/agent.service", None)
        inside = outside._replace(limit=2**20)
        long = "import pathlib, time; it = pathlib.Path('runs'); it.touch(); time.sleep(0.5); it.unlink()"

        def found(server, script):
            return [server] if script == "pass" or Path("runs").exists() else []

        for case, server, every, script, fault in (
            ("inside", inside, 60, "pass", False),
            ("outside at the end", outside, 60, "pass", True),
            ("outside only while it runs", outside, 0.01, long, True),
        ):
            with (
                self.subTest(case),
                mock.patch.object(measure, "EVERY", every),
                mock.patch.object(measure, "servers", functools.partial(found, server, script)),
                mock.patch.object(measure, "fenced", lambda name, words: contextlib.nullcontext(words)),
                mock.patch.object(measure, "memory_kib", return_value={"MemTotal": 16 * 2**20}),
                mock.patch.object(measure, "used_gib", return_value=1.0),
                mock.patch.object(measure, "processes", return_value=[]),
                mock.patch.object(measure.ledger, "begin", return_value=None),
                mock.patch.object(measure, "root_device", side_effect=OSError("none here")),  # or it would ask with `run` too
                mock.patch.object(measure.subprocess, "run") as stop,
                mock.patch.object(sys, "argv", ["measure.py", "a", sys.executable, "-c", script]),
                mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY=""),
                contextlib.redirect_stdout(io.StringIO()) as said,
                self.assertRaises(SystemExit) as end,
            ):
                measure.main()
            kept = json.loads(Path("a.json").read_text())
            self.assertEqual((kept["bazel_servers"], kept["exit_status"], stop.call_count), ([str(server)], int(fault), int(fault)))
            self.assertIn(f"[measure] {server}\n", said.getvalue())
            if fault:
                self.assertRegex(end.exception.code, "^error: The Bazel server of /a .* So the command was stopped$")
            else:
                self.assertEqual(end.exception.code, 0)

    def test_the_full_run_builds_with_the_limit(self):
        """A server that starts in a step without it would have to end later, and what it has loaded would be lost."""
        text = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8").replace("\\\n", "")
        # They ask Bazel for steps, and `counted` only reads files.
        scripts = r"tests\.py(?! counted)|twins\.py all|(arm64_)?shares\.py prove|target_proofs\.py compare x86_64"
        scripts += r"|kept_antt\.py (make|take|compare)"  # even if `take` builds nothing, it starts a server to ask for its folder
        asks = rf'bazelisk (build|test)|"\$\{{build\[@\]\}}"|tools/ci/({scripts})'
        builds = [line.strip() for line in text.splitlines() if re.search(asks, line)]
        self.assertEqual(
            [line for line in builds if "tools/ci/measure.py " not in line],
            [
                "bazelisk build --noshow_progress @antt_src//:antt",  # this half of its job may not use sudo, and measure.py does
                "run: tools/ci/kept_antt.py compare",  # it asks the server of the line above
                "build=(env -C rattle bazelisk build --noshow_progress --norun_validations --define=target=aarch64-macos)",
            ],
        )
        self.assertEqual(len(builds), 22)

    def test_what_the_jobs_with_proofs_measure_is_kept(self):
        """Else the report of what cost the most leaves it out without a word. A step that fails keeps it too.

        measure.py writes it where it runs, and the jobs keep only what lies in the repository's folder.
        """
        text = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        text = re.sub(r"\$\{\{ matrix\.part \}\}", "$PART", text)
        jobs = {"trial": 3, "compile-antt": 1, "test": 5, "macos-std": 4, "arm64": 4, "all-tests": 2}
        for job, count in jobs.items():
            [steps] = re.findall(rf"(?ms)^  {job}:\n(.*?)(?=^  \S|\Z)", text)
            steps = steps.split("\n      - ")
            measured = r'[ (]tools/ci/measure\.py "?([\w$-]+)'  # not ../tools, which would leave it in rattle/
            names = [(at, name) for at, step in enumerate(steps) for name in re.findall(measured, step)]
            self.assertEqual(len(names), count)
            for at, name in names:
                kept = [step for step in steps[at + 1 :] if "actions/upload-artifact@" in step]
                kept = [step for step in kept if {f"costs-{name}.json.gz", "costs-*.json.gz"} & {*step.split()}]
                self.assertEqual(len(kept), 1, name)
                self.assertRegex(kept[0], r"\n        if: (always\(\)|\$\{\{ .*!cancelled\(\).* \}\})\n", name)
            if job == "trial":
                self.assert_the_ledgers_outlive_the_cleaning(steps, [name for _, name in names])
            if job == "all-tests":
                self.assert_the_report_has_its_own_jobs_ledgers(steps, [name for _, name in names])
        named = [costs.called(it) for it in ("costs-all-tests", "costs-compile-antt", "part-3")]
        self.assertEqual(named, ["all tests", "compile-antt", "test (3)"])

    def assert_the_ledgers_outlive_the_cleaning(self, steps, names):
        [clean] = [line.strip() for step in steps for line in step.splitlines() if " git clean " in line]
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["git", "init", "--quiet"], cwd=folder, check=True)
            kept = {*(f"costs-{name}.json.gz" for name in names), "rattle/build/rattle", "rattle/build/checked/a.tar"}
            for name in (*kept, "rattle/build/cargo/x", "rattle/build/costs-x.json.gz", "x/costs-x.json.gz"):
                Path(folder, name).parent.mkdir(parents=True, exist_ok=True)
                Path(folder, name).touch()
            subprocess.run(["bash", "-euc", clean], cwd=folder, check=True)
            left = {str(it.relative_to(folder)) for it in Path(folder).rglob("*") if it.is_file()}
            self.assertEqual({it for it in left if not it.startswith(".git/")}, kept)

    def assert_the_report_has_its_own_jobs_ledgers(self, steps, names):
        """These aren't ledgers, so the report says that they are no use. It says nothing of one that it doesn't look at."""
        [step] = [step for step in steps if step.startswith("name: Say what cost the most\n")]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tools").symlink_to(CI.parent)
            for name in names:
                Path(folder, f"costs-{name}.json.gz").write_text("x")
            for name, script in (("gh", "mkdir -p costs"), ("timeout", 'shift; exec "$@"')):
                file = Path(folder, "bin", name)
                file.parent.mkdir(exist_ok=True)
                file.write_text(f"#!/bin/sh\n{script}\n")
                file.chmod(0o755)
            env = {"PATH": f"{folder}/bin:{os.environ['PATH']}", "GITHUB_RUN_ID": "1", "GITHUB_REPOSITORY": "a/b"}
            script = textwrap.dedent(step.partition("        run: |\n")[2])
            done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=folder, env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            for name in names:
                self.assertIn(f"costs-all-tests/costs-{name}.json.gz is no use", done.stdout)

    def test_a_machine_without_systemd_says_so_and_starts_nothing(self):
        """As on a Mac. It would have no limit, and nobody would notice."""
        with (
            mock.patch.object(measure, "BOOTED", Path("/nowhere")),
            mock.patch.object(measure, "servers", side_effect=AssertionError),
            self.assertRaisesRegex(SystemExit, "error: this machine has no systemd"),
            measure.fenced("part-1", ["a"]),
        ):
            self.fail("the command would have started")

    def test_a_part_that_ends_before_the_next_look(self):
        with mock.patch.object(measure, "used_gib", side_effect=[3.0, 5.0, 4.0]):
            meter = measure.Meter()
            meter.start("short")
            meter.start("last")
            meter.sample()
        seen = [(part["part"], part["memory_gib"]) for part in meter.parts]
        self.assertEqual(seen, [("before the first part", 3.0), ("short", 5.0), ("last", 4.0)])

    def test_the_largest_proof_comes_at_a_quiet_moment(self):
        proof = "bazel-out/k8-fastbuild/bin/rattle theorem --crate-name {} --output {}.theorem"
        looks = [
            [(6.0, "rustc"), (2.0, proof.format("small", "small"))],
            [(9.0, "linux-sandbox -- " + proof.format("large", "large")), (5.0, proof.format("large", "large"))],
            [(3.0, proof.format("later", "later"))],
        ]
        for cost, largest in [
            (0.0, "5.0 GiB: " + proof.format("large", "large")),
            (1.0, "2.0 GiB: " + proof.format("small", "small")),
        ]:
            with (
                self.subTest(cost=cost),  # a look that takes a second of a processor isn't taken again so soon
                mock.patch.object(measure, "used_gib", side_effect=[8.0, 7.0, 7.0]),
                mock.patch.object(measure, "processes", side_effect=looks),
                mock.patch.object(measure.time, "thread_time", side_effect=[0.0, cost] * 3),
            ):
                meter = measure.Meter()
                for _ in range(3):
                    meter.sample()
            self.assertEqual(measure.said(meter.proof), largest)
            self.assertEqual(meter.parts[0]["largest"], "6.0 GiB: rustc")

    def test_disk_that_make_room_still_clears(self):
        used = mock.patch.object(measure, "used_gib", return_value=1.0)
        with used, mock.patch.object(measure, "disk_gib", side_effect=[91.0, 75.0, 62.0, 70.5]):
            meter = measure.Meter()
            for _ in range(3):
                meter.sample()
        self.assertEqual(meter.parts[0]["disk_gib"], 8.5)

    def test_which_processor_it_was(self):
        """Two runs' times say little without it."""
        name = "AMD EPYC 7763 64-Core Processor"
        x86 = (
            f"processor\t: 0\nmodel\t\t: 1\nmodel name\t: {name}\ncpu MHz\t\t: 2445.424\ncache size\t: 512 KB\nflags\t\t: fpu vme\n"
        )
        arm = "processor\t: 0\nBogoMIPS\t: 50.00\nFeatures\t: fp asimd\nCPU implementer\t: 0x41\nCPU part\t: 0xd49\n"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "cpuinfo")
            for text, said in (
                (x86 + "\n" + x86.replace("7763", "9V74"), f"{name}, 2445.424 MHz, 512 KB cache"),
                (f"model name\t: {name}\n", name),
                (arm + "\n" + arm, "BogoMIPS 50.00, CPU implementer 0x41, CPU part 0xd49"),
                ("processor\t: 0\nno colon\nmodel name\t:\n", "unknown"),
                ("", "unknown"),
            ):
                file.write_text(text)
                self.assertEqual(measure.processor(file), said)
            self.assertEqual(measure.processor(Path(folder, "none")), "unknown")

    def test_how_full_the_store_of_a_snapshot_is(self):
        """The first two lines are from the kernel's own document, and the words from its snapshot_status."""
        for line, store in (
            ("0 8388608 snapshot 397896/2097152 1560", {"used_gib": 0.19, "all_gib": 1.0}),
            ("0 8388608 snapshot-merge 281688/2097152 1104", {"used_gib": 0.13, "all_gib": 1.0}),
            ("cow-root: 0 8388608 snapshot 2097152/2097152 1560", {"name": "cow-root", "used_gib": 1.0, "all_gib": 1.0}),
            *((f"0 8388608 snapshot {word}", {"state": word}) for word in ("Invalid", "Merge failed", "Overflow", "Unknown")),
        ):
            self.assertEqual(measure.stores(["can't say: 0 1 snapshot", line]), [store])
        others = ["0 8388608 linear ", "0 8388608 snapshot-origin ", "0 8388608 thin 397896 8388607", "No devices found", ""]
        self.assertEqual(measure.stores(others), [])

    def test_which_device_has_the_root_file_system(self):
        folder = Path(enter(self, tempfile.TemporaryDirectory())).resolve()
        for device, name, below in (
            ("dm-0", "cow-root", ["dm-1", "loop0"]),
            ("dm-1", "the-store", ["sda1"]),
            ("sda1", "", []),
            ("loop0", "", []),
        ):
            (folder / device / "slaves").mkdir(parents=True)
            if name:
                (folder / device / "dm").mkdir()
                (folder / device / "dm/name").write_text(f"{name}\n")
            for other in below:
                (folder / device / "slaves" / other).symlink_to(folder / other)
        (folder / "dev/block").mkdir(parents=True)
        # On a Mac Python 3.9 makes negative numbers from 128 on, and can't read them again.
        major = 53 if sys.platform == "darwin" else 253
        for number, device in ((f"{major}:0", "dm-0"), ("8:1", "sda1")):
            (folder / "dev/block" / number).symlink_to(folder / device)
        mounts = folder / "mountinfo"
        mounts.write_text(
            "22 1 0:5 / /proc rw - proc proc rw\n30 1 0:33 /@ / rw,relatime shared:1 - btrfs /dev/mapper/cow-root rw\n"
        )
        stat, mapper, disk, own = os.stat, os.makedev(major, 0), os.makedev(8, 1), os.makedev(0, 33)
        for root, source, names in (
            (mapper, None, ["cow-root", "the-store"]),
            (disk, None, []),
            (own, mapper, ["cow-root", "the-store"]),
        ):
            known = {"/": mock.Mock(st_dev=root), "/dev/mapper/cow-root": mock.Mock(st_rdev=source)}
            with mock.patch.object(
                measure.os, "stat", lambda path, *a, known=known, **k: known.get(str(path)) or stat(path, *a, **k)
            ):
                self.assertEqual(measure.mapped(measure.root_device(folder, mounts)), names)
        with mock.patch.object(measure.os, "stat", return_value=mock.Mock(st_dev=os.makedev(9, 9))), self.assertRaises(OSError):
            measure.root_device(folder, mounts)

    def root_disk(self, names, run):
        """What it prints at the start and with two more looks, and what it keeps, if `run` stands for sudo."""
        with (
            mock.patch.object(measure, "root_device", return_value=Path("/sys/block/dm-0" if names else "/sys/block/sda1")),
            mock.patch.object(measure, "mapped", return_value=names),
            mock.patch.object(measure, "ANSWERS", 0.2),
            mock.patch.object(measure.subprocess, "run", side_effect=run) as self.asked,
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            root = measure.RootDisk()
            root.look()
            root.look()
        return said.getvalue().splitlines(), root

    def test_what_the_device_mapper_says_of_the_root_file_system(self):
        line = "0 8388608 snapshot 397896/2097152 1560"
        said, root = self.root_disk(["cow-root"], lambda *_, **__: mock.Mock(returncode=0, stdout=f"{line}\n"))
        self.assertEqual(said[0], "[measure] The root file system is on dm-0, to the device mapper cow-root")
        self.assertEqual(said[1:], [f"[measure] dmsetup: {line}; 0.19 of 1.0 GiB are in use"] * 3)
        self.assertEqual(root.device, "dm-0, cow-root")
        self.assertEqual(root.looks, [{"minutes": 0.0, "says": [line], "stores": [{"used_gib": 0.19, "all_gib": 1.0}]}] * 3)
        self.assertEqual(self.asked.call_args[0][0], ["sudo", "-n", "dmsetup", "status", "--noflush", "cow-root"])

        said, root = self.root_disk([], AssertionError)
        self.assertEqual((said, root.looks), (["[measure] The root file system is on sda1"], []))
        self.asked.assert_not_called()

    def test_a_device_mapper_that_does_not_answer(self):
        """Nothing of this may end a job, or hold it up for more than a few seconds."""
        refused = mock.Mock(returncode=1, stdout="Device does not exist.\nCommand failed.\n")
        for run, answer in (
            (lambda *_, **__: refused, "can't say: exit status 1; Device does not exist.; Command failed."),
            (lambda *_, **__: mock.Mock(returncode=0, stdout=""), "can't say: exit status 0"),
            (FileNotFoundError(2, "No such file", "sudo"), "can't say: FileNotFoundError(2, 'No such file')"),
        ):
            said, root = self.root_disk(["cow-root"], run)
            self.assertEqual(said[1:], [f"[measure] dmsetup: {answer}"] * 3)
            self.assertEqual([look["stores"] for look in root.looks], [[]] * 3)

        never = threading.Event()
        self.addCleanup(never.set)
        began = time.monotonic()
        said, root = self.root_disk(["cow-root"], lambda *_, **__: never.wait(20))
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual(said[1], "[measure] dmsetup: can't say: no answer within 0.2 seconds")
        self.assertEqual(said[2:], ["[measure] dmsetup: can't say: it hasn't answered the last question yet"] * 2)
        self.asked.assert_called_once()

        with (
            mock.patch.object(measure, "root_device", side_effect=OSError("none")),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            root = measure.RootDisk()
            root.look()
        self.assertEqual(said.getvalue(), "[measure] On which device is the root file system? can't say: OSError('none')\n")
        self.assertEqual((root.device, root.looks), ("can't say: OSError('none')", []))

    def test_the_root_file_systems_device_goes_into_the_results(self):
        """At the start, with each sign of life and at the end."""
        warnings.simplefilter("ignore", ResourceWarning)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(enter(self, tempfile.TemporaryDirectory()))
        seen = []

        def answer(names):
            seen.append(f"0 8388608 snapshot {len(seen)}/2097152 0")
            if len(seen) == 3:
                Path("seen").touch()  # the command ends then
            return seen[-1:]

        wait = "import pathlib, time\nfor _ in range(1000): pathlib.Path('seen').exists() or time.sleep(0.01)"
        with (
            mock.patch.multiple(measure, EVERY=0.01, SAY_EVERY=0, servers=list, dmsetup=answer, processes=list),
            mock.patch.object(measure, "fenced", lambda name, words: contextlib.nullcontext(words)),
            mock.patch.object(measure, "root_device", return_value=Path("/sys/block/dm-0")),
            mock.patch.object(measure, "mapped", return_value=["cow-root"]),
            mock.patch.object(measure, "used_gib", return_value=1.0),
            mock.patch.object(measure.ledger, "begin", return_value=None),
            mock.patch.object(sys, "argv", ["measure.py", "a", sys.executable, "-c", wait]),
            mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY=""),
            contextlib.redirect_stdout(io.StringIO()) as said,
            self.assertRaises(SystemExit) as end,
        ):
            measure.main()
        kept = json.loads(Path("a.json").read_text())
        self.assertEqual((end.exception.code, kept["root_device"]), (0, "dm-0, cow-root"))
        self.assertEqual([look["says"] for look in kept["root_looks"]], [[line] for line in seen])
        self.assertGreaterEqual(len(seen), 4)
        self.assertEqual(said.getvalue().count("[measure] dmsetup: 0 8388608 snapshot "), len(seen))

    def test_how_long_tasks_waited(self):
        line = "{} avg10=0.00 avg60=1.25 avg300=0.40 total={}\n"
        with tempfile.TemporaryDirectory() as folder:
            seen = []
            for some, full in ((5_000_000, 1_000_000), (35_000_000, 7_000_000)):
                Path(folder, "io").write_text(line.format("some", some) + line.format("full", full))
                Path(folder, "cpu").write_text(line.format("some", 2 * some) + line.format("full", 0))
                seen.append(measure.waited(folder))
            self.assertEqual(measure.shares(*seen, 120), {"io_some": 25, "io_full": 5, "cpu_some": 50})
        self.assertEqual(measure.waited(folder), {})  # a kernel that doesn't say it

    def test_what_is_left_when_the_build_of_a_project_stops_early(self):
        script = (CI / "outside").read_text(encoding="utf-8").replace("/outside", "./outside")
        local = """
            sudo() {
                case $1 in
                    systemctl|chown) ;;
                    dmesg) echo 'Out of memory' ;;
                    chmod|find|tee) "$@" ;;
                    *) exit 1 ;;
                esac
            }
        """
        with tempfile.TemporaryDirectory() as folder:
            outside = Path(folder, "outside")
            results = outside / "results"

            def take():
                env = {"USER": "runner", "PATH": os.environ["PATH"]}
                subprocess.run(["bash", "-c", local + script, "outside", "take"], cwd=folder, env=env, check=True)

            take()
            self.assertFalse(outside.exists())
            outside.mkdir()
            take()
            self.assertEqual((results / "killed.log").read_text(encoding="utf-8"), "Out of memory\n")
            (results / "library-ours.log").touch()
            (results / "link").symlink_to(outside)
            take()
            self.assertCountEqual([file.name for file in results.iterdir()], ["killed.log", "library-ours.log"])
            results.rename(outside / "old")
            results.symlink_to(outside / "old")
            take()
            self.assertFalse(results.is_symlink())
            self.assertTrue((results / "killed.log").is_file())
            results.rename(outside / "saved")
            results.write_text("interrupted", encoding="utf-8")
            take()
            self.assertTrue((results / "killed.log").is_file())
            log = results / "killed.log"
            log.unlink()
            (log / "more").mkdir(parents=True)
            (log / "more" / "left").touch()
            nested = results / "crate"
            nested.mkdir()
            (nested / "kept").touch()
            (nested / "link").symlink_to(outside)
            os.mkfifo(nested / "pipe")
            take()
            self.assertEqual(log.read_text(encoding="utf-8"), "Out of memory\n")
            self.assertEqual(list(nested.iterdir()), [nested / "kept"])
            log.unlink()
            log.symlink_to(nested / "kept")
            take()
            self.assertEqual(log.read_text(encoding="utf-8"), "Out of memory\n")
            self.assertFalse(log.is_symlink())
            self.assertEqual((nested / "kept").read_bytes(), b"")
            elsewhere = Path(folder, "elsewhere")
            outside.rename(elsewhere)
            outside.symlink_to(elsewhere)
            log.unlink()
            take()
            self.assertFalse(log.exists())

    def test_which_differences_of_other_projects_are_expected(self):
        good, bad = {"//a:b": {"status": "BUILT"}}, {"//a:b": {"status": "NO RESULT"}}
        may_differ = {"differs": "our rule", "lost": ["//a:b"]}
        not_there = {projects.NOT_THERE: {"status": "NOT BUILT"}}
        half_read = {**good, "bazelisk query": {"status": "EXIT CODE 3"}}
        by_chance, failed = {"//a:b": {"status": "FLAKY"}}, {"//a:b": {"status": "FAILED"}}
        for listed, upstream, ours, expected in [
            ({}, good, good, True),
            ({}, good, bad, False),
            ({}, bad, good, False),
            ({}, bad, bad, False),
            ({}, good, {}, False),
            ({"differs": "our rule", "lost": ["//a:b"]}, good, bad, True),
            ({"differs": "our rule", "lost": ["//a:c"]}, good, bad, False),
            ({"differs": "our rule", "lost": ["//a:b"]}, good, good, False),
            ({"differs": "our rule", "lost": ["//a:b"]}, not_there, good, False),
            ({"differs": "our rule", "lost": ["//a:b"]}, good, not_there, False),
            (may_differ, {"bazelisk query": {"status": "NO TARGETS"}}, good, False),
            (may_differ, {}, good, False),
            (may_differ, bad, good, False),
            (may_differ, good, {**bad, "//a:c": {"status": "NO RESULT"}}, False),
            (may_differ, {**good, "bazelisk test": {"status": "EXIT CODE 124"}}, bad, True),
            (may_differ, good, {**bad, "bazelisk test": {"status": "EXIT CODE 124"}}, False),
            (may_differ, good, {**bad, "bazelisk test": {"status": "EXIT CODE 137"}}, False),
            ({}, {**bad, "bazelisk test": {"status": "EXIT CODE 124"}}, good, True),
            ({}, {**bad, "bazelisk test": {"status": "KILLED TWICE"}}, bad, False),
            ({}, {**bad, "bazelisk test": {"status": "EXIT CODE 1"}}, good, False),
            (may_differ, {**good, "bazelisk test": {"status": "EXIT CODE 1"}}, bad, True),
            (may_differ, good, {**bad, "bazelisk test": {"status": "EXIT CODE 3"}}, True),
            (may_differ, good, {**bad, "bazelisk test": {"status": "EXIT CODE 36"}}, False),
            (may_differ, good, {**bad, "bazelisk test": {"status": "KILLED TWICE"}}, False),
            ({}, good, {**good, projects.TWICE: {"status": "DONE"}}, True),
            ({}, half_read, half_read, False),
            ({"unread": "its own fault"}, half_read, half_read, True),
            ({"unread": "our rule"}, good, half_read, True),
            ({"unread": "its own fault"}, good, good, False),
            ({"unread": "its own fault"}, {**good, "bazelisk query": {"status": "EXIT CODE 124"}}, half_read, False),
            ({}, by_chance, good, False),
            ({}, good, by_chance, False),
            ({}, by_chance, by_chance, False),
            ({}, failed, good, False),
            ({}, failed, by_chance, False),
            ({}, by_chance, failed, False),
            ({"skipped": "too large"}, {}, {}, True),
        ]:
            project = {"repository": "x/y", **listed}
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([project]))
                Path(folder, "0.json").write_text(json.dumps({**project, "upstream": upstream, "ours": ours}))
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertIs(projects.compare(folder), expected, (listed, upstream, ours))
                self.assertEqual("1 built twice" in said.getvalue(), projects.TWICE in ours)
                chances = [side for side, found in (("upstream", upstream), ("ours", ours)) if found == by_chance]
                self.assertIn(f"{len(chances)} passed only when they ran again", said.getvalue())
                self.assertTrue(all(f"x/y: {side}: //a:b" in said.getvalue() for side in chances))
                self.assertIn("1 skipped\n    x/y: too large" if "skipped" in listed else "0 skipped", said.getvalue())

    def test_another_projects_test_with_the_label_of_variants_test(self):
        """It says nothing of shards, and Bazel's word for it is all there is."""
        labels = {"//tests/programs:variants_test": "PASSED", "//a:b_test": "PASSED"}

        def side(folder, status):
            words = zip(labels, (status, "PASSED"))
            events = [{"id": {"testSummary": {"label": label}}, "testSummary": {"overallStatus": word}} for label, word in words]
            Path(folder, "events").write_text("\n".join(map(json.dumps, events)))
            return projects.results(Path(folder, "events"), labels, 0)

        for ours, same in (("PASSED", True), ("FAILED", False)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([{"repository": "x/y"}]))
                both = {"repository": "x/y", "upstream": side(folder, "PASSED"), "ours": side(folder, ours)}
                Path(folder, "0.json").write_text(json.dumps(both))
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertIs(projects.compare(folder), same, said.getvalue())
                self.assertEqual("only upstream: //tests/programs:variants_test" in said.getvalue(), not same)

    def test_both_compilers_build_a_project_with_its_patch(self):
        patches = {projects.patch_of(project).name for project in projects.listed() if "patched" in project}
        self.assertEqual({file.name for file in (projects.HERE / "patches").iterdir()}, patches)
        self.assertTrue(all(project["mended"] for project in projects.listed() if "patched" in project))
        text = "Why.\n\n--- a/test\n+++ b/test\n@@ -1 +1 @@\n-old\n+new\n"
        for start, expected in ("old\n", "new\n"), ("other\n", None):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "patches").mkdir()
                Path(folder, "patches/x-y.patch").write_text(text)
                Path(folder, "projects.json").write_text(json.dumps([{"repository": "x/y", "commit": "c", "patched": "old"}]))
                Path(folder, "rattle/tests/outside").mkdir(parents=True)
                work, seen = Path(folder, "work"), {}
                work.mkdir()

                def fetch(project, where, start=start):
                    shutil.rmtree(where, ignore_errors=True)
                    where.mkdir()
                    subprocess.run(["git", "init", "--quiet", where], check=True)
                    Path(where, "test").write_text(start)

                def build(where, checkout, work, name, seen=seen, *, serial=False):
                    self.assertEqual(serial, not name.startswith("library"))
                    if not name.startswith("library"):
                        seen[name] = Path(where, "test").read_text()
                        (work / f"results/{name}.log").write_text("")
                    return {"//a:b": {"status": "PASSED"}}

                with (
                    mock.patch.multiple(projects, build=build, fetch=fetch, made_from=mock.Mock(return_value={}), SERIAL=("x/y",)),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                ):
                    projects.build_group(0, 1, work, folder, folder)
                    same = projects.compare(work / "results")
                self.assertEqual(seen, {"0-upstream": expected, "0-ours": expected} if expected else {})
                self.assertIs(same, bool(expected))  # one that a patch doesn't fit isn't built, and this says why
                self.assertEqual("error: patch failed: test:1" in said.getvalue(), not expected)
                self.assertIn("1 patched for both compilers\n    x/y: old, and nothing shows", said.getvalue())

    def keep(self, folder, run):
        """Keeps results that a green run could have beside others, or that are from before such a run had to be green."""
        with mock.patch.object(projects, "compare", return_value=True):
            projects.keep(folder, run)

    def test_what_is_kept_of_other_projects(self):
        good, bad, flaky = ({"//a:b": {"status": status}} for status in ("PASSED", "FAILED", "FLAKY"))
        ended, made = {"bazelisk test": {"status": "EXIT CODE 3"}}, {"upstream": "1", "script": "2"}
        project, more = {"repository": "x/y", "commit": "c"}, {"//a:d": {"status": "PASSED"}}
        for first, upstream, ours, why, expected in [
            (good, None, good, "", True),
            (good, None, bad, "", False),  # a target that ours loses
            (good, None, flaky, "", False),  # it doesn't pass at once any more
            (good, None, {}, "", False),
            (good, None, {**good, "//a:c": {"status": "PASSED"}}, "", False),
            ({**bad, **ended}, good, bad, projects.NOT_ALL, False),  # what was kept as a failure really passes
            (flaky, good, flaky, projects.NOT_ALL, False),
            ({**good, **ended}, good, good, projects.NOT_ALL, True),
            ({**good, **ended}, {}, good, projects.NOT_ALL, False),  # what was kept cannot hide a missing test on a retry
            ({**good, **ended}, {projects.NOT_THERE: {"status": "NOT BUILT"}}, good, projects.NOT_ALL, False),
            ({**good, **ended}, {"//a:b": {"status": "NO RESULT"}}, good, projects.NOT_ALL, False),
            ({**good, **ended}, {"//a:b": {"status": "FAILED_TO_BUILD"}}, good, projects.NOT_ALL, False),
            ({**good, **ended}, {"//a:b": {"status": "BUILT"}}, good, projects.NOT_ALL, False),
            ({**good, **ended}, bad, good, projects.NOT_ALL, False),  # it failed now and then, though both seem to pass it
            ({**good, "//a:c": {"status": "NO RESULT"}}, {**bad, "//a:c": {"status": "BUILT"}}, bad, projects.NOT_ALL, False),
            ({**good, **ended}, {**bad, **ended}, {**bad, **ended}, projects.NOT_ALL, False),
            # Without what is kept, both would get the same here.
            ({**good, **more, **ended}, {**bad, **more, **ended}, {**bad, **more, **ended}, projects.NOT_ALL, False),
        ]:
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([project]))
                Path(folder, "run").mkdir()
                Path(folder, "run/made-from.json").write_text(json.dumps(made))
                result = {**project, "upstream": first, "ours": good, "upstream seconds": 2, "ours seconds": 1}
                Path(folder, "run/0.json").write_text(json.dumps(result))
                self.keep(Path(folder, "run"), "7")
                kept = projects.kept_results()
                self.assertEqual(projects.why_again(project, kept, made), why)
                self.assertEqual(projects.why_again({**project, "commit": "d"}, kept, made), "another commit")
                self.assertEqual(projects.why_again({**project, "patch": "e"}, kept, made), "another patch")
                self.assertEqual(projects.why_again({**project, "repository": "x/z"}, kept, made), "nothing is kept")
                self.assertEqual(projects.why_again(project, kept, {**made, "script": "3"}), "another script")
                self.assertEqual(projects.parts(2, kept, made), [[(0, project)], []])
                # A later failure takes nothing away, but another commit's results replace these.
                for commit, passed in ("c", {**first, **bad}), ("d", bad):
                    Path(folder, "run/0.json").write_text(json.dumps({**result, "commit": commit, "upstream": passed}))
                    self.keep(Path(folder, "run"), "8")
                    again = projects.kept_results()["projects"]["x/y"]
                    old = kept["projects"]["x/y"]["PASSED"] if commit == "c" else []
                    self.assertEqual((again["PASSED"], again["runs"]), (old, ["7", "8"] if commit == "c" else ["8"]))
                    self.assertEqual(again["whole"], commit == "c" and not why)
                Path(folder, "projects-upstream.json").write_text(json.dumps(kept))
                Path(folder, "run/0.json").unlink()
                built = {"x-upstream": upstream, "x-ours": ours, "library-upstream": good, "library-ours": good}
                sides = []

                def build(where, checkout, work, name, built=built, sides=sides):
                    sides.append(name.replace("0-", "x-"))
                    return built[sides[-1]]

                Path(folder, "rattle/tests/outside").mkdir(parents=True)
                work = Path(folder, "work")
                work.mkdir()
                with (
                    mock.patch.multiple(projects, build=build, fetch=mock.Mock(), made_from=mock.Mock(return_value=made)),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                ):
                    projects.build_group(0, 1, work, folder, folder)
                    self.assertIs(projects.compare(work), expected, (first, upstream, ours))
                if upstream and projects.NOT_THERE in upstream:
                    self.assertIn("upstream: NOT BUILT", said.getvalue())
                    self.assertNotIn("no test result on retry", said.getvalue())
                self.assertEqual("x-upstream" in sides, bool(why))
                self.assertEqual("library-upstream" in sides, bool(why))

    def test_an_interrupted_patched_build_leaves_no_options_for_the_next_project(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
            Path(folder, "projects.json").write_text(json.dumps([{"repository": "x/y", "commit": "c", "patched": "old"}]))
            Path(folder, "patches").mkdir()
            Path(folder, "patches/x-y.patch").write_text("a patch")
            work = Path(folder, "work")
            work.mkdir()
            seen = []

            def interrupted(*args, **kwargs):
                seen.append((work / ".bazelrc").read_text())
                raise OSError("interrupted")

            with (
                mock.patch.multiple(
                    projects,
                    build_unknown=interrupted,
                    build_library=mock.Mock(),
                    fetch=mock.Mock(),
                    patch=mock.Mock(),
                    made_from=mock.Mock(return_value={}),
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                projects.build_group(0, 1, work, folder, folder)
            self.assertEqual(seen, ["test --test_output=all\n"] * 2)
            self.assertFalse((work / ".bazelrc").exists())

    def test_upstream_builds_only_what_is_not_known(self):
        asked, before = [], projects.WANTED

        def build(folder, checkout, work, name):
            asked.append(projects.WANTED)
            left = [label for label in ("//a:b", "//a:c") if label not in projects.WANTED]
            return {label: {"status": "BUILT"} for label in left} or {"bazelisk query": {"status": "NO TARGETS"}}

        with mock.patch.object(projects, "build", build):
            both = ["//a:b", "//a:c"]
            for known, labels, calls in ((), both, 1), (both[1:], both[:1], 1), (both, both, 2):
                asked.clear()
                self.assertEqual([*projects.build_unknown(known, "folder", "checkout", "work", "0-upstream")], labels)
                self.assertEqual((len(asked), projects.WANTED), (calls, before))
            self.assertEqual(asked, [f"({before}) except set(//a:b //a:c)", before])
            projects.build_unknown(["//a:all", "//a:all-targets", "//a:b+c"], "folder", "checkout", "work", "0-upstream")
            self.assertEqual(asked[-1], before)
            projects.build_unknown(["//a:" + "x" * 65536], "folder", "checkout", "work", "0-upstream")
            self.assertEqual(asked[-1], before)

        def broken(*words):
            raise OSError

        with mock.patch.object(projects, "build", broken):
            self.assertRaises(OSError, projects.build_unknown, ["//a:b"], "folder")
        self.assertEqual(projects.WANTED, before)

    def test_a_damaged_proof_from_another_job_is_made_again(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            projects.drop_damaged(Path(folder, "none"))
            right, wrong = (Path(folder, "cas/ab", hashlib.sha256(text).hexdigest()) for text in (b"a theorem", b"another"))
            action = Path(folder, "ac/cd/key")
            for file in (right, wrong, action):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"a theorem")
            projects.drop_damaged(Path(folder))
            self.assertEqual([right.exists(), wrong.exists(), action.exists()], [True, False, True])

    def test_a_patch_with_which_a_test_does_nothing(self):
        line = "=" * 20
        log = f"{line} Test output for //a:v4:\nok      one\nnot run: no AVX-512\n{line * 4}\nnot run: by whom?\n"
        project = {"repository": "x/y", "commit": "c", "patched": "why", "avx512": ["//a:v4"]}
        for said_upstream, said_ours, lacks, expected in [
            ("", "", False, True),
            (log, log, False, False),  # it could have run
            (log, log, True, True),
            ("", "", True, False),  # it doesn't ask, or Bazel no longer shows it in this way
            (log, "", True, False),
            (log, log + log, True, False),
            (log.replace("//a:v4", "//a:b"), "", True, False),  # nothing says that this one may
        ]:
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([project]))
                Path(folder, "patches").mkdir()
                Path(folder, "patches/x-y.patch").write_text("a patch")
                Path(folder, "rattle/tests/outside").mkdir(parents=True)
                work = Path(folder, "work")
                work.mkdir()
                shown = []

                def build(where, checkout, work, name, logs=(said_upstream, said_ours), shown=shown):
                    shown.append((name, (work / ".bazelrc").exists()))
                    (work / f"results/{name}.log").write_text(logs[name.endswith("ours")])
                    return {label: {"status": "PASSED"} for label in ("//a:b", "//a:v4")}

                with (
                    mock.patch.multiple(
                        projects, build=build, fetch=mock.Mock(), patch=mock.Mock(), made_from=mock.Mock(return_value={})
                    ),
                    mock.patch.object(projects, "features", return_value=set() if lacks else projects.AVX512),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                ):
                    projects.build_group(0, 1, work, folder, folder)
                    self.assertIs(projects.compare(work), expected, (said_upstream, said_ours, lacks))
                    if expected:
                        projects.keep(work, "8")
                        kept = projects.kept_results()["projects"]["x/y"]
                        self.assertEqual((kept["PASSED"], kept["whole"]), (["//a:b", *([] if lacks else ["//a:v4"])], not lacks))
                self.assertEqual({name for name, all_shown in shown if all_shown}, {"0-upstream", "0-ours"})
                self.assertEqual(
                    "passed without running all of its tests" in said.getvalue(),
                    bool(said_upstream) and (not lacks or "//a:b" in said_upstream),
                )

    def compared(self, folder, project, kept, upstream, ours, made=None, **options):
        """Builds a patched project, where both compilers get these results. True if the comparison is green, and what it says."""

        def build(where, checkout, work, name):
            (work / f"results/{name}.log").write_text("")
            return ours if name.endswith("ours") else upstream

        Path(folder, "projects.json").write_text(json.dumps([project]))
        Path(folder, "patches").mkdir()
        projects.patch_of(project).write_text("a patch")
        Path(folder, "rattle/tests/outside").mkdir(parents=True)
        if kept:
            text = json.dumps({"made from": {"script": "1"}, "projects": {"x/y": kept}})
            Path(folder, "projects-upstream.json").write_text(text)
        work = Path(folder, "work")
        work.mkdir()
        made = mock.Mock(return_value=made or {"script": "1"})
        with (
            mock.patch.multiple(projects, build=build, fetch=mock.Mock(), patch=mock.Mock(), made_from=made),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            projects.build_group(0, 1, work, folder, folder, **options)
            return projects.compare(work), said.getvalue()

    def test_a_patch_that_takes_a_test_away(self):
        good, gone = ({"//a:b": {"status": "BUILT"}, "//a:c": {"status": status}} for status in ("PASSED", "NO RESULT"))
        project = {"repository": "x/y", "commit": "c", "patched": "why", "mended": []}
        kept = {"commit": "c", "runs": ["7"], "BUILT": ["//a:b"], "PASSED": ["//a:c"], "whole": True, "seconds": [1, 1]}
        for fresh in False, True:
            for before, script, found, expected in [
                (kept, "1", good, True),
                (kept, "1", gone, False),
                (kept, "2", gone, False),  # another script at the same time hides nothing
                ({**kept, "commit": "d"}, "1", gone, True),
                (None, "1", gone, True),
            ]:
                with (
                    self.subTest(fresh=fresh, before=before, script=script, found=found),
                    tempfile.TemporaryDirectory() as folder,
                    mock.patch.object(projects, "HERE", Path(folder)),
                ):
                    same, said = self.compared(folder, project, before, found, found, {"script": script}, fresh=fresh)
                    self.assertIs(same, expected)
                    self.assertEqual("x/y: why, and nothing shows what passed before the patch\n" in said, before != kept)
                    # Else a red run would be the record from then on, and the next one green.
                    kept_before = projects.kept_results()
                    with contextlib.redirect_stdout(io.StringIO()):
                        if expected:
                            projects.keep(Path(folder, "work"), "8")
                        else:
                            self.assertRaisesRegex(SystemExit, "is red", projects.keep, Path(folder, "work"), "8")
                    self.assertEqual(projects.kept_results() == kept_before, not expected)

    def test_a_test_that_a_patch_is_for(self):
        project = {"repository": "x/y", "commit": "c", "patched": "why", "differs": "our rule", "lost": ["//a:c"]}
        kept = {"commit": "c", "runs": ["7"], "BUILT": ["//a:b"], "PASSED": [], "whole": False, "seconds": [1, 1]}
        digest = projects.hashlib.sha256(b"a patch").hexdigest()
        ours = {"//a:b": {"status": "BUILT"}, "//a:c": {"status": "NO RESULT"}}
        for listed in {"mended": ["//a:c"]}, {"mended": [], "avx512": ["//a:c"]}:
            # Nothing is kept of it, or it passed with the same patch in an earlier run.
            for before in kept, {**kept, "patch": digest, "PASSED": ["//a:c"]}:
                for status in "PASSED", "NO RESULT", "TIMEOUT", "FAILED", "FLAKY":
                    with (
                        self.subTest(listed=listed, before=before, status=status),
                        tempfile.TemporaryDirectory() as folder,
                        mock.patch.object(projects, "HERE", Path(folder)),
                        mock.patch.object(projects, "features", return_value=projects.AVX512),
                    ):
                        # Another one is lost, so that the project differs in any case.
                        extra = {"//a:d": {"status": "BUILT"}}, {"//a:d": {"status": "NO RESULT"}}
                        upstream = {**ours, "//a:c": {"status": status}, **extra[0]}
                        more = {**project, **listed, "lost": ["//a:c", "//a:d"]}
                        same, said = self.compared(folder, more, before, upstream, {**ours, **extra[1]})
                        self.assertIs(same, status == "PASSED")
                        self.assertEqual("compiler and the patch: //a:c" in said, status != "PASSED")

    def test_a_test_that_needs_another_processor(self):
        def ended(status, not_run=0):
            said = {projects.NOT_RUN: not_run} if not_run else {}
            return {"//a:b": {"status": "BUILT"}, "//a:v4": {"status": status, **said}}

        passed, one, two, failed = ended("PASSED"), ended("PASSED", 1), ended("PASSED", 2), ended("FAILED")
        kept = {"runs": ["7"], "BUILT": ["//a:b"], "PASSED": ["//a:v4"]}
        for lacks, upstream, ours, expected in [
            (False, passed, passed, True),
            (False, failed, failed, False),  # with AVX-512 it's a test like any other
            (False, passed, failed, False),
            (True, one, one, True),
            (True, one, two, False),
            (True, passed, one, False),
            (True, one, passed, False),
            (True, passed, passed, False),
            (True, failed, failed, False),
            (True, ended("FAILED", 1), ended("FAILED", 1), False),  # another function of the same test may be wrong
            (True, ended("FLAKY", 1), ended("FLAKY", 1), False),
            (True, one, {"//a:b": {"status": "BUILT"}}, False),
            (True, {"//a:b": {"status": "BUILT"}}, {"//a:b": {"status": "BUILT"}}, False),
            (True, ended("NO RESULT"), ended("NO RESULT"), False),
        ]:
            project = {"repository": "x/y", "commit": "c", "avx512": ["//a:v4"]}
            build = mock.Mock(side_effect=[{}, {}, upstream, ours])  # both, even if all is kept
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([project]))
                Path(folder, "rattle/tests/outside").mkdir(parents=True)
                work = Path(folder, "work")
                work.mkdir()
                before = {"made from": {}, "projects": {"x/y": {**project, **kept, "whole": lacks, "seconds": [1, 1]}}}
                with (
                    mock.patch.multiple(projects, build=build, fetch=mock.Mock(), made_from=mock.Mock(return_value={})),
                    mock.patch.object(projects, "kept_results", return_value=before),
                    mock.patch.object(projects, "features", return_value=set() if lacks else projects.AVX512),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                ):
                    projects.build_group(0, 1, work, folder, folder)
                    self.assertIs(projects.compare(work), expected, (lacks, upstream, ours))
            self.assertEqual("1 not run: no AVX-512 on that machine\n    x/y: //a:v4" in said.getvalue(), lacks)
            self.assertIn(f"x/y: upstream {'1 of 1' if lacks else '2 of 2'} good", said.getvalue())

    def test_a_retry_of_another_test_in_a_project_that_needs_avx512(self):
        project = {"repository": "x/y", "commit": "c", "avx512": ["//a:v4"]}
        kept = {"commit": "c", "runs": ["7"], "BUILT": [], "PASSED": ["//a:v4", "//a:test"], "whole": True, "seconds": [1, 1]}
        idle = {"//a:v4": {"status": "PASSED", projects.NOT_RUN: 1}}
        for status in "PASSED", "NO RESULT", "FAILED_TO_BUILD", "FAILED":
            with (
                self.subTest(status=status),
                tempfile.TemporaryDirectory() as folder,
                mock.patch.object(projects, "HERE", Path(folder)),
                mock.patch.object(projects, "features", return_value=set()),
            ):
                bad = {"status": status, "log": ["error: present with both compilers"]}
                upstream = {**idle, "//a:test": bad}
                ours = {**idle, "//a:test": bad if status == "FAILED" else {"status": "PASSED"}}
                same, said = self.compared(folder, project, kept, upstream, ours)
                self.assertIs(same, status == "PASSED")
                self.assertEqual("no test result on retry" in said, status in ("NO RESULT", "FAILED_TO_BUILD"))
                self.assertNotIn("present with both compilers", said)

    def test_which_targets_of_other_projects_are_known(self):
        now = {label: {"status": status} for label, status in (("//a:b", "BUILT"), ("//a:c", "PASSED"), ("//a:d", "BUILT"))}
        cases = [("c", False, False, ["//a:b"]), ("d", False, False, []), ("c", True, False, []), ("c", False, True, [])]
        for commit, patched, fresh, expected in cases:
            kept = {"commit": "c", "runs": ["7"], "BUILT": ["//a:b"], "PASSED": ["//a:c"], "whole": False, "seconds": [1, 1]}
            project = {"repository": "x/y", "commit": commit}
            if patched:
                project |= {"patched": "why", "mended": []}
                kept["patch"] = hashlib.sha256(b"a patch").hexdigest()
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
                Path(folder, "projects.json").write_text(json.dumps([project]))
                Path(folder, "patches").mkdir()
                projects.patch_of(project).write_text("a patch")
                text = json.dumps({"made from": {"script": "1"}, "projects": {"x/y": kept}})
                Path(folder, "projects-upstream.json").write_text(text)
                Path(folder, "rattle/tests/outside").mkdir(parents=True)
                work, seen = Path(folder, "work"), {}
                work.mkdir()

                def build(where, checkout, work, name, seen=seen):
                    known = [label for label in now if label in projects.WANTED]
                    seen[name] = known
                    (work / f"results/{name}.log").write_text("")
                    return {label: result for label, result in now.items() if label not in known}

                made = mock.Mock(return_value={"script": "1"})
                with (
                    mock.patch.multiple(projects, build=build, fetch=mock.Mock(), patch=mock.Mock(), made_from=made),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    projects.build_group(0, 1, work, folder, folder, fresh=fresh)
                    self.assertTrue(projects.compare(work))
                    self.assertEqual((seen["0-upstream"], seen["0-ours"]), (expected, []))
                    account = work / "results/0.json"
                    original = account.read_text(encoding="utf-8")
                    for side, missing in (("ours", "//a:b"), ("upstream", "//a:d")):
                        changed = json.loads(original)
                        del changed[side][missing]
                        account.write_text(json.dumps(changed), encoding="utf-8")
                        self.assertFalse(projects.compare(work))
                    account.write_text(original, encoding="utf-8")
                    # Even if the file has lost it since, `whole` says no more than what is kept.
                    Path(folder, "projects-upstream.json").write_text(json.dumps({"made from": {}, "projects": {}}))
                    projects.keep(work, "8")
                again = projects.kept_results()["projects"]["x/y"]
                self.assertEqual(again["runs"], ["7", "8"] if commit == "c" and not fresh else ["8"])
                self.assertEqual((again["BUILT"], again["PASSED"], again["whole"]), (["//a:b", "//a:d"], ["//a:c"], True))

    def test_when_nothing_is_kept_of_other_projects(self):
        project, good, bad = {"repository": "x/y", "commit": "c"}, *({"//a:b": {"status": it}} for it in ("PASSED", "FAILED"))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
            run, work = Path(folder, "run"), Path(folder, "work")
            for made in run, work, Path(folder, "rattle/tests/outside"):
                made.mkdir(parents=True)
            Path(folder, "projects.json").write_text(json.dumps([project]))
            result = {**project, "upstream": good, "ours": good, "upstream seconds": 2, "ours seconds": 1}
            Path(run, "0.json").write_text(json.dumps(result))
            Path(run, "made-from.json").write_text('{"compiler": "1"}')
            self.keep(run, "7")

            # `fresh` builds with upstream's again, and counts only that.
            build = mock.Mock(return_value=bad)
            with (
                mock.patch.multiple(projects, build=build, fetch=mock.Mock(), made_from=lambda upstream: {"compiler": "1"}),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                projects.build_group(0, 1, work, folder, folder, fresh=True)
            found = json.loads(Path(work, "results/0.json").read_text())
            self.assertEqual((found["again"], found["upstream"], "kept" in found), ("asked for", bad, False))

            # What another compiler passed goes, and two accounts are none.
            Path(run, "0.json").write_text(json.dumps({**result, "upstream": bad}))
            Path(run, "made-from.json").write_text('{"compiler": "2"}')
            self.keep(run, "8")
            kept = projects.kept_results()
            again = kept["projects"]["x/y"]
            self.assertEqual((kept["made from"], again["runs"], again["PASSED"]), ({"compiler": "2"}, ["8"], []))
            Path(run, "other").mkdir()
            Path(run, "other/made-from.json").write_text('{"compiler": "1"}')
            with self.assertRaisesRegex(SystemExit, "2 accounts"):
                projects.keep(run, "9")

    def test_a_large_project_starts_one_action_at_a_time(self):
        # Pass the option through a narrower query and its fallback to all roots.
        for roots in (), ("//a:b",):
            with tempfile.TemporaryDirectory() as work, mock.patch.object(projects.subprocess, "run"):
                Path(work, "results").mkdir()
                target = mock.Mock(stdout="x_test rule //a:b\n", returncode=0)
                replies = [mock.Mock(stdout="", returncode=0)] if roots else []
                replies += [target, mock.Mock(returncode=3)]
                with mock.patch.object(projects, "bazel", side_effect=replies) as called:
                    found = projects.build_unknown(roots, work, Path(work), Path(work), "x", serial=True)
                self.assertEqual(called.call_args.args.count("--jobs=1"), 1)
                self.assertNotIn(projects.TWICE, found)
                self.assertEqual(found["bazelisk test"]["status"], "EXIT CODE 3")

    def test_a_serial_build_can_also_retry(self):
        with tempfile.TemporaryDirectory() as work, mock.patch.object(projects.subprocess, "run"):
            Path(work, "results").mkdir()
            replies = [
                mock.Mock(stdout="x_test rule //a:b\n", returncode=0),
                mock.Mock(returncode=projects.BROKE_OFF),
                mock.Mock(returncode=projects.BROKE_OFF),
            ]
            with mock.patch.object(projects, "bazel", side_effect=replies) as called:
                found = projects.build(work, Path(work), Path(work), "x", serial=True)
        self.assertEqual([call.args.count("--jobs=1") for call in called.call_args_list], [0, 1, 1])
        self.assertIn(projects.TWICE, found)
        self.assertEqual(found["bazelisk test"]["status"], "KILLED TWICE")

    def test_a_killed_step_can_pass_on_the_serial_retry(self):
        def bazel(folder, log, *words, **options):
            if "query" in words:
                return mock.Mock(stdout="x_test rule //a:b\n", returncode=0)
            self.assertEqual(words.count("--jobs=1"), 1)
            if not Path(log.name).stat().st_size:
                print("failed: (Killed)", file=log, flush=True)
                return mock.Mock(returncode=1)
            event = {"id": {"testSummary": {"label": "//a:b"}}, "testSummary": {"overallStatus": "PASSED"}}
            Path(folder, "events.json").write_text(json.dumps(event) + "\n")
            return mock.Mock(returncode=0)

        with tempfile.TemporaryDirectory() as work, mock.patch.object(projects.subprocess, "run"):
            Path(work, "results").mkdir()
            with mock.patch.object(projects, "bazel", side_effect=bazel) as called:
                found = projects.build(work, Path(work), Path(work), "x", serial=True)
        self.assertEqual(called.call_count, 3)
        self.assertEqual(found["//a:b"]["status"], "PASSED")
        self.assertEqual(found[projects.TWICE], {"status": "DONE"})
        self.assertNotIn("bazelisk test", found)

    def test_the_groups_count_the_time_of_upstream_builds_that_run_again(self):
        listed = [{"repository": name, "commit": "a"} for name in ("a/a", "b/b", "c/c")]
        made = {"script": "one"}
        kept = {
            item["repository"]: {"commit": "a", "whole": True, "seconds": seconds}
            for item, seconds in zip(listed, ([40, 1], [1, 20], [1, 15]))
        }
        before = {"made from": made, "projects": kept}

        def divided(now=made, fresh=False):
            return [[n for n, _ in group] for group in projects.parts(2, before, now, fresh)]

        with mock.patch.object(projects, "listed", return_value=listed):
            self.assertEqual(divided(), [[1], [2, 0]])
            self.assertEqual(divided(fresh=True), [[0], [1, 2]])
            self.assertEqual(divided({"script": "two"}), [[0], [1, 2]])
            kept["a/a"].update({"whole": False, "retry seconds": 2})
            self.assertEqual(divided(), [[1], [2, 0]])
            self.assertEqual(divided(fresh=True), [[0], [1, 2]])
            listed[0]["commit"] = "b"
            self.assertEqual(divided(), [[0], [1, 2]])

    def test_a_partial_retry_preserves_the_time_of_a_full_upstream_build(self):
        project = {"repository": "x/y", "commit": "c"}
        built = {"//a:b": {"status": "BUILT"}}
        failed = {"//a:c": {"status": "FAILED"}}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(projects, "HERE", Path(folder)):
            Path(folder, "projects.json").write_text(json.dumps([project]))
            run = Path(folder, "run")
            run.mkdir()
            (run / "made-from.json").write_text("{}")
            result = {**project, "upstream": {**built, **failed}, "ours": built, "upstream seconds": 80, "ours seconds": 30}
            (run / "0.json").write_text(json.dumps(result))
            self.keep(run, "1")
            result.update({"again": projects.NOT_ALL, "kept": {"BUILT": ["//a:b"], "PASSED": [], "runs": ["1"]}})
            result.update({"upstream": failed, "upstream seconds": 2, "ours seconds": 29})
            (run / "0.json").write_text(json.dumps(result))
            self.keep(run, "2")
            kept = projects.kept_results()["projects"]["x/y"]
            self.assertEqual(kept["seconds"], [80, 29])
            self.assertEqual(kept["retry seconds"], 2)
            # Both a fallback and a requested full build must clear that retry time on their own.
            timings = Path(folder, "projects-upstream.json")
            partial = timings.read_bytes()
            result.update({"upstream": {**built, **failed}, "upstream seconds": 81})
            (run / "0.json").write_text(json.dumps(result))
            self.keep(run, "3")
            kept = projects.kept_results()["projects"]["x/y"]
            self.assertEqual(kept["seconds"], [81, 29])
            self.assertNotIn("retry seconds", kept)
            timings.write_bytes(partial)
            result.pop("kept")
            result.update({"again": "asked for", "upstream": built, "upstream seconds": 72})
            (run / "0.json").write_text(json.dumps(result))
            self.keep(run, "4")
            kept = projects.kept_results()["projects"]["x/y"]
            self.assertEqual(kept["seconds"], [72, 29])
            self.assertNotIn("retry seconds", kept)

    def test_what_counts_in_the_upstream_script_identity(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, USE_BAZEL_VERSION="9"):
            tree = Path(folder)
            (tree / ".git").mkdir()
            (tree / ".git/HEAD").write_text("commit")
            (tree / "rattle/build").mkdir(parents=True)
            (tree / "rattle/build/rattle").write_bytes(b"compiler")
            before = projects.made_from(tree)
            for name, other in (
                ("SERIAL", ("x/y",)),
                ("build_unknown", projects.build),
                ("patch", projects.fetch),
                ("run_project", projects.build),
                ("note_not_run", projects.fetch),
                ("NOT_RUN", "left out"),
                ("BROKE_OFF", 99),
            ):
                with self.subTest(name=name), mock.patch.object(projects, name, other):
                    self.assertNotEqual(before["script"], projects.made_from(tree)["script"])

    def test_what_was_killed_has_a_second_build(self):
        killed, left = "failed: (Killed)", "failed: (Exit 1)"
        for query, builds, status in [
            (0, [(killed, 1), (left, 3)], "EXIT CODE 3"),
            (0, [(killed, 1), (killed, 3)], "KILLED TWICE"),
            (0, [(killed, 124), (killed, 124)], "KILLED TWICE"),
            (0, [("Server terminated abruptly", 37), (left, 1)], "EXIT CODE 1"),
            (0, [("Server terminated abruptly", 37)] * 2, "KILLED TWICE"),
            (3, [(left, 1)], "EXIT CODE 1"),
        ]:
            ended = [("", mock.Mock(stdout="x_test rule //a:b\n", returncode=query))]
            ended += [(said, mock.Mock(returncode=code)) for said, code in builds]

            def bazel(folder, log, *words, ended=ended, **options):
                said, result = ended.pop(0)
                print(said, file=log, flush=True)
                return result

            with tempfile.TemporaryDirectory() as work, mock.patch.object(projects.subprocess, "run"):
                Path(work, "results").mkdir()
                with mock.patch.object(projects, "bazel", side_effect=bazel) as called:
                    found = projects.build(work, Path(work), Path(work), "x")
            self.assertEqual((ended, found["bazelisk test"]["status"]), ([], status))
            self.assertEqual("--jobs=1" in called.call_args.args, len(builds) == 2)
            self.assertIn(f"--flaky_test_attempts={projects.TRIES}", called.call_args.args)
            self.assertEqual(projects.TWICE in found, len(builds) == 2)
            self.assertEqual(found.get("bazelisk query"), {"status": "EXIT CODE 3"} if query else None)

    def test_the_library_after_a_second_build(self):
        good = {"//a:b": {"status": "BUILT"}, "//a:t": {"status": "PASSED"}}
        retry = {projects.TWICE: {"status": "DONE"}}
        for results, expected in [
            (good, True),
            ({**good, **retry}, True),
            ({**good, **retry, "//a:t": {"status": "NO RESULT"}}, False),
            ({**good, **retry, "bazelisk test": {"status": "KILLED TWICE"}}, False),
            ({**good, **retry, "bazelisk query": {"status": "EXIT CODE 3"}}, False),
            (retry, False),
            ({}, False),
        ]:
            with (
                self.subTest(results=results),
                tempfile.TemporaryDirectory() as folder,
                mock.patch.object(projects, "build", return_value=results),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                work = Path(folder)
                (work / "rattle/tests/outside").mkdir(parents=True)
                self.assertIs(projects.build_library("ours", work, work), expected)

    def test_a_project_is_fetched_again_if_github_does_not_answer(self):
        silent = subprocess.CalledProcessError(128, "git")
        for answers, tries in [([None], 1), ([silent, None], 2), ([silent, silent], 2)]:
            left = list(answers)

            def run(words, left=left, **options):
                if "fetch" in words and (answer := left.pop(0)):
                    raise answer

            with tempfile.TemporaryDirectory() as work, mock.patch.object(projects.time, "sleep") as slept:
                failed = contextlib.nullcontext() if answers[-1] is None else self.assertRaises(type(silent))
                with failed, mock.patch.object(projects.subprocess, "run", side_effect=run):
                    projects.fetch({"repository": "x/y", "commit": "0" * 40}, Path(work, "project"))
            self.assertEqual((left, slept.call_count), ([], tries - 1))

    def test_the_largest_process(self):
        with tempfile.TemporaryDirectory() as proc:
            for number, (kept, swapped, words) in enumerate([(2, 0, "a"), (1, 4, "rattle\0build\0"), (3, 1, "b")], 1):
                Path(proc, str(number)).mkdir()
                status = f"Name:\tx\nVmPeak:\t99999999 kB\nVmRSS:\t{kept << 20} kB\nVmSwap:\t{swapped << 20} kB\n"
                Path(proc, str(number), "status").write_text(status)
                Path(proc, str(number), "cmdline").write_text(words)
            Path(proc, "4").mkdir()  # it ends while we look
            Path(proc, "5").mkdir()  # one of the kernel's own
            Path(proc, "5", "status").write_text("Name:\tkthreadd\n")
            Path(proc, "5", "cmdline").write_text("")
            found = measure.processes(proc)
            self.assertEqual((len(found), measure.said(max(found))), (3, "5.0 GiB: rattle build"))

    def test_one_hash_under_any_settings_of_git(self):
        def printed(quoting):
            settings = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": quoting}
            return subprocess.run(
                [CI / "compiler-inputs"], env={**os.environ, **settings}, cwd=CI, check=True, capture_output=True
            ).stdout

        self.assertEqual(printed("true"), printed("false"))

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_only_a_trial_takes_what_an_earlier_run_of_ours_built(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        found = {}
        for case, words, repository, text in (
            ("ours", ["trial"], 1, b"right"),
            ("a run of all tests", ["finished"], 1, b"right"),
            ("its comparison", [], 1, b"right"),
            ("a release", ["release"], 1, b"right"),
            ("an outside pull request's", ["trial"], 2, b"right"),
            ("damaged", ["trial"], 1, b"stale"),
        ):
            with tempfile.TemporaryDirectory() as folder:
                checkout, gh = Path(folder, "checkout"), Path(folder, "gh")
                (checkout / "rattle").mkdir(parents=True)
                (checkout / "rattle/a.rt").write_text("fn main() {}")
                for command in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "--message", "first"]):
                    subprocess.run([*git, *command], cwd=checkout, check=True)
                kept = Path(folder, "7.zip")
                with zipfile.ZipFile(kept, "w") as file:
                    file.writestr("rattle", text)
                digest = hashlib.sha256(kept.read_bytes() if text == b"right" else b"").hexdigest()
                run = {"head_repository_id": repository, "repository_id": 1, "id": 70}
                artifact = {"id": 7, "digest": f"sha256:{digest}", "expired": False, "workflow_run": run}
                Path(folder, "list").write_text(json.dumps({"artifacts": [{**artifact, "id": 6, "expired": True}, artifact]}))
                gh.write_text(f"""#!/bin/bash
case "$1 $2" in
  "release view") echo rattle-last ;;
  *artifacts/7/zip) cat "{folder}/7.zip" ;;
  *artifacts\\?name=rattle-*) cat "{folder}/list" ;;
  *) exit 1 ;;
esac
""")
                gh.chmod(0o755)
                settings = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b"}
                done = subprocess.run(["bash", CI / "get-compiler", checkout, *words], env=settings, capture_output=True, text=True)
                program = checkout / "rattle/build/rattle"
                found[case] = done.returncode == 0 and os.access(program, os.X_OK) and program.read_bytes() == b"right"
                self.assertNotEqual(found[case], "with rattle-last" in done.stdout, done.stdout + done.stderr)
        self.assertEqual([case for case, taken in found.items() if taken], ["ours"])

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_a_run_of_all_tests_takes_a_finished_compiler_without_running_it(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        for case, words, members, taken in (
            ("finished", ["finished"], {"rattle": "ours", "built-with": "rattle-old\n"}, True),
            ("built with an older one", ["finished"], {"rattle": "ours", "built-with": "rattle-older\n"}, False),
            ("with two of one name", ["finished"], [("rattle", "ours"), ("rattle", "x"), ("built-with", "rattle-old\n")], False),
            (
                "with other files",
                ["finished"],
                {"rattle": "ours", "built-with": "rattle-old\n", "antt": "x", "kept/image": "x"},
                True,
            ),
            ("without the name of what built it", ["finished"], {"rattle": "ours"}, False),
            ("built with one that isn't published", ["finished"], {"rattle": "ours", "built-with": "rattle-x\n"}, False),
            ("built with two", ["finished"], {"rattle": "ours", "built-with": "rattle-old\nrattle-new\n"}, False),
            ("the comparison", ["", "rattle-old"], {"rattle": "ours", "built-with": "rattle-old\n"}, False),
            ("compared with one that isn't published", ["", "rattle-x"], {}, None),
            ("compared with an older one", ["", "rattle-older"], {}, None),
        ):
            with self.subTest(case), tempfile.TemporaryDirectory() as folder:
                checkout, gh, zipped = Path(folder, "checkout"), Path(folder, "gh"), Path(folder, "7.zip")
                (checkout / "rattle").mkdir(parents=True)
                (checkout / "rattle/a.rt").write_text("fn main() {}")
                for command in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "--message", "first"]):
                    subprocess.run([*git, *command], cwd=checkout, check=True)
                with warnings.catch_warnings(), zipfile.ZipFile(zipped, "w") as file:
                    warnings.simplefilter("ignore")
                    for name, text in members.items() if isinstance(members, dict) else members:
                        file.writestr(name, text)
                run = {"head_repository_id": 1, "repository_id": 1, "id": 70}
                digest = hashlib.sha256(zipped.read_bytes()).hexdigest()
                listed = {"artifacts": [{"id": 7, "digest": f"sha256:{digest}", "expired": False, "workflow_run": run}]}
                Path(folder, "list").write_text(json.dumps(listed))
                gh.write_text(f"""#!/bin/bash
case "$1 $2" in
  "release view") printf 'rattle-older\\nrattle-old\\nrattle-new\\n' ;;
  *artifacts/7/zip) cat "{zipped}" ;;
  *artifacts\\?name=*) echo "$2" >> "{folder}/asked"; cat "{folder}/list" ;;
  *) exit 1 ;;
esac
""")
                gh.chmod(0o755)
                settings = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b"}
                done = subprocess.run(["bash", CI / "get-compiler", checkout, *words], env=settings, capture_output=True, text=True)
                build, asked = checkout / "rattle/build", Path(folder, "asked")
                self.assertEqual((build / "taken").exists(), bool(taken), done.stdout + done.stderr)
                self.assertEqual("Building" in done.stdout, taken is False)
                self.assertFalse((build / "antt").exists() or (build / "kept/image").exists())
                # It asks for the compiler and for nothing else, and the comparison asks for nothing.
                names = re.findall(r"name=([a-z]+)-", asked.read_text()) if asked.exists() else []
                self.assertEqual(names, ["rattle"] if words == ["finished"] else [])
                if taken:
                    self.assertEqual((done.returncode, (build / "rattle").read_text()), (0, "ours"))
                    self.assertFalse(os.access(build / "rattle", os.X_OK))
                elif taken is False:
                    self.assertEqual((build / "built-with").read_text(), (words[1:] or ["rattle-new"])[0] + "\n")

    def test_a_file_that_is_too_large_is_not_unpacked(self):
        with io.BytesIO() as packed, tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as file:
                file.writestr("rattle", bytes(1001))
            content = packed.getvalue()
            artifact = {"id": 7, "digest": f"sha256:{hashlib.sha256(content).hexdigest()}"}
            for largest, good in ((1001, True), (1000, False)):
                patches = mock.patch.object(earlier, "get", lambda _: content), mock.patch.object(earlier, "LARGEST", largest)
                with patches[0], patches[1], contextlib.nullcontext() if good else self.assertRaises(ValueError):
                    earlier.fetch(artifact, folder, "rattle")
                self.assertEqual(Path(folder, "rattle").exists(), good)
                Path(folder, "rattle").unlink(missing_ok=True)

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_a_job_takes_only_the_compiler_that_the_first_one_named(self):
        def plain(folder):
            (folder / "rattle").write_text("ours")

        def link(folder):
            (folder.parent / "other").write_text("ours")
            (folder / "rattle").symlink_to(folder.parent / "other")

        def package(folder):
            plain(folder)
            (folder / "x").mkdir()
            (folder / "x/BUILD.bazel").touch()

        def hidden(folder):
            plain(folder)
            (folder / ".bazelrc").touch()

        def with_antt(folder):
            plain(folder)
            (folder / "antt").write_text("antt")

        cases = {
            "ours": (plain, "ours", True),
            "another": (plain, "another", False),
            "none named": (plain, None, False),
            "a link": (link, "ours", False),
            "a package beside it": (package, "ours", False),
            "a hidden file beside it": (hidden, "ours", False),
            "a folder": (lambda folder: (folder / "rattle").mkdir(), "ours", False),
            "nothing": (lambda folder: None, "", False),
            "AnTT beside it": (with_antt, "ours", False),
        }
        for case, (fill, named, good) in cases.items():
            with self.subTest(case), tempfile.TemporaryDirectory() as folder:
                script, unpacked = Path(folder, "tools/ci/take-compiler"), Path(folder, "compiler")
                script.parent.mkdir(parents=True)
                shutil.copy(CI / "take-compiler", script.parent)
                unpacked.mkdir()
                fill(unpacked)
                digest = "" if named is None else hashlib.sha256(named.encode()).hexdigest()
                done = subprocess.run([script, "compiler"], cwd=folder, env={**os.environ, "SHA256": digest}, capture_output=True)
                self.assertEqual(done.returncode == 0, good, done.stderr)
                taken = Path(folder, "rattle/build").glob("*")
                self.assertEqual([it.name for it in taken], ["rattle"] if good else [])

    @unittest.skipUnless(shutil.which("zstd") and shutil.which("sha256sum"), "GitHub's machines have both")
    def test_another_compiler_under_a_commits_name_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            checkout, release, gh = Path(folder, "checkout"), Path(folder, "release"), Path(folder, "gh")
            for path in (checkout / "rattle", release):
                path.mkdir(parents=True)
            (checkout / "rattle/a.rt").write_text("fn main() {}")
            git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
            for words in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "--message", "first"]):
                subprocess.run([*git, *words], cwd=checkout, check=True)
            name = (
                "rattle-"
                + subprocess.run([CI / "compiler-inputs"], cwd=checkout, check=True, capture_output=True, text=True).stdout.strip()
            )
            gh.write_text(f"""#!/bin/bash
cd "{checkout}/rattle"
case $2 in
  view) echo {name} ;;
  download) cp "{release}/${{@: -1}}" "${{@: -3:1}}" ;;
esac
""")
            gh.chmod(0o755)
            command = ["bash", CI / "get-compiler", checkout]
            settings = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b"}
            (release / f"{name}.sha256").write_text(f"{hashlib.sha256(b'right').hexdigest()}  rattle  first\n")
            for text, passes in ((b"right", True), (b"stale", False)):
                packed = subprocess.run(["zstd", "-c"], input=text, check=True, capture_output=True).stdout
                (release / f"{name}.zst").write_bytes(packed)
                done = subprocess.run(command, env=settings, capture_output=True, text=True)
                self.assertEqual(done.returncode == 0, passes, done.stdout + done.stderr)
            self.assertIn("build/rattle: FAILED", done.stdout)

    def test_an_edit_behind_a_link_or_to_bazels_settings_makes_another_image(self):
        hashes = set()
        with tempfile.TemporaryDirectory() as folder:
            link, file = Path(folder, "rattle/bootstrap/image/memory.rs"), Path(folder, "rattle/third_party/x/memory.rs")
            for path in (link, file):
                path.parent.mkdir(parents=True)
            link.symlink_to("../../third_party/x/memory.rs")
            git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "--quiet"], cwd=folder, check=True)
            settings = [Path(folder, "rattle", name) for name in (".bazelrc", ".bazelversion", "MODULE.bazel", "MODULE.bazel.lock")]
            for edited in (file, *settings):
                edited.write_text("old")
            for text, edited in enumerate((file, file, *settings)):
                edited.write_text(str(text))
                subprocess.run([*git, "add", "."], cwd=folder, check=True)
                subprocess.run([*git, "commit", "--quiet", "--message", "one"], cwd=folder, check=True)
                command = [CI / "compiler-inputs", "image"]
                hashes.add(subprocess.run(command, cwd=folder, check=True, capture_output=True).stdout)
        self.assertEqual(len(hashes), 6)

    def test_an_edit_of_the_facade_changes_the_image_but_leaves_bazels_antt_alone(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([*git, "init", "--quiet"], cwd=folder, check=True)

            def inputs(kind):
                return subprocess.run([CI / "compiler-inputs", kind], cwd=folder, check=True, capture_output=True).stdout

            def edit(name):
                file = Path(folder, name)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("an edit")
                subprocess.run([*git, "add", "."], cwd=folder, check=True)
                subprocess.run([*git, "commit", "--quiet", "--message", "edit"], cwd=folder, check=True)

            edit("antt/crates/antt/src/main.rs")
            image, antt = inputs("image"), inputs("antt")
            compiler = inputs("")
            workflow = (CI.parents[1] / ".github/workflows/compiler.yml").read_text(encoding="utf-8")
            paths = workflow.partition("paths: [")[2].partition("]")[0]
            filters = [entry.strip().strip('"') for entry in paths.split(",")]
            # The last matching entry wins. Files of the prover can include
            # Markdown, even though ordinary documentation needs no compiler.
            for name in ("rattle-run", "verdict.sh", "bootstrap/seed", "**/tests/**", "bootstrap/recheck/**"):
                self.assertLess(filters.index("rattle/**"), filters.index(f"!rattle/{name}"))
            self.assertLess(filters.index("antt/**"), filters.index("!**.md"))
            for subtree in ("crates", "kernels"):
                for name in ("src", "prelude"):
                    self.assertLess(filters.index("!**.md"), filters.index(f"antt/{subtree}/**/{name}/**"))
            for name in (
                "rattle/rattle-run",
                "rattle/verdict.sh",
                "rattle/bootstrap/seed",
                "rattle/bootstrap/recheck/BUILD.bazel",
                "rattle/tests/library/BUILD.bazel",
                "rattle/compiler/cli/tests/recursion/BUILD.bazel",
            ):
                edit(name)
                self.assertEqual(inputs(""), compiler, name)
                self.assertEqual(inputs("image"), image, name)
                self.assertEqual(inputs("antt"), antt, name)
            for name in ("rattle/compiler/rattle-run", "rattle/verdictXsh", "rattle/compiler/cli/rattle/src/lib.rt"):
                edit(name)
                self.assertNotEqual(inputs(""), compiler, name)
                compiler = inputs("")
            for name in ("rattle/compiler/antt-facade/src/check.rs", "rattle/bootstrap/steps.sh"):
                edit(name)
                self.assertEqual(inputs("antt"), antt)
                self.assertNotEqual(inputs("image"), image)
                image = inputs("image")
            for name in (
                "antt/crates/antt-elab/src/lib.rs",
                "antt/crates/antt-elab/src/notes.md",
                "antt/crates/antt-elab/prelude/generate.py",
                "antt/kernels/judge/src/nested/tool.sh",
                "antt/Cargo.lock",
                ".cargo/config.toml",
                "rattle/.bazelrc",
                "rattle/bazel/antt.BUILD.bazel",
                "rattle/bazel/antt_src.bzl",
                "rattle/bazel/rust.bzl",
                "rattle/MODULE.bazel.lock",
            ):
                compiler = inputs("")
                edit(name)
                self.assertNotEqual(inputs("antt"), antt, name)
                self.assertNotEqual(inputs("image"), image, name)
                self.assertNotEqual(inputs(""), compiler, name)
                image, antt = inputs("image"), inputs("antt")
            parent = Path(folder, "rattle/antt")
            parent.mkdir()

            def refused(part):
                for kind in ("", "image", "antt"):
                    done = subprocess.run([CI / "compiler-inputs", kind], cwd=folder, capture_output=True)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertFalse(done.stdout)
                    self.assertIn(f"rattle/antt{part}".encode(), done.stderr)
                    self.assertNotIn(b"fatal:", done.stderr)

            for part in ("lib", "port"):
                link = parent / part
                edit(f"rattle/antt/{part}")
                refused(f"/{part}")
                link.unlink()
                link.symlink_to(f"../../antt/{part}")
                edit(f"other/{part}/not-yet")
                refused(f"/{part}")
                edit(f"antt/{part}/first.antt")
                self.assertNotEqual(inputs("antt"), antt)
                self.assertNotEqual(inputs("image"), image)
                image, antt, compiler = inputs("image"), inputs("antt"), inputs("")
                edit(f"antt/{part}/second.antt")
                self.assertEqual(inputs("antt"), antt)
                self.assertEqual(inputs("image"), image)
                self.assertNotEqual(inputs(""), compiler)
                compiler = inputs("")
                edit(f"antt/{part}/README.md")
                self.assertEqual(inputs("antt"), antt)
                self.assertEqual(inputs("image"), image)
                self.assertEqual(inputs(""), compiler)
                link.unlink()
                link.symlink_to(f"../../other/{part}")
                edit(f"other/{part}/first.antt")
                refused(f"/{part}")
                link.unlink()
                link.symlink_to(f"../../antt/{part}")

            for part in ("lib", "port"):
                (parent / part).unlink()
            parent.rmdir()
            parent.symlink_to("../other")
            edit("other/lib/second.antt")
            refused("")

            for args in (["annt"], ["image", "antt"]):
                done = subprocess.run([CI / "compiler-inputs", *args], cwd=folder, capture_output=True)
                self.assertEqual(done.returncode, 2)
                self.assertFalse(done.stdout)

    def test_a_pinned_seed_makes_no_other_compiler(self):
        hashes = []
        with tempfile.TemporaryDirectory() as folder:
            script, seed = Path(folder, "rattle/bootstrap/seed.sh"), Path(folder, "rattle/bootstrap/seed")
            script.parent.mkdir(parents=True)
            git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "--quiet"], cwd=folder, check=True)
            for edited, text in ((script, "old"), (seed, "one"), (seed, "two"), (script, "new")):
                edited.write_text(text)
                subprocess.run([*git, "add", "."], cwd=folder, check=True)
                subprocess.run([*git, "commit", "--quiet", "--message", "one"], cwd=folder, check=True)
                hashes.append(subprocess.run([CI / "compiler-inputs"], cwd=folder, check=True, capture_output=True).stdout)
        self.assertEqual([it == hashes[0] for it in hashes], [True, True, True, False])

    def test_only_a_run_of_named_targets_automatically_uses_the_trial_folder(self):
        rule = {"name": "//a:a_test", "ruleClass": "a_test", "attribute": []}
        with tempfile.TemporaryDirectory() as folder:
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(folder)
            Path("build").mkdir()
            Path("build/antt").touch()
            Path("build/checked").mkdir()
            changed = {"RATTLE": Path(folder), "COMPILERS": (), "LONG": (), "NEED_MODULES": set(), "features": set}
            changed["compilers_below"] = lambda _: []
            changed["all_targets"] = lambda _: {rule["name"]: rule}
            for part, named, wanted in (
                (1, [], []),
                (1, [rule["name"]], ["--define=checked=keep"]),
                ("rest", [rule["name"]], []),
                (1, ["--define=checked=targets", rule["name"]], ["--define=checked=targets"]),
            ):
                run = mock.Mock(return_value=mock.Mock(returncode=0))
                patches = mock.patch.multiple(tests, **changed), mock.patch.object(tests.subprocess, "run", run)
                with patches[0], patches[1], contextlib.redirect_stdout(io.StringIO()):
                    tests.main(part, 1, *named)
                self.assertNotIn("--define=proof_times=on", run.call_args.args[0])
                # Bazel finds AnTT as another job compiled it (kept_antt.py), so no run says which one to take.
                self.assertFalse([arg for arg in run.call_args.args[0] if arg.startswith("--//bazel:antt=")])
                modes = [arg for arg in run.call_args.args[0] if arg.startswith("--define=checked=")]
                self.assertEqual(modes, wanted)
                costs = Path(f"proofs-{part}.json.gz")
                self.assertEqual(costs.exists(), part == 1)
                if costs.exists():
                    found = json.loads(gzip.decompress(costs.read_bytes()))
                    self.assertIn("kinds", found)
                    self.assertEqual("outputs" in found, not named)
                    costs.unlink()

            # A run that is to say where the time of its proofs goes says so to Bazel. A workflow has "" if nobody asked.
            for asked in ("on", ""):
                run = mock.Mock(return_value=mock.Mock(returncode=0))
                patches = mock.patch.multiple(tests, **changed), mock.patch.object(tests.subprocess, "run", run)
                asking = mock.patch.dict(os.environ, PROOF_TIMES=asked)
                with patches[0], patches[1], asking, contextlib.redirect_stdout(io.StringIO()):
                    tests.main(1, 1)
                self.assertEqual("--define=proof_times=on" in run.call_args.args[0], asked == "on")

            # A machine out of threads still has to run the test and report its result, even a missing one.
            passed = {"id": {"testSummary": {"label": rule["name"]}}, "testSummary": {"overallStatus": "PASSED"}}
            for events, status in (([], "NO RESULT"), ([passed], "PASSED")):
                with (
                    mock.patch.multiple(tests, **changed),
                    mock.patch.object(tests, "all_events", return_value=events),
                    mock.patch.object(tests.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
                    mock.patch.object(proof_costs, "Watch", side_effect=RuntimeError("no threads")),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                ):
                    self.assertIs(tests.main(1, 1, rule["name"]), status != "PASSED")
                run.assert_called_once()
                self.assertIn("no threads", said.getvalue())
                result = json.loads(Path("results-1-of-1.json").read_text(encoding="utf-8"))
                self.assertEqual(result[rule["name"]]["status"], status)

    def test_the_jobs_that_ask_for_proofs_keep_their_times(self):
        workflow = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        for name in ("trial", "test", "macos-std", "arm64"):
            job = re.split(r"^  [\w-]+:$", workflow.split(f"\n  {name}:\n")[1], maxsplit=1, flags=re.MULTILINE)[0]
            # The last job unpacks what all numbered parts keep into one folder, so each of them names its own files.
            part = "${{ matrix.part }}" if name == "test" else "*"
            self.assertIn(f"profile-{part}.gz\n            proofs-{part}.json.gz", job, name)

    def test_profiling_keeps_its_own_proofs(self):
        with tempfile.TemporaryDirectory() as folder:
            for file in ("build/rattle", "bazel/checked.sh"):
                p = Path(folder, file)
                p.parent.mkdir()
                p.write_bytes(b"x")

            def name(options):
                with mock.patch.dict(os.environ, TARGETS=options + " //compiler/resolve"):
                    return kept_proofs.name(Path(folder))

            plain = f"checked-{hashlib.sha256(b'xx').hexdigest()}"
            on, off = "--define=proof_times=on", "--define=proof_times=off"
            self.assertEqual(name(""), plain)
            self.assertEqual(name(on), plain + "-timed")
            self.assertEqual(name(f"{on} {off}"), plain)
            self.assertEqual(name(f"{off}\t{on}"), plain + "-timed")
            for asked, suffix in (("on", "-timed"), ("", "")):  # a full run has no targets
                with mock.patch.dict(os.environ, PROOF_TIMES=asked):
                    self.assertEqual(name(""), plain + suffix)

    def test_only_the_parts_can_say_where_the_time_of_proofs_goes(self):
        """The jobs for ARM64 and macOS stay as they are, with the archives of ordinary runs."""
        workflow = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn("proof_times:\n        description: on, if ", workflow)
        asked = "PROOF_TIMES: ${{ inputs.proof_times }}\n"
        self.assertEqual(workflow.count("proof_times"), 3)
        self.assertEqual(workflow.count(asked), 2)
        parts = workflow.split("\n  test:\n")[1].split("\n    steps:\n")[0]
        self.assertIn(f"\n    env:\n      {asked}", parts)
        # And the step that looks for the library that these parts would take.
        looking = workflow.split("- name: Look for library proofs from a full run of a commit in main\n")[1].split("      - name:")[
            0
        ]
        self.assertIn(asked, looking)

    def test_only_parts_that_share_leave_out_module_files(self):
        """And they ask for it in shares.py alone, which has another part make the files. Trials, main and releases have all."""
        said = subprocess.check_output(
            ["git", "grep", "-lE", "define[= ]unfiled", "--", ".github", "tools", "rattle"], cwd=CI.parents[1]
        )
        tests = [f"tools/dev/{name}.py" for name in ("check_kept", "test_ci", "test_on_github", "test_shares")]
        # checked.bzl reads the option, and caches.sh has it in a message. So no config of Bazel's sets it.
        named = ["rattle/bazel/checked.bzl", "rattle/bootstrap/recheck/caches.sh", "tools/ci/shares.py", "tools/ci/tests.py"]
        self.assertEqual(said.decode().split(), named + tests)
        # And tests.py names it once, to refuse it from a caller.
        named = re.findall(r"define=unfiled=?(.?)", (CI / "tests.py").read_text(encoding="utf-8"))
        self.assertEqual(named, ['"'])
        for script in ("shares", "tests"):
            text = (CI / f"{script}.py").read_text(encoding="utf-8")
            self.assertEqual(text.count("unfiled(part, parts)"), {"shares": 2, "tests": 1}[script])

    def test_whoever_reads_module_files_looks_whether_there_are_any(self):
        rattle = CI.parents[1] / "rattle"
        facade = (rattle / "compiler/antt-facade/src/check/no_files.rs").read_text(encoding="utf-8")
        mark = re.search(r'const MARK: &str = "([^"]+)";', facade)[1]
        for reader in (
            "verdict.sh",
            "bootstrap/recheck/caches.sh",
            "bootstrap/recheck/session.sh",
            "tests/programs/variants.sh",
            "tests/verdict/names.sh",
        ):
            self.assertRegex((rattle / reader).read_text(encoding="utf-8"), rf"(/|-name ){mark}\b", reader)

    @unittest.skipUnless(shutil.which("zstd"), "GitHub's machines have it")
    def test_a_trial_takes_the_proofs_that_an_earlier_one_kept(self):
        first, second, third = ("a" * 64, "b" * 64, "c" * 64)
        core, std, alloc = (f"library/{it}/{it}.theorem" for it in ("core", "std", "alloc"))
        kept = []  # GitHub's artifacts, the newest first, each with its content

        def keep(number, content, repository=1, digest=None, compiler=False):
            with io.BytesIO() as packed:
                with zipfile.ZipFile(packed, "w") as file:
                    file.writestr("checked.tar.zst", content)
                content = packed.getvalue()
            run = {"id": number, "head_sha": f"commit{number}", "head_repository_id": repository, "repository_id": 1}
            digest = digest or f"sha256:{hashlib.sha256(content).hexdigest()}"
            # These are so small that two with other proofs can have one size, but for the number.
            about = {"digest": digest, "expired": False, "size_in_bytes": len(content) + number, "workflow_run": run}
            kept.insert(0, ({"id": len(kept), "compiler": compiler, **about}, content))

        def trial(number, taken=(), made=(), silent="", targets="//library/core", saves=("name", "compiler")):
            """One trial with the same compiler, whose Bazel takes or makes these steps. GitHub may not answer some requests."""
            with tempfile.TemporaryDirectory() as folder:
                rattle, output, summary = (Path(folder, it) for it in ("rattle", "output", "summary"))
                for file in ("build/rattle", "bazel/checked.sh"):
                    (rattle / file).parent.mkdir(parents=True)
                    (rattle / file).write_text("x")
                name = f"checked-{hashlib.sha256(b'xx').hexdigest()}"
                answers = {}
                for suffix in ("", "-compiler"):
                    found = [it for it, _ in kept if it["compiler"] == bool(suffix)]
                    answers[f"artifacts?name={name}{suffix}&per_page=100"] = json.dumps({"artifacts": found})
                answers |= {f"artifacts/{it['id']}/zip": content for it, content in kept}
                settings = {"GITHUB_STEP_SUMMARY": str(summary), "GITHUB_OUTPUT": str(output), "TARGETS": targets}

                def get(path):
                    if silent and path.endswith(silent):
                        raise subprocess.CalledProcessError(1, "gh")
                    return answers[path]

                patches = mock.patch.dict(os.environ, settings), mock.patch.object(earlier, "get", get)
                with patches[0], patches[1], contextlib.redirect_stdout(io.StringIO()):
                    kept_proofs.get(rattle)
                    there = {file.stem: file.read_text() for file in (rattle / "build/checked").iterdir()}
                    for word, steps in (("taken", taken), ("tar", made)):
                        for key, step in steps:
                            record = rattle / f"bazel-out/k8/bin/{step}.record"
                            record.mkdir(parents=True)
                            (record / f"{key}.{word}").write_text(f"{step} of {number}")
                    # A separate step may have been interrupted before it could publish its archive.
                    unfinished = rattle / "bazel-out/k8/bin/library/unfinished.record"
                    unfinished.mkdir(parents=True)
                    (unfinished / "packing").write_bytes(b"partial")
                    (unfinished / "unfinished.tar").write_bytes(b"partial")
                    (unfinished / ("d" * 64 + ".tar")).symlink_to("packing")
                    kept_proofs.pack(rattle)
                expected = ""
                if "name" in saves and any(not step.startswith("compiler/") for _, step in made):
                    expected += f"name={name}\n"
                    keep(number, (rattle / "build/checked-proofs/checked.tar.zst").read_bytes())
                if "compiler" in saves and any(step.startswith("compiler/") for _, step in made):
                    expected += f"compiler={name}-compiler\n"
                    keep(number, (rattle / "build/checked-compiler/checked.tar.zst").read_bytes(), compiler=True)
                self.assertEqual(output.read_text() if output.exists() else "", expected)
                return there, summary.read_text()

        there, said = trial(1, made=[(first, core), (second, std)])
        self.assertEqual(there, {})
        self.assertIn("0 steps taken, 2 made", said)
        there, said = trial(2, [(first, core)], [(third, alloc)])
        self.assertEqual(there, {first: f"{core} of 1", second: f"{std} of 1"})
        self.assertIn(f"- from run 1 at commit1: {core}\n", said)
        # Each run keeps only its own, and all of them are found.
        there, said = trial(3, [(first, core), (third, alloc)])
        self.assertEqual(there.keys(), {first, second, third})
        self.assertIn(f"- from run 1 at commit1: {core}\n- from run 2 at commit2: {alloc}\n", said)
        # What Bazel's step refuses is made again, and then the newer one counts.
        there, said = trial(4, made=[(second, std)])
        self.assertIn(f"refused: {std}\n", said)
        there, said = trial(5, [(second, std)])
        self.assertEqual(there[second], f"{std} of 4")
        self.assertIn(f"- from run 4 at commit4: {std}\n", said)

        # Nothing that GitHub doesn't answer makes a trial red.
        there, said = trial(6, silent="per_page=100")
        self.assertEqual(there, {})
        self.assertIn("GitHub doesn't say what was kept under checked-", said)
        there, said = trial(6, silent="/zip")
        self.assertEqual(there, {})
        self.assertIn("What run 1 kept is refused: ", said)

        whole = there = trial(6)[0]
        self.assertEqual(there.keys(), {first, second, third})
        with tempfile.TemporaryDirectory() as folder:
            for case in ("a link", "a name that leaves the folder", "cut", "another digest", "from a fork"):
                with self.subTest(case):
                    planted, archive = tarfile.TarInfo("d" * 64 + ".tar"), Path(folder, "archive")
                    if case == "a link":
                        planted.type, planted.linkname = tarfile.SYMTYPE, "/etc"
                    elif case == "a name that leaves the folder":
                        planted.name = "../" + planted.name
                    with tarfile.open(archive, "w") as file:
                        file.addfile(planted)
                    packed = subprocess.run(["zstd", "-qc", archive], check=True, capture_output=True).stdout
                    fork, digest = case == "from a fork", "sha256:0" if case == "another digest" else None
                    keep(6, packed[: len(packed) // 2] if case == "cut" else packed, 2 if fork else 1, digest)
                    there, said = trial(7)
                    self.assertEqual(there, whole)  # the others still count
                    self.assertEqual("What run 6 kept is refused: " in said, not fork)
                    kept.pop(0)

        # Of five trials that ran side by side and each made all of it, it fetches what one kept.
        kept.clear()
        for _ in range(5):
            trial(5, made=[(first, core), (second, std)], silent="per_page=100")
        there, said = trial(6)
        self.assertEqual((len(kept), there), (5, {first: f"{core} of 5", second: f"{std} of 5"}))
        self.assertIn("Fetched 2 kept proofs for this compiler: 1 artifacts, ", said)
        # If it can't read the newest, another one of that size serves.
        there, said = trial(6, silent=f"/{kept[0][0]['id']}/zip")
        self.assertEqual(there.keys(), {first, second})
        self.assertIn("What run 5 kept is refused: ", said)
        # The largest comes first, however old it is, and one that adds nothing doesn't end it.
        kept.clear()
        trial(1, made=[(first, core), (second, std), (third, alloc)], silent="per_page=100")
        for run in (2, 3):
            trial(run, made=[(first, core)], silent="per_page=100")
        for artifact, size in zip(kept, (11, 10, 90)):
            artifact[0]["size_in_bytes"] = size
        there, said = trial(4)
        self.assertEqual(there, {first: f"{core} of 3", second: f"{std} of 1", third: f"{alloc} of 1"})
        self.assertIn("Fetched 3 kept proofs for this compiler: 3 artifacts, ", said)
        # Beyond this number, or this size, it fetches no more, but a smaller one still fits.
        for limit, most, fetched, found in (
            ("MOST", 1, 1, {first, second, third}),
            ("MOST_BYTES", 100, 2, {first, second, third}),
            ("MOST_BYTES", 89, 2, {first}),
            ("MOST_BYTES", 9, 0, set()),
        ):
            with self.subTest(limit, most=most), mock.patch.object(kept_proofs, limit, most):
                there, said = trial(4)
                self.assertEqual(there.keys(), found)
                self.assertIn(f"Fetched {len(found)} kept proofs for this compiler: {fetched} artifacts, ", said)

        # The compressed records of a target build have different keys. Neither look for nor offer trial archives.
        kept.clear()
        targets_mode = "--define=checked=targets"
        keep_mode = "--define=checked=keep"
        with mock.patch.object(kept_proofs, "fetch", wraps=kept_proofs.fetch) as fetch:
            for option in ("", "--define=proof_times=on"):
                words = f"{keep_mode} {option} {targets_mode} //compiler/resolve"
                made = [(first, core), (second, "compiler/resolve/resolve.theorem")]
                there, _ = trial(1, made=made, targets=words, saves=())
                fetch.assert_not_called()
                self.assertEqual((there, kept), ({}, []))
            trial(2, made=[(first, core)], targets=f"{targets_mode} {keep_mode} //library/core")
            fetch.assert_called_once()
        self.assertEqual(len(kept), 1)

        # Each family has its own artifact. Only a compiler trial needs both.
        kept.clear()
        theorem = "compiler/resolve/resolve.theorem"
        targets = "//library/core //compiler/resolve:resolve_test"
        trial(1, made=[(first, core), (second, theorem)])
        self.assertEqual(len(kept), 2)
        self.assertEqual(trial(2)[0], {first: f"{core} of 1"})
        for mode in ("off", "record"):
            self.assertEqual(trial(2, targets=f"{targets} --define=checked={mode}")[0], {})
        take = f"{targets} --define=checked=take"
        self.assertEqual(trial(2, targets=take)[0], {first: f"{core} of 1"})
        self.assertEqual(trial(2, targets=f"--define=checked=off {take}")[0], {first: f"{core} of 1"})
        for pattern in (
            f"{take} --define=checked=keep",
            "@//compiler/resolve:resolve_test",
            "...",
            "//targets/example:proofs",
            "@//targets/example:ordered_proofs",
        ):
            self.assertEqual(trial(2, targets=pattern)[0].keys(), {first, second})
        for pattern in ("//targets/example:other", "//targets/example/sub:proofs"):
            self.assertEqual(trial(2, targets=pattern)[0].keys(), {first})
        self.assertEqual(trial(2, targets=targets, silent="-compiler&per_page=100")[0], {first: f"{core} of 1"})
        there, said = trial(2, taken=[(second, theorem)], targets=targets)
        self.assertEqual(there, {first: f"{core} of 1", second: f"{theorem} of 1"})
        self.assertIn(f"- from run 1 at commit1: {theorem}\n", said)
        # Even a more recent, larger compiler-only artifact can't crowd out the library.
        kept.clear()
        trial(1, made=[(first, core)])
        trial(2, made=[(second, theorem)])
        kept[0][0]["size_in_bytes"], kept[1][0]["size_in_bytes"] = 600_000_000, 454_000_000
        self.assertEqual(trial(3, targets=targets)[0], {first: f"{core} of 1"})
        # Of equal sizes from different families we need both. The shared limits still hold.
        kept[0][0]["size_in_bytes"] = 454_000_000
        self.assertEqual(trial(3, targets=targets)[0], {first: f"{core} of 1", second: f"{theorem} of 2"})
        with mock.patch.object(kept_proofs, "MOST", 1):
            self.assertEqual(trial(3, targets=targets)[0], {first: f"{core} of 1"})
        with zipfile.ZipFile(io.BytesIO(kept[0][1])) as file:
            size = file.getinfo("checked.tar.zst").file_size
        with mock.patch.object(kept_proofs, "MOST_PACKED", size):
            # The compiler artifact fits exactly. The larger library artifact exceeds the limit.
            _, said = trial(2, made=[(first, core), (third, std), (second, theorem)], saves=("compiler",))
            self.assertEqual(said.count("too large for another job to fetch"), 1)
        with mock.patch.object(kept_proofs, "MOST_PACKED", size - 1):
            trial(2, made=[(second, theorem)], saves=())
        with mock.patch.object(kept_proofs, "MOST_PACKED", 0):
            _, said = trial(3, made=[(first, core), (second, theorem)], saves=())
            self.assertEqual(said.count("too large for another job to fetch"), 2)
        self.assertEqual(len(kept), 3)

    def test_a_failed_compressor_does_not_leave_a_proof_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            binary, entry, out = root / "zstd", root / "entry", root / "out"
            binary.write_text('#!/bin/sh\necho partial > "$3"\nexit 1\n')
            binary.chmod(0o755)
            entry.write_bytes(bytes(1 << 20))
            with mock.patch.dict(os.environ, PATH=folder), self.assertRaisesRegex(SystemExit, "zstd failed"):
                kept_proofs.archive(out, {"key.tar": entry}, "name", "key")
            self.assertFalse(out.exists())
            binary.write_text('#!/bin/sh\nexec /bin/cat > "$3"\n')
            with mock.patch.dict(os.environ, PATH=folder), self.assertRaises(FileNotFoundError) as error:
                kept_proofs.archive(out, {"key.tar": root / "missing"}, "name", "key")
            self.assertEqual(Path(error.exception.filename), root / "missing")
            self.assertEqual(set(root.iterdir()), {entry, binary})

    def test_only_trials_ask_for_the_proofs_of_other_trials(self):
        root = CI.parents[1]
        workflows = {file.name: file.read_text(encoding="utf-8") for file in (root / ".github/workflows").glob("*.yml")}
        # Check only asks whether the file changed.
        named = [line.strip() for line in workflows.pop("check.yml").splitlines() if "kept_proofs" in line]
        self.assertEqual(named, ["read+=(tools/ci/kept_proofs.py)"])
        self.assertEqual([name for name, text in workflows.items() if "kept_proofs" in text], ["tests.yml"])
        steps = [step for step in workflows["tests.yml"].split("\n\n") if "kept_proofs" in step]
        trial = workflows["tests.yml"].partition("\n  trial:\n")[2].partition("\n  compiler:\n")[0]
        self.assertEqual([step in trial for step in steps], [True, True])
        for step in steps:
            self.assertIn("TARGETS: ${{ inputs.targets }}", step)
        self.assertIn("CHECKED_BY: ${{ steps.build.outputs.checked_by }}", steps[0])
        self.assertNotIn("if:", steps[0])  # The script decides what to take, including after a second --define.
        self.assertIn("if: ${{ always() && steps.proofs.outputs.compiler }}", trial)
        self.assertIn("name: ${{ steps.proofs.outputs.compiler }}\n          path: rattle/build/checked-compiler\n", trial)
        self.assertIn("    if: ${{ inputs.targets }}\n", trial.partition("    steps:\n")[0])
        # Neither do these, even with that folder there. pack-checked.sh makes a release's own.
        for file, mode in (
            ("rattle/verdict.sh", "off"),
            ("tools/ci/recheck", "off"),
            ("rattle/bootstrap/pack-checked.sh", "record"),
        ):
            self.assertEqual(re.findall(r"--define checked=(\w+)", (root / file).read_text(encoding="utf-8")), [mode], file)

    def test_a_trial_keeps_antt_before_bazel_makes_anything_else(self):
        workflow = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        trial = workflow.partition("\n  trial:\n")[2].partition("\n  compiler:\n")[0]
        before = trial.partition("      - name: Test\n")[0]
        actions = re.findall(r"^        run: (?:tools/ci/measure.py antt-\w+ )?tools/ci/kept_antt.py (\w+)$", trial, re.MULTILINE)
        self.assertEqual(actions, ["find", "make", "take"])
        self.assertEqual(before.count("tools/ci/kept_antt.py"), 3)
        make, keep, take = re.search(
            r"(      - name: Compile AnTT if .*?\n\n).*?(      - name: Keep AnTT for later runs\n.*?\n\n)(.*?\n\n)",
            before,
            re.DOTALL,
        ).groups()
        self.assertIn("if: ${{ !steps.earlier.outputs.name }}\n", make)
        self.assertIn("TARGETS: ${{ inputs.targets }}\n", make)
        self.assertIn("name: ${{ steps.earlier.outputs.name || steps.made.outputs.name }}\n", keep)
        self.assertIn("path: rattle/build/kept-antt\n", keep)
        # Bazel already has what this job compiled itself.
        self.assertIn("if: ${{ steps.earlier.outputs.name }}\n", take)
        self.assertIn("FILES: ${{ steps.earlier.outputs.files }}\n", take)
        self.assertNotRegex(before, "bazelisk|tests.py")

    def test_a_job_takes_what_the_parts_leave_to_other_targets(self):
        jobs = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        with mock.patch.object(tests, "query", return_value=[]) as query:
            tests.all_targets([])
            tests.all_targets(["//a:a_test"])
        # In brackets, since Bazel's `a except b + c` has all of `c`. And last, since a test_suite may name some of them.
        left_out = f") except ({' + '.join([*tests.OTHER_TARGETS, tests.ONLY_ARM64, *tests.WEEKLY])})"
        self.assertEqual([call.args[0].endswith(left_out) for call in query.call_args_list], [True, False])
        weekly = (CI.parents[1] / ".github/workflows/macos.yml").read_text(encoding="utf-8")
        self.assertRegex(weekly, r"\n  schedule:\n")
        for label in tests.WEEKLY:
            self.assertRegex(weekly, rf"(?m)^ +\S.* bazelisk test .*{re.escape(label)}$")
        words = re.split(r"^  ([\w-]+):\n", jobs.partition("\njobs:\n")[2], flags=re.MULTILINE)
        jobs = dict(zip(words[1::2], words[2::2]))
        needed = re.search(r"^    needs: \[(.*)\]", jobs["all-tests"], re.MULTILINE)[1].split(", ")
        self.assertEqual({*needed}, jobs.keys() - {"all-tests", "trial"})
        # A run has either the trial or all the others.
        conditions = {name: re.findall(r"^    if: (.*)$", job, re.MULTILINE) for name, job in jobs.items()}
        # ./dev merge reads the two last ones. GitHub skips a job if one that it needs has failed, unless its condition names
        # a status, and a whole run that failed would then look like one of a few targets.
        others = {
            "trial": "${{ inputs.targets }}",
            "antt": "${{ !inputs.targets && !inputs.checked_by }}",
            "model": "${{ !inputs.targets && !inputs.checked_by }}",
            "same-compiler": "${{ !cancelled() && !inputs.targets }}",
            "all-tests": "${{ !cancelled() && !inputs.targets }}",
        }
        conditions = {name: [condition.partition(" #")[0] for condition in found] for name, found in conditions.items()}
        self.assertEqual(conditions, {name: [others.get(name, "${{ !inputs.targets }}")] for name in jobs})
        # ./dev merge goes by this name, so no other job may have it.
        named = [name for name, job in jobs.items() if re.search(rf"^    name: {merge.ALL}$", job, re.MULTILINE)]
        self.assertEqual(named, ["all-tests"])
        # Neither independent build may run anything from an earlier run before it compares the bytes.
        same = jobs["same-compiler"]
        self.assertIn("\n    needs: compiler\n", same)
        self.assertIn("\n    runs-on: ubuntu-24.04 #", same)
        steps = dict(re.findall(r"      - name: (.*)\n((?:(?!      - ).*\n)*)", same))
        self.assertEqual(
            [*steps],
            [
                "Fail unless each job that this one needs has passed",
                "Get the commit",
                "Make the compiler again",
                "Compare the compiler with the one that the tests run with",
            ],
        )
        self.assertNotRegex(same, r"(?m)^        if:")
        independent, loading, _ = jobs["macos-std"].partition("      - name: Get its compiler\n")
        self.assertTrue(loading)
        self.assertIn("\n    needs: [compiler, compile-antt]\n", independent)
        self.assertIn("\n    runs-on: ubuntu-24.04 #", independent)
        self.assertNotRegex(
            independent, "download-artifact|continue-on-error|sudo|use-antt|take-compiler|earlier.py|antt.py (?!compare)"
        )
        self.assertEqual(
            re.findall(r"^      - name: (.*)$", independent, re.M),
            ["Get the commit", "Make AnTT again", "Compare AnTT with the one that the tests run with"],
        )
        self.assertNotRegex(independent, r"(?m)^        if:")
        checks = []
        for name in ("same-compiler", "all-tests"):
            first = jobs[name].partition("    steps:\n")[2].partition("\n\n")[0]
            self.assertIn("          NEEDS: ${{ toJSON(needs) }}\n", first)
            self.assertNotRegex(first, r"\bif:|continue-on-error")
            checks.append(first)
        self.assertEqual(*checks)
        script = textwrap.dedent(checks[0].partition("        run: |\n")[2])
        for results, passes in (
            (["success", "success"], True),
            (["success", "failure"], False),
            (["skipped", "success"], False),
            (["cancelled"], False),
            ([], False),
        ):
            needs = json.dumps({f"job-{number}": {"result": result, "outputs": {}} for number, result in enumerate(results)})
            environment = {"PATH": os.environ["PATH"], "NEEDS": needs}
            ended = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=environment, capture_output=True)
            self.assertEqual(ended.returncode == 0, passes, (results, ended.stderr))
        # The run of all tests may take a trial's compiler, also of one whose tests fail or still run.
        steps = re.findall(r"^      - name: (.*)$", jobs["trial"], re.MULTILINE)
        self.assertLess(steps.index("Keep this commit's compiler"), steps.index("Test"))
        self.assertIn("          tools/ci/get-compiler . trial\n", jobs["trial"])
        self.assertNotRegex(jobs["trial"].partition("    steps:\n")[0], "name:|needs:")  # `all tests` is another job's name
        keeps = [
            re.search(r"      - name: Keep (?:this commit's|the) compiler\n.*?\n\n", jobs[name], re.DOTALL)[0]
            for name in ("trial", "compiler")
        ]
        self.assertEqual(*(keep.partition("        with:\n")[2] for keep in keeps))
        # A request for main's compiler must rule out saving it even if the step omits its commit from the report.
        self.assertEqual(re.findall(r" if: (.*?\}\})", keeps[0]), ["${{ !inputs.checked_by }}"])
        # Bazel finds nothing else of what the compiler's build left, and the ledgers lie outside of its workspace.
        clean = "git clean -ffdxq -e /rattle/build/rattle -e '/rattle/build/checked*' -e '/costs-*.json.gz'\n"
        self.assertLess(jobs["trial"].index(clean), jobs["trial"].index('tools/ci/tests.py 1 1 "${targets[@]}"'))
        # GitHub skips a job if one that it needs failed, was cancelled or was skipped, unless its condition says otherwise.
        self.assertNotRegex(same, "download-artifact|continue-on-error|sudo")
        self.assertIn('          exec tools/ci/get-compiler "$RUNNER_TEMP/again" compare "$LAST"\n', same)
        # The first job takes a finished one only on a branch, and not again if somebody starts all jobs again.
        mode = " ".join(jobs["compiler"].partition(" MODE: >-\n")[2].partition("\n        run:")[0].split())
        first = "github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main' && 'finished'"
        self.assertEqual(mode, "${{ " + first + " || '' }}")
        self.assertIn('[ "$(sha256sum < "$RUNNER_TEMP/again/rattle/build/rattle")" = "$SHA256  -" ] ||', same)
        # So it is with AnTT. If this job looked for no earlier one or found none, it compiles it.
        antt = jobs["compile-antt"]
        looks, made = re.search(r"        id: earlier\n(.*?)\n\n.*?        id: made\n(.*?)\n\n", antt, re.DOTALL).groups()
        self.assertIn("        if: ${{ " + first.removesuffix(" && 'finished'") + " }}\n", looks)
        self.assertIn("        run: tools/ci/kept_antt.py find", looks)
        self.assertIn("        if: ${{ !steps.earlier.outputs.name }}\n", made)
        self.assertIn("        run: tools/ci/measure.py antt-made tools/ci/kept_antt.py make", made)
        # tools/ci/ready.py reads from this step that a run on main took none.
        self.assertIn(
            "- name: Keep the AnTT that this run built\n        id: kept\n        if: ${{ steps.made.outputs.name }}\n", antt
        )
        # AnTT's independent job builds from source whether the others took one or not.
        self.assertIn("bazelisk build --noshow_progress @antt_src//:antt\n", independent)
        self.assertLess(independent.index("bazelisk build"), independent.index("run: tools/ci/kept_antt.py compare\n"))
        self.assertNotIn("take-compiler", same)
        self.assertNotIn("use-antt", same)
        # Whoever gets the compiler of the first job checks it before the next step, and nobody unpacks it anywhere else.
        for name, job in jobs.items():
            steps = job.split("\n\n")
            for step, following in zip(steps, [*steps[1:], ""]):
                if "download-artifact" in step and " name: compiler\n" in step:
                    self.assertTrue(step.endswith("          path: compiler"), name)
                    self.assertTrue(following.endswith("        run: tools/ci/take-compiler compiler"), name)
                    self.assertIn("SHA256: ${{ needs.compiler.outputs.sha256 }}\n", following)
        # The list is there even if the upload failed, and then what each job compiled is still compared with it.
        files = "FILES: ${{ needs.compile-antt.outputs.files }}\n"
        self.assertIn("\n      files: ${{ steps.made.outputs.files || steps.earlier.outputs.files }}\n", antt)
        self.assertIn(files, independent)
        for name in ("test", "arm64", "all-tests"):
            self.assertRegex(jobs[name], r"\n    needs: \[compiler, compile-antt[],]")
            before, taken = jobs[name].split("      - name: Get AnTT as one job compiled it\n")
            get, put = taken.split("\n\n")[:2]
            self.assertTrue(before.endswith("        run: tools/ci/take-compiler compiler\n\n"), name)
            self.assertIn("          name: ${{ needs.compile-antt.outputs.name }}\n          path: rattle/build/kept-antt", get)
            self.assertNotIn("continue-on-error", get)
            self.assertIn(files, put)
            self.assertRegex(put, r"tools/ci/kept_antt.py take(\n|$)")
            self.assertNotRegex(put, "continue-on-error|        if:")
        users = {name for name, job in jobs.items() if "take-compiler" in job}
        own = {"trial", "same-compiler"}  # these make or fetch what they use
        self.assertEqual(users, {name for name, job in jobs.items() if "tests.py" in job or "bazelisk" in job} - own)
        run = "\n".join(re.sub(r"(^|\s)#.*", "", jobs[name]) for name in needed)
        for targets in tests.OTHER_TARGETS:
            self.assertIn(targets, run)  # the whole folder, so that no later test in it is forgotten
        rows = re.findall(r"^ +- target: (\S+)\n +loads: (\S+)\n +targets: (\S+)", jobs["arm64"], re.MULTILINE)
        systems = ("aarch64-linux", "aarch64-macos")
        self.assertEqual(sorted(row[:2] for row in rows), [(it, loads) for it in systems for loads in ("ordered", "plain")])
        for target, loads, targets in rows:
            self.assertEqual(targets == f"//targets/{target}:ordered_proofs", loads == "ordered")
        # Without the second, the ordered rows would prove the plain compilers again.
        self.assertIn("--define=target=${{ matrix.target }} --define=loads=${{ matrix.loads }}", jobs["arm64"])

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_both_rebuilds_have_to_pass_and_match_the_tests(self):
        workflow = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        job = workflow.partition("\n  same-compiler:\n")[2].partition("\n  test:\n")[0]
        job += workflow.partition("\n  macos-std:\n")[2].partition("      - name: Get its compiler\n")[0]
        _, build, compiler, make_antt = [
            textwrap.dedent(script) for script in re.findall(r"        run: \|\n((?:          .*\n)+)", job)
        ]
        self.assertIn("          LAST: ${{ needs.compiler.outputs.built_with }}\n", job)
        self.assertEqual(re.findall(r"SHA256: \$\{\{ needs.compiler.outputs\.(\w+) \}\}", job), ["sha256"])
        # Give each build its own checkout. Both leave the right bytes even when the build fails.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "rattle").mkdir()
            (root / "tools/ci").mkdir(parents=True)
            for file, script in (
                (
                    "bazelisk",
                    '[ -z "$GH_TOKEN" ] && exit "$BAZEL"',
                ),
                (
                    "tools/ci/get-compiler",
                    'mkdir -p "$1/rattle/build"\nprintf r > "$1/rattle/build/rattle"\n'
                    '[ "$2" = compare ] && [ "$3" = last ] && exit "$CARGO"',
                ),
            ):
                (root / file).write_text("#!/bin/bash\n" + script + "\n")
                (root / file).chmod(0o755)
            git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
            for words in (["init", "--quiet"], ["commit", "--quiet", "--allow-empty", "-m", "test"]):
                subprocess.run([*git, *words], cwd=folder, check=True)
            env = {"PATH": f"{folder}:{os.environ['PATH']}", "LAST": "last", "GH_TOKEN": "token", "GITHUB_STEP_SUMMARY": "summary"}

            def run(script, **options):
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=folder, env=env | options, capture_output=True)
                return done.returncode

            for bazel, cargo in (("1", "0"), ("0", "1"), ("1", "1"), ("0", "0")):
                env["RUNNER_TEMP"] = str(root / (bazel + cargo))
                self.assertEqual(run(build, CARGO=cargo), int(cargo))
                self.assertEqual(run(make_antt, BAZEL=bazel), int(bazel))
            for content in (b"r", b"x"):  # test_kept_antt.py has the comparison of AnTT
                self.assertEqual(run(compiler, SHA256=hashlib.sha256(content).hexdigest()) == 0, content == b"r")

    @unittest.skipUnless(shutil.which("zstd"), "GitHub's machines have it")
    def test_the_archive_of_antts_tests_on_a_mac(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "rattle/targets/aarch64-macos/tests/antt.sh"
            script.parent.mkdir(parents=True)
            shutil.copy(CI.parents[1] / script.relative_to(root), script)
            antt = root / "antt"
            (antt / "tools/par-tests").mkdir(parents=True)
            (antt / "tools/par-tests/par_tests.py").touch()
            (antt / "programs.json").touch()
            debug = antt / "target/debug"
            debug.mkdir(parents=True)
            for name in ("test", "build-script-one"):
                (debug / name).touch(mode=0o755)
            (debug / "data").touch()

            def pack(name):
                subprocess.run([script, "build", name], check=True, cwd=root, capture_output=True)
                data = subprocess.run(["zstd", "-dc", "--long=27", root / name], check=True, capture_output=True).stdout
                with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                    return archive.getnames()

            files = ["programs.json", "target/tmp", "target/debug/test"]
            self.assertCountEqual(pack("empty.zst"), files)
            (antt / "target/tmp/sub").mkdir()
            (antt / "target/tmp/sub/file").touch()
            self.assertCountEqual(pack("nested.zst"), [*files, "target/tmp/sub", "target/tmp/sub/file"])

    def test_the_workflow_for_arm64_takes_what_needs_that_machine(self):
        """run.py leaves out what the job above takes, and never a test that only this machine can run."""
        root = CI.parents[1]
        run = (root / "rattle/targets/aarch64-linux/tests/run.py").read_text(encoding="utf-8")
        self.assertIn("""ALL = f"//... except ({' + '.join(OTHER_TARGETS)})"\n""", run)
        self.assertIn('any("cpu:aarch64" in it for it in value(rule, "target_compatible_with"))', run)
        job = (root / ".github/workflows/arm64-linux.yml").read_text(encoding="utf-8").partition("\n  tests:\n")[2]
        self.assertIn("    runs-on: ubuntu-24.04-arm\n", job.partition("\n  antt:\n")[0])
        parts = re.findall(r"^ +- (\w+ \d+/\d+)$", job, re.MULTILINE)
        sizes = {"programs": 12, "others": 3, "variants": 3}
        self.assertEqual(parts, [f"{group} {part}/{size}" for group, size in sizes.items() for part in range(1, size + 1)])
        self.assertIn('"rattle/$TESTS/run.py" "${words[@]}"', job)
        self.assertNotIn("apparmor", job)  # so each machine there allows what it allows, and run.py asks it

    def test_arm64_leaves_out_small_disks_only_where_the_machine_allows_none(self):
        spec = importlib.util.spec_from_file_location("on_arm64", CI.parents[1] / "rattle/targets/aarch64-linux/tests/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        disks, other = "//tests/release:kept_in_full_test", "//tests/release:run_test"
        declared = (CI.parents[1] / "rattle/tests/release/BUILD.bazel").read_text(encoding="utf-8")
        self.assertIn(f'("{disks.partition(":")[2]}", "enormous", ["all"], ', declared)
        always = ["--norun_validations", "--test_timeout=3600,3600,10800,14400"]
        for labels, refuses, told in (
            ([disks, other], False, False),
            ([disks, other], True, True),
            ([disks, other], None, False),  # it has no such command, and that is no answer
            ([other], True, False),
        ):
            with self.subTest(labels=labels, refuses=refuses), tempfile.TemporaryDirectory() as folder:
                root, given = Path(folder), []
                if refuses is not None:
                    (root / "unshare").write_text(
                        f'#!/bin/sh\necho "$*" >> "{root}/asked"\nexit {int(refuses)}\n', encoding="utf-8"
                    )
                    (root / "unshare").chmod(0o755)
                rules = [{"rule": {"name": label, "ruleClass": "logic_test", "attribute": []}} for label in (*labels, runner.LONG)]

                def test(chosen, *options, given=given):
                    if chosen:
                        given.append((chosen, options))
                    return {label: {"status": "PASSED", "runs": 1} for label in chosen}

                with (
                    mock.patch.dict(os.environ, PATH=folder, GITHUB_STEP_SUMMARY=f"{root}/summary"),
                    mock.patch.multiple(runner, ON_MACOS=False, FEWER={}, test=test, Path=root.__truediv__),
                    mock.patch.object(runner, "missing", return_value=({}, ())),
                    mock.patch.object(runner, "take"),
                    mock.patch.object(runner, "query", return_value=[json.dumps(rule) for rule in rules]),
                    contextlib.redirect_stdout(io.StringIO()),
                    self.assertRaises(SystemExit) as ended,
                ):
                    runner.main("others", "1/1")
                if refuses is None:
                    self.assertRegex(ended.exception.code, "^error: can't ask whether this machine allows small disks")
                    self.assertEqual(given, [])
                    continue
                self.assertFalse(ended.exception.code)
                self.assertEqual(given, [(labels, (*(["--test_env=WITHOUT_DISKS=1"] if told else []), *always))])
                said = f"{disks} left out its small disks, since this machine lets nobody make one\n"
                self.assertEqual(said in (root / "summary").read_text(encoding="utf-8"), told)
                if disks in labels:
                    self.assertEqual((root / "asked").read_text(encoding="utf-8"), "--user --map-root-user --mount true\n")

    def test_a_trial_allows_small_disks_only_for_the_test_that_makes_them(self):
        """Bazel takes another sandbox once a user may make file systems, and a machine of our own would stay so."""
        workflows = CI.parents[1] / ".github/workflows"
        trial = (workflows / "tests.yml").read_text(encoding="utf-8").partition("\n  trial:\n")[2].partition("\n  compiler:\n")[0]
        step = trial.partition("\n      - name: Test\n")[2].partition("\n      - name: ")[0]
        settings, _, script = step.partition("\n        run: |\n")
        self.assertIn(
            "\n          THROWN_AWAY: ${{ !inputs.machine && runner.environment == 'github-hosted' && 'yes' || '' }}", settings
        )
        self.assertEqual(trial.count("apparmor"), 1)
        switch = "sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0\n"
        disks, other = "//tests/release:kept_in_full_test", "//tests/release:run_test"
        for targets, thrown_away, allowed, beside in (
            (disks, "yes", True, None),
            (f"--norun_validations {disks} --test_output=all", "yes", True, None),
            (disks, "", False, None),  # a machine of our own
            (f"{disks} {other}", "", False, None),
            (f"{disks} {other}", "yes", False, other),
            (f"--norun_validations {other} {disks}", "yes", False, other),
            (f"{disks} -{other}", "yes", False, f"-{other}"),
            (f"{disks} --target_pattern_file=more", "yes", False, "--target_pattern_file=more"),  # which names others
            (f"--config=more {disks}", "yes", False, "--config=more"),
            (f"--norun_validations=more {disks}", "yes", False, "--norun_validations=more"),
            (f"{disks} --target_pattern_file=more", "", False, None),
            (other, "yes", False, None),
            (f"--test_env=NOTE=kept_in_full_test {other}", "yes", False, None),
            (f"--test_env=NOTE={disks} {other}", "yes", False, None),
            (f"{disks}_2", "yes", False, None),
        ):
            with self.subTest(targets=targets, thrown_away=thrown_away), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "rattle/build").mkdir(parents=True)
                (root / "rattle/build/rattle").touch()
                (root / "tools/ci").mkdir(parents=True)
                (root / "git").write_text("#!/bin/sh\n", encoding="utf-8")
                for name in ("sudo", "tools/ci/measure.py"):
                    (root / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{root}/asked"\n', encoding="utf-8")
                for name in ("git", "sudo", "tools/ci/measure.py"):
                    (root / name).chmod(0o755)
                environment = {"PATH": f"{folder}:{os.environ['PATH']}", "TARGETS": targets, "THROWN_AWAY": thrown_away}
                command = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", textwrap.dedent(script)]
                ended = subprocess.run(command, cwd=root, env=environment, capture_output=True, text=True)
                self.assertEqual(ended.stderr, "")
                _, *asked = (root / "asked").read_text(encoding="utf-8").splitlines(keepends=True)  # the first is about core files
                if beside:
                    self.assertEqual((ended.returncode, asked), (1, []))
                    self.assertTrue(
                        ended.stdout.endswith(f"error: {disks} needs a run of its own, without {beside}\n"), ended.stdout
                    )
                else:
                    runs = f"tools/ci/measure.py part-1 tools/ci/tests.py 1 1 {targets}\n"
                    self.assertEqual((ended.returncode, asked), (0, [*([switch] if allowed else []), runs]))
        weekly = (workflows / "macos.yml").read_text(encoding="utf-8").partition("\n  kept:\n")[2].partition("\n  whole:\n")[0]
        self.assertIn(switch.strip(), weekly)
        self.assertNotIn("WITHOUT_DISKS", weekly)

    def test_what_arm64s_workflow_takes_from_an_earlier_run_is_made_again(self):
        text = (CI.parents[1] / ".github/workflows/arm64-linux.yml").read_text(encoding="utf-8")
        first = "github.run_attempt == 1 && github.ref_type == 'branch' && !inputs.from_nothing && 'finished' || ''"
        self.assertIn("          MODE: ${{ " + first + " }}\n", text)
        # Someone who starts it takes what there is. A release takes nothing, unless it says so.
        asked, called = (part.partition("default: ")[2].split()[0] for part in text.split("from_nothing:")[1:3])
        self.assertEqual((asked, called), ("false", "true"))
        jobs = dict(re.findall(r"^  ([\w-]+):\n((?:(?!  [\w-]+:\n).*\n)*)", text.partition("\njobs:\n")[2], re.MULTILINE))
        again = jobs["same-compiler"]
        self.assertIn("    if: needs.compiler.outputs.mode\n", again)
        self.assertIn('get-compiler . "" "$LAST"', again)
        for takes in ("earlier.py", "download-artifact", "use-antt", "kept_antt.py"):
            self.assertNotIn(takes, again)
        takes = [job for job in jobs if re.search(r"earlier\.py|kept_antt\.py find", jobs[job])]
        self.assertEqual(takes, ["compiler", "compile-antt"])
        # Both add up the same files, and all jobs that run them compare.
        files = "sha256sum antt image rattle whole whole.ordered"
        self.assertTrue(files in again and files in jobs["compiler"])
        for job in ("verdicts", "itself", "tests"):
            self.assertIn('sha256sum --check --ignore-missing <<< "$SUMS"', jobs[job])

    def test_the_native_parts_take_the_antt_that_another_job_compiles_again(self):
        anew = "${{ github.run_attempt == 1 && github.ref_type == 'branch' && !inputs.from_nothing }}"
        for file, first, before, kept in (
            ("arm64-linux", anew, "compiler", "antt-aarch64-linux-"),
            ("macos", "env.MODE", "library", "antt-arm64-darwin-"),  # the last lines here have its value
        ):
            with self.subTest(file):
                text = (CI.parents[1] / f".github/workflows/{file}.yml").read_text(encoding="utf-8")
                jobs = dict(re.findall(r"^  ([\w-]+):\n((?:(?!  [\w-]+:\n).*\n)*)", text.partition("\njobs:\n")[2], re.MULTILINE))
                antt, again, tests = (jobs[name] for name in ("compile-antt", "itself", "tests"))
                # The x86-64 machine's own copy too, only in a run that then makes everything again.
                mode = r"if: \$\{\{ steps\.(get|build)\.outputs\.mode \}\}"
                find = r"(?:.*\n){2}        run: tools/ci/kept_antt.py find\n"
                self.assertRegex(jobs["compiler"], rf"        id: earlier\n        {mode}\n{find}")
                self.assertIn(f"        id: earlier\n        if: {first}\n", antt)
                self.assertIn("        if: ${{ !steps.earlier.outputs.name }}\n", antt)
                self.assertEqual(re.findall(r"kept_antt.py (\w+)$", antt, re.MULTILINE), ["find", "make"])
                machine = re.search(r"^    runs-on: (.*)$", antt, re.MULTILINE)[1]
                for job in (again, tests):
                    self.assertIn(f"    needs: [{before}, compile-antt]\n", job)
                    self.assertIn(f"    runs-on: {machine}\n", job)
                    self.assertIn("FILES: ${{ needs.compile-antt.outputs.files }}\n", job)
                self.assertIn("\n      files: ${{ steps.earlier.outputs.files || steps.made.outputs.files }}\n", antt)
                # A release calls both workflows, so the names that they keep it by have to differ in plain words.
                made = re.findall(
                    r"^          name: (antt-\S+-)\$\{\{ steps.earlier.outputs.key \|\| steps.made", antt, re.MULTILINE
                )
                taken = re.findall(r"^          name: (antt-\S+-)\$\{\{ needs.compile-antt.outputs.key", tests, re.MULTILINE)
                self.assertEqual((made, taken), ([kept], [kept]))
                self.assertEqual(re.findall(r"kept_antt.py (\w+)$", again, re.MULTILINE), ["compare"])
                self.assertNotRegex(again, "kept-antt|use-antt")
                self.assertLess(again.index("bazelisk build"), again.index("kept_antt.py compare"))
                self.assertEqual(re.findall(r"kept_antt.py (\w+)$", tests, re.MULTILINE), ["take"])
                self.assertLess(tests.index("kept_antt.py take"), re.search(r'/run\.py"? "\$\{words', tests).start())
        mode = "${{ github.run_attempt == 1 && github.ref_type == 'branch' && !inputs.from_nothing && 'finished' || '' }}"
        self.assertIn(f"  MODE: {mode}\n", text.partition("\njobs:\n")[0])

    def test_the_answers_are_read_even_when_a_part_failed(self):
        for workflow, before, parts in (
            ("arm64-linux", "compiler", "verdicts"),
            ("arm64-linux", "compiler", "tests"),
            ("macos", "compiler", "verdicts"),
            ("macos", "library", "tests"),
        ):
            text = (CI.parents[1] / f".github/workflows/{workflow}.yml").read_text(encoding="utf-8")
            job = text.partition(f"\n  all-{parts}:\n")[2].partition("\n\n")[0]
            self.assertIn(f"    needs: [{before}, {parts}]\n", job)
            self.assertIn("    if: ${{ !cancelled() && needs." + before + ".result == 'success' }}\n", job)
            self.assertIn("PARTS: ${{ needs." + parts + ".result }}", job)
            self.assertLess(job.index("--all "), job.index('test "$PARTS" = success'))

    def test_no_code_of_a_branch_decides_what_is_published_or_checked(self):
        workflows = CI.parents[1] / ".github/workflows"
        publish = (workflows / "compiler.yml").read_text(encoding="utf-8").partition("\n  publish:\n")[2]
        # The job `build` runs the commit's own code, so it could name another commit.
        self.assertEqual({*re.findall(r"needs\.([\w-]+)\.", publish)}, {"commit"})
        self.assertNotIn("actions/cache", (workflows / "check.yml").read_text(encoding="utf-8"))

    def test_check_tests_the_tools_if_a_script_changes_that_their_tests_run(self):
        workflow = (CI.parents[1] / ".github/workflows/check.yml").read_text(encoding="utf-8")
        script = workflow.partition("      - name: Test the tools, if they or the pages")[2].partition("        run: |\n")[2]
        script = textwrap.dedent(script.partition("\n\n")[0])
        before, after = "git diff --quiet origin/main...HEAD -- ", " || tools/dev/run_tests.py"
        self.assertEqual((script.count(before), script.rstrip().endswith(after)), (1, True))
        # The same paths pick the files that are there.
        script = script.replace(before, "git ls-files -- ").replace(after, "")
        found = subprocess.run(["bash", "-euc", script], cwd=CI.parents[1], check=True, capture_output=True, text=True).stdout
        account = {f"antt/tools/par-tests/{name}.py" for name in ("par_tests", "starts", "handed", "histories")}
        self.assertLessEqual({"tools/ci/measure.py", "tools/dev/test_ci.py", *account}, {*found.splitlines()})

    def test_a_workflow_can_start_each_script(self):
        scripts = [file for file in CI.iterdir() if file.is_file() and file.read_bytes().startswith(b"#!")]
        self.assertEqual([file.name for file in scripts if not os.access(file, os.X_OK)], [])
        self.assertIn(CI / "kept_antt.py", scripts)

    def test_the_gate_uploads_only_portable_names(self):
        # A test name like tests::edits::every_edit is valid inside the account.
        # As a file name it makes upload-artifact refuse the entire archive.
        gate = (CI.parents[1] / ".github/workflows/antt.yml").read_text()
        uploads = [step for step in gate.split("\n      - ") if "uses: actions/upload-artifact@" in step]
        self.assertEqual(len(uploads), gate.count("uses: actions/upload-artifact@"))
        self.assertTrue(uploads)
        for step in uploads:
            for part in ("1", "2", "3", "all"):
                expanded = step.replace("${{ runner.temp }}/", "").replace("${{ matrix.part }}", part)
                name = re.search(r"(?m)^          name: (.+)$", expanded)[1]
                self.assertRegex(name, r"^[a-zA-Z0-9_.-]+$")
                paths = re.search(r"(?m)^          path: (.+(?:\n            .+)*)", expanded)[1]
                for path in paths.removeprefix("|").split():
                    # Only fixed files go into the archive. The wildcard matches
                    # devloop.sh's hexadecimal workspace hash.
                    self.assertRegex(path, r"^(?:handed/|~/\.cache/antt-devloop/\*/)?[a-zA-Z0-9_.-]+$")

    def test_the_last_job_adds_up_what_the_machines_of_antts_gate_ran(self):
        folder = CI.parents[1] / ".github/workflows"
        gate, text = ((folder / name).read_text(encoding="utf-8") for name in ("antt.yml", "tests.yml"))
        # Only the ordinary test shares set the worker count. Its value determines the order on each bench.
        workers = [line for line in gate.splitlines() if "ANTT_ORACLE_THREADS" in line.partition("#")[0]]
        self.assertEqual(workers, ["          ANTT_ORACLE_THREADS: 4"])
        self.assertIn(workers[0] + "\n        run: |", gate.partition("\n  tests:\n")[2])
        # On GitHub's machines each of the three keeps its account, and a large machine keeps the one of all.
        self.assertEqual(
            re.findall(r"\n          name: (antt-gate-.*)", gate),
            ["antt-gate-required", "antt-gate-all", "antt-gate-${{ matrix.part }}"],
        )
        self.assertIn('histories.py list ~/.cache/antt-devloop/*/test-programs.json "$SHA256" "$RUNNER_TEMP/required.json"', gate)
        self.assertEqual(gate.count("~/.cache/antt-devloop/*/account.json\n"), 2)
        # The action leaves an earlier attempt's account in place if it finds no file now. So that is an error.
        keeps = [step for step in gate.split("\n      - ") if "/account.json\n" in step]
        self.assertEqual([step.count("\n          if-no-files-found: error\n") for step in keeps], [1, 1])
        last = text.partition("\n  all-tests:\n")[2]
        asks, gets, adds_up, completed = steps = [step for step in last.split("\n      - ") if "gate" in step]
        self.assertEqual(sorted(steps, key=last.index), steps)
        # The first step asks in each run. If it had a condition, the gate could be left out and nobody would notice.
        self.assertNotIn("\n        if: ", asks)
        self.assertIn('run: tools/ci/antt-gate "$MAIN" "$RAN"\n', asks)
        for name, output in (("MAIN", "main"), ("RAN", "ran")):
            self.assertIn(f"\n          {name}: ${{{{ needs.antt.outputs.{output} }}}}\n", asks)
        for step, does in (gets, "pattern: antt-gate-*\n"), (adds_up, 'par_tests.py account "$SHARES" "${accounts[@]}"\n'):
            self.assertIn("\n        if: ${{ steps.gate.outputs.needed }}\n", step)
            self.assertIn(does, step)
        self.assertIn("\n        if: ${{ steps.gate.outputs.needed && !inputs.machine }}\n", completed)
        self.assertIn('histories.py check gate/antt-gate-required/required.json 3 "${accounts[@]}"', completed)
        # ARM64's parts are added up too, in a job of its own that has no condition.
        arm = (folder / "arm64-linux.yml").read_text(encoding="utf-8")
        parts, accounts = re.findall(r"(?ms)^  (?:antt|antt-accounts):\n(.*?)(?=^  \S|\Z)", arm)
        keeps = re.search(r"(?s)\n      - name: Keep the account .*?(?=\n      - |\Z)", parts)[0]
        self.assertRegex(keeps, r"(?s)\n          name: antt-account-arm64-\$\{\{ matrix\.part \}\}\n.*/account\.json\n")
        self.assertIn("\n          path: ~/.cache/antt-devloop/*/account.json\n", keeps)
        # Only the part without tests may have none.
        count = len(json.loads(re.search(r"\n        part: (\[1, .*\])\n", parts)[1]))
        self.assertIn(f"\n        if: ${{{{ !cancelled() && matrix.part != {count} }}}}\n", keeps)
        self.assertIn("\n          if-no-files-found: error\n          overwrite: true\n", keeps)
        self.assertTrue(
            accounts.startswith("    needs: antt\n") and "pattern: antt-account-arm64-*\n          path: gate\n" in accounts
        )
        self.assertNotIn(" if: ", accounts)
        script, of_arm = (textwrap.dedent(it.partition("        run: |\n")[2].partition("\n\n")[0]) for it in (adds_up, accounts))
        self.assertEqual(of_arm.strip(), script.strip())
        # Each says how many accounts there have to be: one on a large machine, and ARM64's last part has no tests.
        of_gate, of_arm = (len(json.loads(it)) for it in re.findall(r"\n        part: (\[1, .*\])\n", gate + parts))
        self.assertIn(f"\n          SHARES: ${{{{ inputs.machine && 1 || {of_gate} }}}} #", adds_up)
        self.assertIn(f"\n          SHARES: {of_arm - 1} #", accounts)
        account = {"all": {"": [1, hashlib.sha256(b'["a"]').hexdigest()]}, "here": {"": ["a"]}, "share": [1, 1]}
        with tempfile.TemporaryDirectory() as at:
            (Path(at) / "antt").symlink_to(CI.parents[1] / "antt")
            for files, shares, status in (
                (None, 1, 1),
                ([], 1, 1),
                (["account.json"], 1, 0),
                (["1/account.json"], 1, 0),
                (["1/account.json"], 3, 1),
                (["1/account.json"], "", 2),
                (["1/account.json", "2/account.json"], 1, 1),
            ):
                shutil.rmtree(Path(at, "gate"), ignore_errors=True)
                if files is not None:  # GitHub makes no folder if it finds nothing
                    Path(at, "gate").mkdir()
                for file in files or ():
                    Path(at, "gate", file).parent.mkdir(exist_ok=True)
                    Path(at, "gate", file).write_text(json.dumps(account))
                env = os.environ | {"SHARES": str(shares)}
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=at, env=env, capture_output=True, text=True)
                self.assertEqual(done.returncode, status, (files, shares, done.stdout, done.stderr))

    def test_the_gate_checks_the_actual_completions_against_all_the_archives(self):
        """Run both workflow commands. Exchanging evidence preserves even the counts of the assignment."""
        root = CI.parents[1]
        folder = root / ".github/workflows"

        def command(text, title, settings):
            [step] = [s for s in text.split("\n      - ") if s.startswith(f"name: {title}\n")]
            header, run = step.strip().split("\n        run: ")
            # A different guard, shell, hash input or continue-on-error can make a failing command pass.
            self.assertEqual(header.splitlines()[1:], ["        " + s for s in settings])
            if run.startswith("|\n"):
                self.assertTrue(all(s.startswith("          ") for s in run.splitlines()[1:]))
                return textwrap.dedent(run[2:])
            self.assertEqual(len(run.splitlines()), 1)
            return run

        build = command(
            (folder / "antt.yml").read_text().partition("\n  programs:\n")[2].partition("\n  checks:\n")[0],
            "List the required tests on the builder before dividing them",
            ["if: ${{ !cancelled() && steps.packed.outputs.sha256 }}", "env:", "  SHA256: ${{ steps.packed.outputs.sha256 }}"],
        )
        check = command(
            (folder / "tests.yml").read_text().partition("\n  all-tests:\n")[2],
            "Check the completed cases against the builder's list",
            ["if: ${{ steps.gate.outputs.needed && !inputs.machine }}"],
        )
        tools = root / "antt/tools/par-tests"
        pieces = runpy.run_path(str(tools / "histories.py"))["PIECES"]
        ignored = {s for s in (tools / "landing-skip-tests.txt").read_text().splitlines() if s and s[0] not in "#["}
        sums = [c * 64 for c in "abc"]
        with tempfile.TemporaryDirectory() as at:
            work = Path(at)
            (work / "antt").symlink_to(root / "antt")
            required = work / "gate/antt-gate-required/required.json"
            required.parent.mkdir(parents=True)
            listing = work / ".cache/antt-devloop/build/test-programs.json"
            listing.parent.mkdir(parents=True)

            all_hashes = json.dumps(sums)

            def run(script, good, hashes=all_hashes):
                env = dict(os.environ, HOME=at, RUNNER_TEMP=str(required.parent), SHA256=hashes)
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=at, env=env, capture_output=True)
                self.assertEqual(done.returncode == 0, good, (done.stdout, done.stderr))

            # Only the two test executables are stand-ins. The builder calls both forms of --list.
            programs = []
            for elab, name in enumerate(("antt:incremental_oracle", "antt-elab:antt_elab (unit tests)")):
                tests = {t for t in pieces if t.startswith("tests::") == bool(elab)}
                skip = ignored if elab else set()
                exe = work / f"list-{elab}"
                exe.write_text(
                    "#!/bin/sh\nif [ $# -eq 4 ]; then\n"
                    + "".join(f"echo '{t}: test'\n" for t in sorted(skip))
                    + ":\nelse\n"
                    + "".join(f"echo '{t}: test'\n" for t in sorted(tests | skip))
                    + "fi\n"
                )
                exe.chmod(0o755)
                programs.append(dict(name=name, shown=exe.name, program=str(exe), harness=True, folder=at))
            listing.write_text(json.dumps(programs))
            run(build, False, sums[0])
            run(build, True)
            expected = json.loads(required.read_text())
            self.assertEqual(expected["sha256"], sums)
            inventory = {"": [], **{expected["programs"][k]: v for k, v in expected["cases"].items()}}
            totals = {k: [len(v), hashlib.sha256(json.dumps(v).encode()).hexdigest()] for k, v in inventory.items()}
            files = []
            for i, digest in enumerate(sums):
                path = work / f"gate/antt-gate-{i + 1}/account.json"
                path.parent.mkdir()
                here, ran, logs = {"": []}, [], {}
                for key, names in expected["cases"].items():
                    here[expected["programs"][key]] = names[i::3]
                    for test in names[i::3]:
                        ran.append([key, [test]])
                        if test in pieces:
                            logs[test] = expected["histories"][test]
                record = dict(share=[i + 1, 3], sha256=digest, all=totals, here=here, ran=ran, histories=logs)
                path.write_text(json.dumps(record))
                files.append(path)

            run(check, True)
            a, b, _ = (json.loads(p.read_text()) for p in files)
            files[0].write_text(json.dumps(dict(a, sha256=sums[1])))
            run(check, False)
            for fields in (["histories"], ["ran", "histories"]):
                for f, own, other in ((files[0], a, b), (files[1], b, a)):
                    f.write_text(json.dumps(own | {key: other[key] for key in fields}))
                run(check, False)
            for f, data in zip(files, [a, b]):
                f.write_text(json.dumps(data))
            # Same kind and confinement, different replacement in the second draw.
            for f in files:
                account = json.loads(f.read_text())
                for name, rows in account["histories"].items():
                    if name.startswith("incremental_oracle_edits_behind_a_broken_proof_"):
                        rows[0][3][1][-1] += " "
                        f.write_text(json.dumps(account))
                        run(check, False)
                        return
            self.fail("missing broken-proof histories")

    def test_the_jobs_of_antts_gate_ask_for_all_of_its_parts(self):
        text = (CI.parents[1] / ".github/workflows/antt.yml").read_text(encoding="utf-8")
        jobs = dict(re.findall(r"(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)", text.partition("\njobs:\n")[2]))
        self.assertEqual([*jobs], ["needed", "programs", "checks", "tests"])
        asked = {name: re.findall(r"tools/ci/measure\.py antt antt/devloop\.sh (.*)", job) for name, job in jobs.items()}
        # AnTT's own test holds that programs, checks-1, checks-2 and all shares are together the whole run.
        checks = "${{ matrix.part != 'all' && format('--job=checks-{0}', matrix.part) || '' }}"
        packed = '--handed="$RUNNER_TEMP/handed"'
        expected = [], [f"--job=programs/3 {packed}"], [checks], [f'--job="tests-$SHARE" {packed}']
        self.assertEqual([*asked.values()], [*expected])
        self.assertIn("""\n        part: ${{ fromJSON(inputs.machine && '["all"]' || '[1, 2]') }}\n""", jobs["checks"])
        self.assertIn("\n        part: [1, 2, 3]\n", jobs["tests"])
        self.assertIn("\n          SHARE: ${{ matrix.part }}/${{ strategy.job-total }}\n", jobs["tests"])
        self.assertEqual([len(re.findall(r"\n        part: ", job)) for job in jobs.values()], [0, 0, 1, 1])
        # Each gets the file of its own share, and its own SHA-256. That is the first of the list for the first of them.
        handed = re.findall(
            r"\n          name: antt-programs-(\d)\n          path: .*/handed/(\d)-of-3\.tar\.zst\n", jobs["programs"]
        )
        self.assertEqual(handed, [("1", "1"), ("2", "2"), ("3", "3")])
        self.assertIn("\n          sha256sum 1-of-3.tar.zst 2-of-3.tar.zst 3-of-3.tar.zst | ", jobs["programs"])
        self.assertIn(
            "\n          name: antt-programs-${{ matrix.part }}\n          path: ${{ runner.temp }}/handed\n", jobs["tests"]
        )
        self.assertIn("HANDED_SHA256: ${{ fromJSON(needs.programs.outputs.sha256)[strategy.job-index] }}\n", jobs["tests"])

    def test_the_check_of_a_push_tests_the_tools_of_antts_gate(self):
        text = (CI.parents[1] / ".github/workflows/check.yml").read_text(encoding="utf-8")
        step = text.partition("      - name: Test the tools of AnTT's gate, if they change\n")[2].partition("\n\n")[0]
        script = textwrap.dedent(step.partition("        run: |\n")[2])
        with tempfile.TemporaryDirectory() as at:
            for name, body in (
                ("git", 'echo "$*" >> asked; exit "$CHANGED"'),
                ("python3", 'echo "$*" >> asked; [ "$RED" != "$2" ]'),
            ):
                Path(at, name).write_text(f"#!/bin/sh\n{body}\n")
                Path(at, name).chmod(0o755)
            tests = "-B antt/tools/test_tools.py", "-B antt/tools/par-tests/par_tests.py --cases"
            for changed, red, ran, status in (
                ("0", "", 0, 0),
                ("1", "", 2, 0),
                ("1", "antt/tools/test_tools.py", 1, 1),
                ("1", "antt/tools/par-tests/par_tests.py", 2, 1),
            ):
                Path(at, "asked").write_text("")
                env = {"PATH": f"{at}:{os.environ['PATH']}", "CHANGED": changed, "RED": red}
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=at, env=env)
                asked = Path(at, "asked").read_text().splitlines()
                self.assertEqual(asked, ["diff --quiet origin/main...HEAD -- antt/devloop.sh antt/tools", *tests[:ran]])
                self.assertEqual(done.returncode, status)

    def test_antts_gate_has_run_only_if_none_of_its_jobs_was_skipped(self):
        text = (CI.parents[1] / ".github/workflows/antt.yml").read_text(encoding="utf-8")
        ran = re.search(r"\n      ran:\n        description: .*\n        value: >-\n((?: {10}.*\n)+)", text)[1]
        ran = re.fullmatch(r"\$\{\{ (.*) \}\}", " ".join(ran.split()))[1].replace("&&", "and").replace("||", "or")
        ran = re.sub(r"\bjobs\.(\w+)\.outputs\.ran(\w*)", r"\1\2", ran).replace("inputs.", "")
        names = ("programs", "checks_1", "checks_2", "tests_1", "tests_2", "tests_3", "checks_all")
        self.assertEqual({*re.findall(r"\w+", ran)}, {"machine", "and", "or", *names})
        for machine, whole in (("", names[:-1]), ("a-label", names[-1:])):
            for said in itertools.product(("", "true"), repeat=len(names)):
                case = dict(zip(names, said), machine=machine)
                if machine and any(said[:-1]):
                    continue  # the job `checks` has one part on a large machine, and there are no other jobs
                expected = "true" if all(case[name] for name in whole) else ""  # as tools/ci/antt-gate reads it
                self.assertEqual(eval(ran, {}, case), expected, case)
        # Of outputs with one name GitHub keeps the last, so that one part would speak for another that is missing.
        checks, _, tests = text.partition("\n  checks:\n")[2].partition("\n  tests:\n")
        for job, parts in (checks, ("all", 1, 2)), (tests, (1, 2, 3)):
            outputs = re.search(r"\n    outputs:\n((?: {6}.*\n)+)", job)[1]
            self.assertEqual(outputs, "".join(f"      ran_{k}: ${{{{ steps.part.outputs.ran_{k} }}}}\n" for k in parts))
        self.assertNotRegex(text, r"\b(exclude|include):")
        # A job says so only after its part of the gate has passed.
        needed = r"(?:        if: \$\{\{ needs\.needed\.outputs\.needed \}\}\n)?"
        parts = re.findall(
            rf"        id: part\n{needed}(?:        env:\n(?: {{10}}.*\n)+)?        run: \|\n((?: {{10}}.*\n)+)", text
        )
        self.assertEqual(len(parts), 3)
        self.assertEqual(text.count("      ran: ${{ steps.part.outputs.ran }}\n"), 1)
        self.assertEqual(len(re.findall(r"echo ran.*=true", text)), 3)
        numbered = [(parts[1], "1"), (parts[1], "2"), (parts[1], "all"), *((parts[2], number) for number in "123")]
        for part, number in ((parts[0], ""), *numbered):
            script = re.sub(r"\$\{\{.*?\}\}", "", textwrap.dedent(part).replace("${{ matrix.part }}", number))
            says = f"ran_{number}=true\n" if number else "ran=true\n"
            for passes in (True, False):
                with self.subTest(script=script, passes=passes), tempfile.TemporaryDirectory() as folder:
                    at, output = Path(folder), Path(folder) / "output"
                    (at / "antt").mkdir()
                    asked = f'#!/bin/sh\necho "$*" >> "{at}/asked"\n'
                    for name, end in (("bin/rustup", "exit 0"), ("tools/ci/measure.py", f"exit {int(not passes)}")):
                        (at / name).parent.mkdir(parents=True)
                        (at / name).write_text(asked + end + "\n")
                        (at / name).chmod(0o755)
                    env = {
                        "PATH": f"{at}/bin:{os.environ['PATH']}",
                        "RUNNER_TEMP": folder,
                        "GITHUB_OUTPUT": str(output),
                        "SHARE": "1/3",
                    }
                    done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=at, env=env, capture_output=True)
                    self.assertRegex((at / "asked").read_text(), r"\nantt antt/devloop\.sh( --job=.*)?\n\Z")
                    self.assertEqual(done.returncode == 0, passes)
                    self.assertEqual(output.read_text() if output.exists() else "", says if passes else "")
        # Without the programs of each share their job is red, so that the tests can't be skipped unseen.
        script = text.partition("        id: packed\n")[2].partition("        run: |\n")[2].partition("\n\n")[0]
        script = textwrap.dedent(script)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            env = {"PATH": os.environ["PATH"], "RUNNER_TEMP": folder, "GITHUB_OUTPUT": str(output)}
            command = ["bash", "-eo", "pipefail", "-c", script]
            files = [Path(folder, "handed", f"{k}-of-3.tar.zst") for k in (1, 2, 3)]
            for number in range(3):
                self.assertNotEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)
                self.assertFalse(output.exists() and output.read_text())
                files[number].parent.mkdir(exist_ok=True)
                files[number].write_bytes(f"programs {number}".encode())
            self.assertEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)
            name, _, sums = output.read_text().partition("=")
            self.assertEqual((name, json.loads(sums)), ("sha256", [hashlib.sha256(it.read_bytes()).hexdigest() for it in files]))

    def test_antts_gate_runs_if_what_it_reads_has_changed(self):
        """./dev merge moves main to a commit whose run still goes, and a job of it may start again after that. The last job
        asks again whether the gate had to run, and is red if it had to and didn't."""
        workflow = ".github/workflows/tests.yml"
        text = (CI.parents[1] / workflow).read_text(encoding="utf-8")
        call = re.search(r"\n  antt:\n(    .*\n)+\n", text)[0]
        self.assertIn("\n    uses: ./.github/workflows/antt.yml\n", call)
        with tempfile.TemporaryDirectory() as folder:
            output, root = Path(folder) / "output", Path(folder) / "repository"
            root.mkdir()

            def git(*words):
                names = ("-c", "user.name=a", "-c", "user.email=a", "-c", "commit.gpgsign=false")
                command = ["git", *names, *words]
                return subprocess.run(command, cwd=root, check=True, capture_output=True, text=True).stdout.strip()

            def commit(file, content=None):
                (root / file).parent.mkdir(parents=True, exist_ok=True)
                before = (root / file).read_text() if (root / file).exists() else ""
                (root / file).write_text(before + "x" if content is None else content)
                git("add", ".")
                git("commit", "--quiet", "--message", "a")
                return git("rev-parse", "HEAD")

            def ask(main, head, *words, name="work", kind="branch"):
                """The script's status and what it wrote, with main and the checkout at these commits."""
                git("update-ref", "refs/remotes/origin/main", main)
                git("checkout", "--quiet", "--detach", head)
                output.write_text("")
                environment = {"PATH": os.environ["PATH"], "GITHUB_REF_NAME": name, "GITHUB_REF_TYPE": kind}
                environment["GITHUB_OUTPUT"] = str(output)
                done = subprocess.run([CI / "antt-gate", *words], cwd=root, env=environment, capture_output=True, text=True)
                return done.returncode, dict(line.split("=") for line in output.read_text().splitlines())

            git("init", "--quiet", "--initial-branch=work")
            commit(workflow, text)
            first = commit("antt/a")
            changed = commit("antt/a")
            later = commit("rattle/a")
            for main, head, name, kind, needed in (
                (first, changed, "work", "branch", True),
                (changed, later, "work", "branch", False),  # AnTT is main's
                (changed, changed, "work", "branch", True),  # after the merge, or on a branch that has nothing new
                (later, changed, "work", "branch", True),  # and main went on
                (later, later, "main", "branch", True),
                (changed, later, "main", "branch", True),  # and main has moved meanwhile
                (changed, later, "v1", "tag", True),
            ):
                with self.subTest(main=main, head=head, name=name):
                    said = {"needed": "true" if needed else "", "main": main}
                    self.assertEqual(ask(main, head, name=name, kind=kind), (0, said))
                    self.assertEqual(ask(main, head, main, said["needed"], name=name, kind=kind), (0, said))
                    # The fault: the gate didn't run, whatever it had to.
                    status, _ = ask(main, head, main, "", name=name, kind=kind)
                    self.assertEqual(status, int(needed))
            # A gate that wasn't needed stays so if main gets this commit before the last job asks, and one that says nothing of
            # main, or names a commit that main never had, is no answer.
            self.assertEqual(ask(later, later, changed, ""), (0, {"needed": "", "main": changed}))
            self.assertEqual(ask(first, changed, "", "")[0], 1)
            self.assertEqual(ask(first, changed, "", "true")[0], 1)
            self.assertEqual(ask(first, changed, changed, "")[0], 1)
            self.assertEqual(ask(first, later, changed, "")[0], 1)  # which has the same AnTT, so the gate would seem not needed
            self.assertEqual(ask(first, changed, first)[0], 1)
            # Each thing that it reads, and what it doesn't. None of the first may reach main without a run of all tests.
            for file, needed in (
                *((f"tools/ci/{name}", True) for name in ("antt-gate", "ledger.py", "make-room", "measure.py")),
                (".github/workflows/antt.yml", True),
                (".cargo/config.toml", True),
                ("Cargo.toml", True),
                ("tools/ci/tests.py", False),
                ("tools/antt/a", False),
                (workflow, False),
            ):
                with self.subTest(file):
                    git("checkout", "--quiet", "--detach", later)
                    self.assertEqual(ask(later, commit(file))[1]["needed"], "true" if needed else "")
                    self.assertTrue(file.startswith(merge.TESTED) or not needed)
            for content in (text.replace(call, call.replace("inputs.machine", "''")), text.replace(call, "\n"), "jobs:\n"):
                git("checkout", "--quiet", "--detach", later)
                self.assertEqual(ask(later, commit(workflow, content))[1]["needed"], "true")
            # Main and this commit are alike in that neither calls the gate, and that doesn't show that it needn't run.
            without = git("rev-parse", "HEAD")
            self.assertEqual(ask(without, commit("rattle/a"))[1]["needed"], "true")

    def test_the_reference_checks_share_nothing_but_the_completed_antt(self):
        text = (CI.parents[1] / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        model = text.split("\n  model:\n", 1)[1].split("\n  macos-std:\n", 1)[0]
        command = (
            "cargo build --release --locked --bin antt --config profile.release.lto=false --config profile.release.codegen-units=16"
        )
        build = model.index(command)
        self.assertEqual(text.count("profile.release.lto=false"), 1)
        start = model.index("On a large machine, start the reference's tests")
        check = model.index("tools/ci/measure.py reference rattle/reference/check.sh")
        self.assertLess(build, start)
        self.assertLess(start, check)
        for word in (
            "if: ${{ inputs.machine }}",
            'git worktree add --quiet --detach "$RUNNER_TEMP/reference"',
            'cd "$RUNNER_TEMP/reference"',
            "reference-tests rattle/reference/tests/run.sh || status=$?",
            "echo $status > ../status",
        ):
            self.assertIn(word, model[start:check])
        self.assertIn('[ "$MACHINE" ] || exec tools/ci/measure.py reference-tests rattle/reference/tests/run.sh', model[check:])
        self.assertIn('exit "$(< "$RUNNER_TEMP/status")"', model[check:])

    def test_a_large_machine_runs_all_tests_in_one_bazel(self):
        root = CI.parents[1]
        jobs = (root / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  compiler:\n")[2]
        gate = (root / ".github/workflows/antt.yml").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"part: .*inputs\.machine && '(.*?)'", jobs + gate), ["[1]", '["all"]'])
        # Each takes a runner of its own, and with too few of them the run would wait for hours.
        self.assertEqual((jobs + gate).count("    runs-on: ${{ inputs.machine || 'ubuntu-24.04' }}\n"), 4)
        self.assertIn("\n    with:\n      machine: ${{ inputs.machine }}\n", jobs)
        self.assertIn("has four jobs\n", (CI / "own-machine").read_text(encoding="utf-8"))
        # Nor may one stay away because it has nothing to do. own-machine waits until each of its runners has had its job.
        every = re.findall(r"(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)", jobs + gate.partition("\njobs:\n")[2])
        takes = {name: job for name, job in every if "    runs-on: ${{ inputs.machine || " in job}
        conditions = {name: re.findall(r"^    if: \$\{\{ (.*) \}\}$", job, re.MULTILINE) for name, job in takes.items()}
        full = "!inputs.targets"  # the compiler's job, which was cut off above, has this too
        checks = "needs.needed.outputs.needed || inputs.machine"
        self.assertEqual(conditions, {"test": [full], "model": [f"{full} && !inputs.checked_by"], "checks": [checks]})
        # There it does nothing at all, not even what could fail. So the whole condition of each step counts.
        when = [re.search(r"(?m)^ *if: \$\{\{ (.*) \}\}$", step) for step in takes["checks"].split("\n      - ")[1:]]
        needed = "needs.needed.outputs.needed"
        kept = f"!cancelled() && {needed}"
        self.assertEqual(
            [it and it[1] for it in when], [needed, "!inputs.machine", needed, kept, kept, f"{kept} && inputs.machine"]
        )
        # One Bazel would run those with this tag one by one, once all others have ended. What a test reserves can keep it alone
        # on a small machine: Bazel gives two thirds of the memory, there 10.7 GB, and starts one that wants more by itself.
        files = subprocess.run(
            ["git", "ls-files", "rattle/**BUILD.bazel", "rattle/**.bzl"], cwd=root, capture_output=True, text=True
        )
        self.assertGreater(len(files.stdout.split()), 100)
        texts = {name: (root / name).read_text(encoding="utf-8") for name in files.stdout.split()}
        self.assertEqual([name for name, text in texts.items() if re.search(r"""["']exclusive\b""", text)], [])
        for name in ("programs", "verdict"):
            reserved = re.findall(r'^ +"resources:memory:(\d+)",$', texts[f"rattle/tests/{name}/BUILD.bazel"], re.MULTILINE)
            self.assertEqual([int(megabytes) > 16000 for megabytes in reserved], [True], name)

    def test_a_run_names_one_compiler_as_its_own(self):
        # tools/ci/ready.py takes a hash of build/rattle for the compiler that a run used. On a Mac, or on ARM64, that file is
        # another one.
        scripts = sorted((CI.parents[1] / "rattle/targets").glob("*/tests/whole.sh"))
        self.assertGreater(len(scripts), 1)
        for script in scripts:
            for line in script.read_text(encoding="utf-8").splitlines():
                if re.match(r"\s*sha(256sum|sum )", line):
                    self.assertNotIn("build/rattle", line.partition("#")[0].split(), f"{script}: {line}")

    def test_workflows_of_one_run_keep_their_files_apart(self):
        """A release calls other workflows, and what they upload lies beside its own. An expression in a name isn't read."""
        folder = CI.parents[1] / ".github/workflows"

        def said(workflow, action, field):
            text = re.sub(r"\$\{\{.*?\}\}", "0", (folder / workflow).read_text(encoding="utf-8"))
            # The name of the next job isn't another name on this job's last step.
            parts = re.split(r"\n(?: +- |  [\w-]+:\n)", text)
            steps = [step.partition("with:")[2] for step in parts if f"actions/{action}-artifact@" in step]
            values = [re.findall(rf"""\n +(?:{field}): ["']?([^"'#\n]*[^"'#\s])""", step) for step in steps]
            self.assertEqual({len(found) for found in values} - {1}, set(), f"{workflow}: not one {field} for each {action}")
            return [found[0] for found in values]

        release = (folder / "release.yml").read_text(encoding="utf-8")
        called = re.findall(r"""uses: ["']?\./\.github/workflows/([^"'\s]+)""", release)
        uploads = {workflow: said(workflow, "upload", "name") for workflow in ("release.yml", *called)}
        names = [name for workflow in uploads for name in uploads[workflow]]
        self.assertEqual([name for name in names if names.count(name) > 1], [])
        # It may take theirs. They also run alone, so they take only their own.
        patterns = [(workflow, pattern) for workflow in uploads for pattern in said(workflow, "download", "name|pattern")]
        self.assertTrue(patterns)
        for workflow, pattern in patterns:
            before, one_of, after = re.fullmatch(r"([^{]*)(?:\{(.*)\})?(.*)", pattern).groups(default="")
            any_of = [before + one + after for one in one_of.split(",")]
            allowed = names if workflow == "release.yml" else uploads[workflow]
            for one in any_of:
                taken = {name for name in names if fnmatch.fnmatch(name, one)}
                self.assertTrue(taken and taken <= set(allowed), f"{workflow} takes {taken} by {one} in {pattern}")
        # tests.yml calls one too, whose files have names that none of its own begins like.
        own = (folder / "tests.yml").read_text(encoding="utf-8")
        self.assertEqual(set(said("antt.yml", "download", "name|pattern")), {"antt-programs-0"})  # for the 0, see said()
        self.assertEqual([name for name in said("antt.yml", "upload", "name") if not re.match("(costs-)?antt-", name)], [])
        self.assertEqual(re.findall(r"\n          name: (?:costs-)?antt-.*", own), [])

    def test_the_release_parts_only_need_their_own_rust_targets(self):
        text = (CI / "pack-release").read_text(encoding="utf-8")
        options = text[text.index("set -euo pipefail") : text.index('mkdir -p "$2"')]
        script = 'uname() { echo "$machine"; }\n' + options + 'printf "%s\\n" "${targets[@]}"'

        def run(machine, *args):
            return subprocess.run(
                ["bash", "-c", script, "pack", *args], env={**os.environ, "machine": machine}, capture_output=True
            )

        x86, arm, mac = b"x86_64-unknown-linux-musl", b"aarch64-unknown-linux-musl", b"aarch64-apple-darwin"
        for machine, part, wanted in (
            ("Linux x86_64", [], [x86, arm]),
            ("Linux x86_64", ["native"], [x86]),
            ("Linux x86_64", ["cross"], [x86, arm]),
            ("Linux aarch64", [], [arm, mac]),
            ("Linux aarch64", ["linux"], [arm]),
            ("Linux aarch64", ["finish"], [mac]),
            ("Darwin arm64", [], [mac]),
        ):
            done = run(machine, "0.3.0", "out", *part)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout.splitlines(), wanted)
        self.assertEqual(run("Linux armv7l", "0.3.0", "out").returncode, 2)
        for machine in ("Linux x86_64", "Linux aarch64", "Darwin arm64"):
            for bad in ([], ["v"], ["v", "out", ""], ["v", "out", "both"], ["v", "out", "linux", "finish"]):
                self.assertEqual(run(machine, *bad).returncode, 2)
            if machine != "Linux aarch64":
                for part in ("linux", "finish"):
                    self.assertEqual(run(machine, "0.3.0", "out", part).returncode, 2)
            if machine != "Linux x86_64":
                for part in ("native", "cross"):
                    self.assertEqual(run(machine, "0.3.0", "out", part).returncode, 2)

    @unittest.skipUnless(shutil.which("sha256sum") and (sys.platform == "linux" or shutil.which("gsed")), "uses GNU sed on Linux")
    def test_each_archive_puts_its_hash_in_the_installer(self):
        pack = (CI / "pack-release").read_text(encoding="utf-8")
        script = "set -o pipefail; out=$PWD; file=$2\n"
        if shutil.which("gsed"):
            script += 'sed() { gsed "$@"; }\n'
        script += pack[pack.index("  sum=${1%-linux}") :].partition("\n}")[0]
        template = (CI / "install.sh").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            installer = Path(folder, "install.sh")
            for target, key in (("x86_64-linux", "x86_64"), ("aarch64-linux", "aarch64"), ("aarch64-macos", "aarch64_macos")):
                file = f"rattled-0.3.0-{target}.tar." + ("xz" if target == "aarch64-macos" else "zst")
                Path(folder, file).write_bytes(target.encode())
                args = ["pack", target, file]
                installer.write_text(template)
                subprocess.run(["bash", "-euc", script, *args], cwd=folder, capture_output=True, check=True)
                digest = hashlib.sha256(target.encode()).hexdigest()
                self.assertEqual(installer.read_text(), template.replace(f"{key}=''", f"{key}={digest}"))
                for text, setup, error in (
                    (template.replace(f"{key}=''", ""), "", b"install.sh"),
                    (template, "sha256sum() { echo bad; }\n", b"SHA-256"),
                    (template, f"sha256sum() {{ echo {digest}; return 1; }}\n", b"SHA-256"),
                ):
                    installer.write_text(text)
                    failed = subprocess.run(["bash", "-euc", setup + script, *args], cwd=folder, capture_output=True)
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertIn(file.encode(), failed.stderr)
                    self.assertIn(error, failed.stderr)
                    self.assertEqual(installer.read_text(), text)

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_each_copy_of_the_installer_has_its_own_three_archives(self):
        script = (
            (CI / "pack-release").read_text(encoding="utf-8").split("# Check the release before writing its list of hashes.")[1]
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            command = ["bash", "-euc", "set -o pipefail; out=$PWD; version=0.3.0\n" + script]
            empty = subprocess.run(command, cwd=root, capture_output=True)
            self.assertNotEqual(empty.returncode, 0)
            self.assertIn(b"found 0", empty.stderr)
            self.assertFalse((root / "SHA256SUMS").exists())
            for name in ("antt", "antt-core", "checked.tar.gz"):
                (root / name).write_bytes(b"program")
            installer = (CI / "install.sh").read_text(encoding="utf-8").replace("version=''", "version=0.3.0")
            archives = {
                "x86_64": "x86_64-linux.tar.zst",
                "aarch64": "aarch64-linux.tar.zst",
                "aarch64_macos": "aarch64-macos.tar.xz",
            }
            for name, suffix in archives.items():
                archive = root / f"rattled-0.3.0-{suffix}"
                archive.write_bytes(name.encode())
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                installer = installer.replace(f"{name}=''", f"{name}={digest}")
            (root / "install.sh").write_text(installer, encoding="utf-8")
            sums = root / "SHA256SUMS"
            subprocess.run(command, cwd=root, capture_output=True, check=True)
            self.assertEqual(len(sums.read_bytes().splitlines()), 7)
            subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=root, capture_output=True, check=True)
            sums.unlink()
            for suffix in archives.values():
                archive = root / f"rattled-0.3.0-{suffix}"
                saved = archive.read_bytes()
                archive.write_bytes(b"another machine's file")
                self.assertNotEqual(subprocess.run(command, cwd=root, capture_output=True).returncode, 0, suffix)
                self.assertFalse(sums.exists())
                archive.write_bytes(saved)
            for change in (
                "#!/bin/bash\n",
                installer + "\nversion=0.2.0\n",
                installer + "\naarch64_macos=" + "a" * 64 + "\n",
                installer.replace("version=0.3.0", "version=0.3.1"),
            ):
                (root / "install.sh").write_text(change, encoding="utf-8")
                self.assertNotEqual(subprocess.run(command, cwd=root, capture_output=True).returncode, 0)
                self.assertFalse(sums.exists())
            (root / "install.sh").write_text(installer, encoding="utf-8")
            for file in ("checked.tar.gz", "antt", "antt-core"):
                (root / file).write_bytes(b"")
                failed = subprocess.run(command, cwd=root, capture_output=True)
                self.assertNotEqual(failed.returncode, 0)
                self.assertIn(file.encode(), failed.stderr)
                self.assertFalse(sums.exists())
                (root / file).write_bytes(b"program")
            (root / ".extra").touch()
            failed = subprocess.run(command, cwd=root, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn(b".extra", failed.stderr)
            self.assertFalse(sums.exists())

    def test_the_same_antt_key_is_used_to_find_it_and_to_keep_it(self):
        folder = CI.parents[1] / ".github/workflows"
        tests = (folder / "tests.yml").read_text(encoding="utf-8")
        arm = (folder / "arm64-linux.yml").read_text(encoding="utf-8")
        mac = (folder / "macos.yml").read_text(encoding="utf-8")
        # A named trial fills the cache that the full run and the two cross builds can read.
        self.assertEqual(tests.count("image=$(tools/ci/compiler-inputs image)"), 2)
        for commit in ('main=$(cd "$base" && ', "current=$("):  # the job that makes the compiler again goes by the wide one
            self.assertIn(f"{commit}tools/ci/compiler-inputs wide)\n", tests)
        self.assertEqual(tests.count('=parts-$image"'), 2)
        self.assertEqual(tests.count("name: ${{ steps.build.outputs.parts }}"), 2)
        # There Bazel makes one of the images, from more than the list has that Cargo's is made from.
        self.assertIn("image=$(../../tools/ci/compiler-inputs wide)", arm)
        self.assertIn("image=$(../../tools/ci/compiler-inputs wide)", mac)
        self.assertIn("image=$({ tools/ci/compiler-inputs wide && xcodebuild -version; }", mac)
        # kept_antt.py makes the name of AnTT for each system, and says it to the step that keeps it.
        for workflow in (tests, arm, mac):
            self.assertIn("run: tools/ci/kept_antt.py find\n", workflow)
            self.assertNotRegex(workflow, r"earlier\.py \"antt-|compiler-inputs antt")
        script = (CI / "get-compiler").read_text(encoding="utf-8")
        self.assertNotIn('compiler-inputs" antt', script)
        self.assertIn('"$tools/compiler-inputs" image > build/inputs', script)
        self.assertIn('"$tools/compiler-inputs" wide > build/wide', script)
        compiler = (folder / "compiler.yml").read_text(encoding="utf-8")
        for kind, file in (("image", "inputs"), ("wide", "./wide")):  # what get-compiler looks for in what is published
            self.assertIn(f'"$GITHUB_WORKSPACE/tools/ci/compiler-inputs" {kind} > {file}\n', compiler)
        self.assertIn("-c inputs wide stage2/{antt.shims,rattle.imports} cargo/release/antt", compiler)
        self.assertIn('earlier "parts-$(< build/inputs)"', script)

    def test_another_recipe_makes_another_compiler(self):
        hashes = set()
        with tempfile.TemporaryDirectory() as folder:
            starts = (CI.parents[1] / ".github/workflows/compiler.yml").read_text(encoding="utf-8").partition("paths: [")[2]
            for name in ("compiler-inputs", "get-compiler", "earlier.py"):
                self.assertIn(f"tools/ci/{name}", starts.partition("]")[0])  # so that main has a published one
                shutil.copy(CI / name, folder)
            for name, text in (("earlier.py", ""), ("earlier.py", "\n# x\n"), ("get-compiler", "\nprintf x >> build/rattle\n")):
                with open(Path(folder, name), "a", encoding="utf-8") as recipe:
                    recipe.write(text)
                for words in ([], ["wide"], ["antt"]):  # but not the image's own, since only what makes it counts there
                    command = [Path(folder, "compiler-inputs"), *words]
                    hashes.add(subprocess.run(command, cwd=CI, check=True, capture_output=True).stdout)
        self.assertEqual(len(hashes), 9)

    def test_the_release_cache_tests_still_find_each_rule_they_take_out(self):
        rattle = CI.parents[1] / "rattle"
        runner = (rattle / "rattle-run").read_text(encoding="utf-8")
        tests = (rattle / "tests/release/kept.sh").read_text(encoding="utf-8")
        # The first quoted word of each 'without' call is literal, or comes from one of these two arrays.
        words = re.findall(r"""^ *(?:without |(?:rule|runs_on)=\()(['"])(.*?)\1""", tests, re.MULTILINE)
        rules = [word for _, word in words if word not in ("${runs_on[@]}", "${rule[@]}")]
        self.assertGreaterEqual(len(rules), 10)
        for word in rules:
            with self.subTest(word=word):
                self.assertEqual(runner.count(word), 1)

    def test_an_argument_never_takes_the_place_of_a_tests_own(self):
        """`bazel test --test_arg` adds one behind those of the rule, and such a test ran another part of itself then."""
        tests = CI.parents[1] / "rattle/tests"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "hashes").write_text("own 0 One.antt\nother 1 Two.antt Three.antt\n", encoding="utf-8")
            rules = ["made", "own", root, "other", root]

            def ended(*command, **settings):
                environment = {"PATH": os.environ["PATH"], "RATTLE": "none", "LOGIC_HASHES": "hashes"} | settings
                return subprocess.run(["bash", *command], cwd=root, env=environment, capture_output=True, text=True)

            baseline, parts = (
                {"": "", "--baseline": "--baseline"},
                {"within": "links_again", "first": "first_answer", "past": "past"},
            )
            for name, known in (
                ("unproved/incremental.sh", baseline),
                ("unproved/entries.sh", baseline),
                ("unproved/sessions.sh", baseline),
                ("unproved/kept_sessions.sh", parts),
                ("release/kept.sh", {"": "", "all": "1"}),
            ):
                text = (tests / name).read_text(encoding="utf-8")
                # Its look at the arguments, and then what it goes by. In the last one of unproved/, that is the cases themselves.
                script = text.partition("\nesac\n")[0] + '\nesac\n[ "$folder" = made ]\n'
                if known is parts:
                    cases = re.findall(r"^case \$1 in\n.*?^esac\n", text, re.MULTILINE | re.DOTALL)
                    self.assertEqual(len(cases), 1)
                    script += f'command_not_found_handle() {{ echo "$1"; }}\n{cases[0]}'
                else:
                    script += 'echo "${level-}${all-}"\n'
                for word, chosen in known.items():
                    own = [word] if word else []
                    with self.subTest(name=name, own=own):
                        found = ended("-c", script, "test", *rules, *own)
                        self.assertEqual((found.returncode, found.stderr, found.stdout.splitlines()[0]), (0, "", chosen))
                    others = ("", "x", "--baseline", "all", "first", "without-disks")
                    for more in ([[it] for it in others], [["x", "."], ["own", root]], [["", ""]]):
                        for words in (own + it for it in more):
                            if words in ([it] for it in known if it):
                                continue
                            with self.subTest(name=name, words=words):
                                found = ended(tests / name, *rules, *words)
                                self.assertEqual((found.returncode, found.stderr), (1, ""))
                                self.assertRegex(found.stdout, r"^error: .* argument.*, and it got: .*\n$")
                    with self.subTest(name=name, own=own, fewer="libraries"):
                        self.assertNotEqual(ended("-c", script, "test", *rules[:3], *own).returncode, 0)
                        self.assertNotEqual(ended("-c", script, "test", *rules, *own, LOGIC_HASHES="none").returncode, 0)
            self.assertEqual([it.name for it in root.iterdir()], ["hashes"])

    def test_the_release_cache_tests_leave_nothing_out_unasked(self):
        script = CI.parents[1] / "rattle/tests/release/kept.sh"
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "hashes").write_text("own 0 One.antt\n", encoding="utf-8")
            for setting in ("", "0", "yes"):
                with self.subTest(setting=setting):
                    environment = {"PATH": os.environ["PATH"], "RATTLE": "none", "LOGIC_HASHES": "hashes", "WITHOUT_DISKS": setting}
                    command = ["bash", script, "made", "own", folder, "all"]
                    ended = subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True)
                    self.assertEqual(ended.returncode, 1, ended)
                    self.assertRegex(ended.stdout, "^error: WITHOUT_DISKS")
                    self.assertFalse(Path(folder, "made").exists())

    def test_the_release_cache_test_looks_at_both_runs_on_each_small_disk(self):
        """The real kept.sh, from its arguments to its last line, without the cases before and after the disks. Stand-ins for
        the system and for rattle-run write down what it asks of them, and $FAULT says where one of them fails."""
        rattle = CI.parents[1] / "rattle"
        script = (rattle / "tests/release/kept.sh").read_text(encoding="utf-8")
        goes_on, disks = '\n[ -n "$all" ] || finish\n', "\necho '== small disks'\n"
        beginning, rest = script.split("\n[ ! -e \"$kept\" ] || wrong '--disk-cache=off kept something'\n")
        before, long_part = rest.split(goes_on)
        between, rest = long_part.split(disks)
        call, after = rest.split("\necho '== several at once'\n")
        after, _, last = after.rstrip("\n").rpartition("\n")
        script = f"{beginning}{goes_on}{disks}{call}\n{last}\n"
        for cases in (before, between, after):  # what isn't run here may end the script only as a failure, and forget none
            cases = re.sub(r"<< '(\w+)'\n.*?^\1\n|^ *#.*?\n", "\n", f"{cases}\n", flags=re.MULTILINE | re.DOTALL)
            self.assertEqual(re.findall(r".*\b(?:finish\b|exit\b(?! 1\b)).*", cases), [])
            self.assertEqual(re.findall(r".*(?<!\()\bfailed=(?!1\b).*", cases), [])  # a subshell may begin with none
        stand_ins = {
            "system/unshare": """
                echo "unshare ${*:1:3} ${size:-}" >> "$ASKED"
                [ "$FAULT" != "unshare ${size:-}" ] || { echo "no permission" >&2; exit 1; }
                shift 3
                exec "$@"
            """,
            "system/mount": """
                echo "mount ${*:1:5}" >> "$ASKED"
                [ "$FAULT" != "mount $size" ] || exit 1
                rm -rf "$6" && mkdir -p "$6"
            """,
            "system/du": "",
            "rattle-run": """
                echo "$2 ${size:-}" >> "$ASKED"
                [ "$FAULT" != "$2 ${size:-}: 7 before it writes" ] || exit 7
                [ -e "$XDG_CACHE_HOME/files" ] && took=yes || took=no
                [ "$FAULT" != "$2 ${size:-}: took=$took is wrong" ] || took=$([ $took = yes ] && echo no || echo yes)
                [ $took = no ] || echo 'note: this takes the proofs of an earlier run that still hold'
                [ "${size:-}" != 100m ] || touch "$XDG_CACHE_HOME/files"
                [ "$FAULT" != "$2 ${size:-}: nothing written" ] || exit 0
                sleep 0.02 # for a later time than what was there before
                echo program > "$2"
                [ "$FAULT" != "$2 ${size:-}: other bytes" ] || echo more >> "$2"
                [ "$FAULT" != "$2 ${size:-}: 7 after it writes" ] || exit 7
            """,
        }
        options = "--user --map-root-user --mount"
        sizes = ("16k", "1m", "100m")
        asks = ["clean ", f"unshare {options} "]
        for size in sizes:
            asks += [
                f"unshare {options} {size}",
                f"mount -t tmpfs -o mode=700,size={size} full",
                f"full_first {size}",
                f"kept {size}",
            ]
        ends = ("7 before it writes", "7 after it writes", "nothing written", "other bytes")
        faults = [f"{command} {size}" for size in sizes for command in ("unshare", "mount")]
        faults += [f"{name} {size}: {how}" for size in sizes for name in ("full_first", "kept") for how in ends]
        faults += [f"kept {size}: took={'yes' if size == '100m' else 'no'} is wrong" for size in sizes]

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        (root / "bazel/release/library").mkdir(parents=True)
        (root / "bazel/release/library/core.rti").touch()
        (root / "tests").symlink_to(rattle / "tests")
        (root / "system").mkdir()
        for name, text in stand_ins.items():
            (root / name).write_text(f"#!/usr/bin/env bash\n{textwrap.dedent(text)}", encoding="utf-8")
            (root / name).chmod(0o755)
        (root / "kept.sh").write_text(script, encoding="utf-8")
        (root / "hashes").write_text("own 0 One.antt\n", encoding="utf-8")
        environment = {"PATH": f"{root}/system:{os.environ['PATH']}", "RATTLE": "none", "LOGIC_HASHES": "hashes"}

        def ended(*words, fault="", **settings):
            own = Path(tempfile.mkdtemp(dir=root))
            settings |= {"ASKED": f"{own}/asked", "FAULT": fault}
            command = ["bash", "kept.sh", own / "made", "own", root / "system", *words]
            found = subprocess.run(command, cwd=root, env=environment | settings, capture_output=True, text=True)
            return found.returncode, found.stdout, (own / "asked").read_text(encoding="utf-8").splitlines()

        status, said, asked = ended("all")
        self.assertEqual((status, asked), (0, asks), said)
        self.assertEqual(re.findall("^a disk of (.*)$", said, re.MULTILINE), [*sizes])
        self.assertTrue(said.endswith("\n== the end, failed: 0\n"), said)
        self.assertNotIn("WRONG", said)
        status, said, asked = ended()
        self.assertEqual((status, said, asked), (0, "== the end, failed: 0\n", ["clean "]))
        left_out = "== the end, failed: 0\n3 cases left out, those with small disks, since WITHOUT_DISKS is set\n"
        for fault in ("", "unshare "):  # also where it could make them
            with self.subTest(left_out=fault):
                status, said, asked = ended("all", fault=fault, WITHOUT_DISKS="1")
                self.assertEqual((status, said, asked), (0, f"== small disks\n{left_out}", ["clean "]))
        status, said, asked = ended("all", fault="unshare ")
        self.assertEqual((status, asked), (1, asks[:2]))
        self.assertRegex(said, r"(?s)\nWRONG: 3 cases can't run, .*: no permission\n.*\n== the end, failed: 1\n$")
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for fault, (status, said, asked) in zip(faults, pool.map(lambda fault: ended("all", fault=fault), faults)):
                with self.subTest(fault=fault):
                    # One bad disk doesn't keep it from trying the others. Without that disk nothing runs on it.
                    self.assertEqual((status, re.findall("^a disk of (.*)$", said, re.MULTILINE)), (1, [*sizes]), said)
                    which, size = fault.split(":")[0].split()
                    left_out = {"unshare": ("mount ", "full_first ", "kept "), "mount": ("full_first ", "kept ")}.get(which, ())
                    lost = [it for it in asks if it.startswith(left_out) and re.search(rf"[ =]{size}\b", it)]
                    self.assertEqual(asked, [it for it in asks if it not in lost], said)
                    self.assertTrue(said.endswith("\n== the end, failed: 1\n"), said)
                    words = ["it is otherwise than"] if fault.startswith("kept") else ["the first run with it is otherwise than"]
                    if "took=" in fault:
                        words = ["whether it took files: "]
                    if fault.startswith(("unshare", "mount")):  # and then nothing of the size before may pass for a run
                        words += [f"no disk of {fault.split()[1]}", "it is otherwise than", "whether it took files: "]
                    for it in words:
                        self.assertIn(f"WRONG: {it}", said)

    def test_the_release_cache_test_tells_two_runs_apart(self):
        script = (CI.parents[1] / "rattle/tests/release/kept.sh").read_text(encoding="utf-8")
        alike = re.findall(r"^alike\(\) \{\n.*?\n\}\n", script, re.MULTILINE | re.DOTALL)
        self.assertEqual(len(alike), 1)
        both = {
            f"{run}{end}": text for run in ("one", "other") for end, text in (("", "program"), (".status", "0"), (".rest", "said"))
        }
        nothing, refused = {"one": None, "other": None}, {"one.status": "7", "other.status": "7"}
        for change, older, same in (
            ({}, (), "both pass"),
            (nothing | refused, (), "both are refused"),
            (nothing, (), None),
            (refused, (), None),
            (nothing | {"other.status": "7"}, (), None),
            (nothing | refused | {"other.status": "1"}, (), None),
            (nothing | refused | {"other.rest": "other words"}, (), None),
            (refused | {"one": None}, (), None),
            (refused | {"other": None}, (), None),
            ({"one": None}, (), None),
            ({"other": None}, (), None),
            ({"other": "another"}, (), None),
            ({"one.status": "7"}, (), None),
            ({"other.status": "7"}, (), None),
            ({"other.status": None}, (), None),
            (nothing | {"one.status": None, "other.status": None}, (), None),
            ({"other.rest": "other words"}, (), None),
            ({}, ("other",), None),  # from an earlier run
            ({}, ("one", "other"), None),
        ):
            with self.subTest(change=change, older=older), tempfile.TemporaryDirectory() as folder:
                for name, text in (both | {"one.began": "", "other.began": ""} | change).items():
                    if text is not None:
                        Path(folder, name).write_text(text, encoding="utf-8")
                        when = 2 if name.endswith(".began") else 1 if name in older else 3
                        os.utime(Path(folder, name), (when, when))
                for words, expected in (("one other", "both pass"), ("one other refused", "both are refused")):
                    command = ["bash", "-euo", "pipefail", "-c", f"{alike[0]}alike {words}"]
                    ended = subprocess.run(command, cwd=folder, capture_output=True, text=True)
                    self.assertEqual(ended.returncode == 0, same == expected, (words, ended))

    def test_the_release_cache_test_takes_no_missing_programs_for_equal(self):
        """Its real comparisons, with runs that end in each way. Only one way is right: for most, that both make a program."""
        script = (CI.parents[1] / "rattle/tests/release/kept.sh").read_text(encoding="utf-8")

        def part(pattern):
            found = re.findall(f"^{pattern}", script, re.MULTILINE | re.DOTALL)
            self.assertEqual(len(found), 1, pattern)
            return found[0]

        functions = "".join(part(rf"{name}\(\) \{{\n.*?\n\}}\n") for name in ("wrong", "alike", "same", "edited", "one", "two"))
        stand_ins = """
            set -euo pipefail
            failed=0 all=1
            again() { mkdir -p programs; }
            apply() { :; }
            uname() { echo x86_64; }
            run() {
              local ends=$SECOND
              [[ $1 != clean* ]] || ends=$FIRST
              touch -t 200001010000 "$1.began"
              [ "$ends" != interrupted ] || return 0
              case $ends in passes) echo 0 ;; *) echo "${ends##* }" ;; esac > "$1.status"
              [ "$ends" != passes ] || echo program > "$1"
              echo said | tee "$1.rest" "$1.said" "$1.time" > words
              echo 0 > "$1.made"
              [[ $1 = clean* ]] && echo no > "$1.took" || echo yes > "$1.took"
            }
            run clean
        """
        kills = "after runs that were killed at some moment"
        ways = ("passes", "nothing with 0", "nothing with 7")
        cases = {
            "-O3": (part(r'\[ "\$\(uname -m\)" != x86_64 \] \|\| \{\n.*?\n\}\n'), "passes"),
            "killed": (part(rf"run kept\nalike [^\n]* \|\| wrong '{kills}'\n"), "passes"),
            "four": (part(r'for it in 1 2 3 4; do run "side\$it" & done\nwait\nfor [^\n]*\n'), "passes"),
            "two": ("run clean1\nrun clean2\ntwo\n", "passes"),
            "one": ("one title yes\n", "passes"),
            "an edit that passes": ("edited title - -\n", "passes"),
            "an edit that doesn't": ("edited title said -\n", "nothing with 7"),
        }
        for (name, (lines, right)), first, second in itertools.product(cases.items(), ways, ways):
            with self.subTest(name=name, first=first, second=second), tempfile.TemporaryDirectory() as folder:
                command = ["bash", "-c", f"{functions}{textwrap.dedent(stand_ins)}{lines}exit $failed\n"]
                environment = {"PATH": os.environ["PATH"], "FIRST": first, "SECOND": second}
                ended = subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True)
                self.assertEqual(ended.returncode, int((first, second) != (right, right)), ended)
                self.assertEqual("WRONG: " in ended.stdout, ended.returncode == 1, ended)
        for name, runs in (("four", "1234"), ("two", "12")):  # which go on at once. Each that was interrupted is named
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                command = ["bash", "-c", f"{functions}{textwrap.dedent(stand_ins)}{cases[name][0]}exit $failed\n"]
                environment = {"PATH": os.environ["PATH"], "FIRST": "passes", "SECOND": "interrupted"}
                ended = subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True)
                self.assertEqual(ended.returncode, 1, ended)
                self.assertEqual(re.findall(rf"^WRONG: run (.) of {name} differs$", ended.stdout, re.M), [*runs], ended)
                self.assertEqual(re.findall(r"^\w+(.) has not ended$", ended.stdout, re.M), [*runs], ended)

    def test_the_release_cache_test_takes_no_record_of_the_round_before(self):
        """Two runs at once, in two rounds. In one round one of them is interrupted before some record, or lacks it alone, or has
        another line in it."""
        script = (CI.parents[1] / "rattle/tests/release/kept.sh").read_text(encoding="utf-8")
        found = [
            re.findall(rf"^{name}\(\) \{{\n.*?\n\}}\n", script, re.MULTILINE | re.DOTALL)
            for name in ("wrong", "alike", "two", "run")
        ]
        found.append(re.findall(r"^\[ \"\$\(uniq two\)\" = .*\n", script, re.MULTILINE))
        self.assertEqual([len(it) for it in found], [1, 1, 1, 1, 1])
        # The stand-in writes what the real one does, in its order. Each round has times of its own.
        records = ("began", "made", "program", "status", "time", "took", "rest")
        first_written = {it: found[3][0].index(f"$1.{it}" if it != "program" else '--output "$1"') for it in records}
        self.assertEqual(sorted(records, key=first_written.get), list(records))
        stand_ins = """
            set -euo pipefail
            failed=0 round=0
            run() {
              local it
              for it in began made program status time took rest; do
                [ "$round $1 $it" != "$STOPS" ] || return 0
                [[ ,$LACKS, != *",$round $1 $it,"* ]] || continue
                case $it in
                  began) touch -t "2000010100${round}0" "$1.began" ;;
                  program) echo program > "$1" && touch -t "2000010100${round}5" "$1" ;;
                  status | made) echo 0 > "$1.$it" ;;
                  took) echo yes > "$1.$it" ;;
                  *) echo "$it" > "$1.$it" ;;
                esac
                [ "$round $1 $it" != "$TWICE" ] || echo more >> "$1.$it"
              done
            }
            run clean1
            run clean2
            for round in 1 2; do two; done
        """
        words = ["bash", "-c", "".join(it[0] for it in found[:3]) + textwrap.dedent(stand_ins) + found[4][0] + "exit $failed\n"]
        cases = [("LACKS", [], "1")]
        for number in "12":
            cases += [("STOPS", [it], number) for it in records]
            # It looks at no time. And without `began` any program counts as new, so that one matters only with the program.
            cases += [("LACKS", [it], number) for it in records if it not in ("began", "time")]
            cases.append(("LACKS", ["began", "program"], number))
        cases += [("TWICE", [it], "2") for it in ("made", "took")]  # only after the second round is this compared
        for (how, of, number), run in itertools.product(cases, "12"):
            with self.subTest(how=how, records=of, round=number, run=run), tempfile.TemporaryDirectory() as folder:
                environment = {"PATH": os.environ["PATH"], "STOPS": "", "LACKS": "", "TWICE": ""}
                environment[how] = ",".join(f"{number} pair{run} {it}" for it in of)
                ended = subprocess.run(words, cwd=folder, env=environment, capture_output=True, text=True)
                self.assertEqual(ended.returncode, int(of != []), ended)
                if how == "TWICE":
                    self.assertIn("WRONG: each should take all of its own files", ended.stdout)
                else:
                    self.assertEqual({*re.findall(r"^WRONG: run (.) of two ", ended.stdout, re.M)}, {run} if of else set(), ended)
                self.assertEqual(ended.stdout.count("took files: "), 4, ended)

    def test_the_release_cache_test_wants_each_record_of_a_run_by_itself(self):
        script = (CI.parents[1] / "rattle/tests/release/kept.sh").read_text(encoding="utf-8")
        functions = [re.findall(rf"^{it}\(\) \{{\n.*?\n\}}\n", script, re.M | re.S) for it in ("wrong", "alike", "same")]
        self.assertEqual([len(it) for it in functions], [1, 1, 1])
        head = "set -euo pipefail\nfailed=0\n" + "".join(it[0] for it in functions)

        def ended(lines, records):
            with tempfile.TemporaryDirectory() as folder:
                for name, text in records.items():
                    Path(folder, name).write_text(text, encoding="utf-8")
                command = ["bash", "-c", f"{head}{lines}\nexit $failed\n", "test", "", "such words", "", "such words"]
                done = subprocess.run(command, cwd=folder, env={"PATH": os.environ["PATH"]}, capture_output=True, text=True)
            return done.returncode, "WRONG: " in done.stdout

        # Two runs that make the same.
        said = {"status": "1\n", "rest": "no\n", "said": "no\n", "time": "1 ms\n", "made": "3\n"}
        whole = {f"{name}.{it}": text for name in ("clean", "kept") for it, text in said.items()}
        whole |= {"clean.took": "no\n", "kept.took": "yes\n"}
        self.assertEqual(ended("same yes refused", whole), (0, False))
        for name in whole:
            if not name.endswith(".said"):  # of which the real run makes `rest`
                with self.subTest(lacks=name):
                    lacks = {it: text for it, text in whole.items() if it != name}
                    self.assertEqual(ended("same yes refused", lacks), (1, True))

        # Each place that only wants a run to fail.
        places = re.findall(r"^ *(\[.*\$\(< (?:clean|kept)\.status\)\" != 0 \].*(?:(?<=\|\|)\n.*)?)\n", script, re.M)
        self.assertEqual(len(places), 5)
        for lines in places:
            for status, right in (("1\n", True), ("0\n", False), ("", False), (None, False)):
                records = {f"{name}.said": "such words, which is out of date\n" for name in ("clean", "kept")}
                records |= {f"{name}.status": status for name in ("clean", "kept") if status is not None}
                with self.subTest(lines=lines, status=status):
                    self.assertEqual(ended(lines, records), (int(not right), not right))

    def test_the_release_cache_test_knows_why_the_next_run_is_refused(self):
        """With the other library both runs prove the functions, and are refused after that. To stop before says nothing of it."""
        script = (CI.parents[1] / "rattle/tests/release/kept.sh").read_text(encoding="utf-8")
        parts = [rf"{name}\(\) \{{\n.*?\n\}}\n" for name in ("wrong", "alike", "same")]
        parts.append(r"echo '== the next run, with that library'.*?\n(?=eval )")
        found = [re.findall(f"^{part}", script, re.MULTILINE | re.DOTALL) for part in parts]
        self.assertEqual([len(it) for it in found], [1] * len(parts))
        stand_in = """
            set -euo pipefail
            failed=0
            run() {
              local ends=$SECOND
              [ "$1" != clean ] || ends=$FIRST
              : | tee "$1.began" "$1.said" "$1.rest" > "$1.time"
              echo "${ends% *}" > "$1.status"
              echo "${ends#* }" > "$1.made"
              echo no > "$1.took"
            }
            run clean
        """
        *functions, case = (it[0] for it in found)
        script = f"{''.join(functions)}{textwrap.dedent(stand_in)}{case}exit $failed\n"
        right, ways = "1 52", ("1 52", "1 -", "7 -", "139 -", "7 52", "139 52", "0 52", "1 0")
        for first, second in itertools.product(ways, ways):
            with self.subTest(first=first, second=second), tempfile.TemporaryDirectory() as folder:
                environment = {"PATH": os.environ["PATH"], "FIRST": first, "SECOND": second}
                ended = subprocess.run(["bash", "-c", script], cwd=folder, env=environment, capture_output=True, text=True)
                self.assertEqual(ended.returncode, int((first, second) != (right, right)), ended)
                self.assertEqual("WRONG: " in ended.stdout, ended.returncode == 1, ended)

    def test_only_a_whole_copy_of_kept_proofs_takes_their_place(self):
        """rattle-run's own functions, over kept proofs that something happened to. The compiler refuses a folder with more than a
        check leaves, so such a copy would stop a build that has nothing wrong with it."""
        runner = (CI.parents[1] / "rattle/rattle-run").read_text(encoding="utf-8")
        functions = runner.partition("\nhash=(sha256sum)\n")[2].partition("\n# answers: ")[0]
        self.assertIn("\nkeep_proofs() (\n", functions)
        script = f"""
            set -euo pipefail
            system=$(uname) hash=(sha256sum)
            {functions}
            mkdir -p made/carried
            echo proof | tee made/Own.oantt made/carried/Own.oantt > other.oantt
            files=$PWD/rattled/kept/state/files
            {{ eval "$BEFORE"; keep_proofs "$PWD/rattled/kept" "$PWD/made"; }} || {{ echo keeps nothing; exit; }}
            eval "$AFTER"
            mkdir work
            if take_kept "$PWD/rattled/kept" "$PWD/work/cache"; then
              diff -r made work/cache && echo takes them
            else
              [ -z "$(ls -A work)" ] && echo takes nothing
            fi
            """
        others = {
            "a folder": "mkdir {0}/more",
            "a folder in a folder": "mkdir {0}/carried/more",
            "a pipe": "mkfifo {0}/Pipe.oantt",
            "a link to another file": "ln -s ../other.oantt {0}/Link.oantt",
            "a link in a file's place": 'rm {0}/Own.oantt && ln -s "$PWD/other.oantt" {0}/Own.oantt',
            "a link to nothing": "ln -s nothing {0}/Link.oantt",
        }
        cases = [("as they were", "", "", "takes them"), ("empty folders of a check", "mkdir made/records", "", "takes them")]
        cases += [(name, "", it.format('"$files"'), "takes nothing") for name, it in others.items()]
        cases.append(("without a folder", "mkdir made/records", 'rmdir "$files/records"', "takes nothing"))
        cases += [
            (f"{name}, before", it.format("made"), "", "keeps nothing") for name, it in others.items() if "a folder" not in name
        ]
        for name, before, after, expected in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                environment = {"PATH": os.environ["PATH"], "BEFORE": before, "AFTER": after}
                command = ["bash", "-c", textwrap.dedent(script)]
                folder = Path(folder).resolve()
                ended = subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True, timeout=60)
                self.assertEqual((ended.returncode, ended.stdout, ended.stderr), (0, f"{expected}\n", ""))

    def test_the_faults_plant_a_program_that_rattle_run_deletes(self):
        # Only a release runs all of faults.sh. Here a compiler that makes one program, or none, takes the real one's place.
        script = (CI / "faults.sh").read_text(encoding="utf-8")
        parts = "".join(re.findall(r"^(?:wrong|from_nothing|try|new_or_none|part_build)\(\) \{.*?\}\n(?=\n)", script, re.M | re.S))
        stand_ins = """
            set -euo pipefail
            failed=0 work=$PWD
            export PATH=$PWD/rattle:$PATH XDG_CACHE_HOME=none
            date() { echo 1; }
            moments() { echo 0; }
            killed() { rattle-run --output program broken.rt > said 2>&1 || true; }
        """
        compiler = """#!/bin/bash
            [[ "$*" != *broken.rt* ]] || exit 1
            while [ "$1" != --output ]; do shift; done
            cp "${0%/*}/../../right" "$2"
        """
        planted = "printf '\\177ELF, and old' > program"
        self.assertEqual(parts.count(planted), 2)
        for plant, works in ((planted, True), ("echo old > program", False)):
            with self.subTest(plant=plant), tempfile.TemporaryDirectory() as folder:
                build = Path(folder, "rattle/build")
                (build / "release/library").mkdir(parents=True)
                shutil.copy(CI.parents[1] / "rattle/rattle-run", build.parent)
                (build / "release/crates").write_text("core std\n")
                (build / "release/logic.hashes").touch()
                for name in ("core", "std"):
                    (build / f"release/library/{name}.theorem").write_text("proved")
                (build / "rattle").write_text(textwrap.dedent(compiler))
                (build / "rattle").chmod(0o755)
                Path(folder, "right").write_bytes(b"\177ELF, and new")
                Path(folder, "hello.rt").write_text("fn main() {}\n")
                text = textwrap.dedent(stand_ins) + parts.replace(planted, plant) + "part_build\nexit $failed\n"
                done = subprocess.run(["/bin/bash", "-c", text], cwd=folder, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode == 0, works, done.stdout + done.stderr)
                self.assertEqual("the old program is there after an error" not in done.stdout, works, done.stdout)

    def test_a_release_that_does_not_work_changes_nothing(self):
        machine = "aarch64-macos" if sys.platform == "darwin" else f"{os.uname().machine}-linux"
        with tempfile.TemporaryDirectory() as folder:
            home, store = Path(folder), Path(folder, "share/rattled")
            for version in ("1.0.0", "2.0.0"):
                (store / version / "rattle/build/release").mkdir(parents=True)
                for file in ("rattle-run", "build/antt", "build/antt-core", "build/release/crates"):
                    (store / version / "rattle" / file).touch()
                (store / version / "rattle/build/rattle").write_text(f"#!/bin/sh\necho rattled {version} for x\n")
                (store / version / "rattle/build/rattle").chmod(0o755)
                said = f"rattled {version} for {machine}, commit x\n"
                (store / version / "rattle/build/VERSION").write_text(said)
            (store / "3.0.0").mkdir()
            shutil.copytree(store / "2.0.0", store / "4.0.0")  # it says that it is another
            shutil.copytree(store / "1.0.0", store / "6.0.0")
            (store / "6.0.0/rattle/build/VERSION").write_text("rattled 6.0.0 for vax-linux, commit x\n")
            shutil.copytree(store / "1.0.0", store / "7.0.0")
            listed = "find . -type f -exec shasum -a 256 {} + > ../sums && mv ../sums rattle/build/sums"
            for version in ("1.0.0", "2.0.0", "4.0.0", "6.0.0", "7.0.0"):
                subprocess.run(["bash", "-c", listed], cwd=store / version, check=True)
            shutil.copytree(store / "7.0.0", store / "0.1.0")  # the one release that has no list
            (store / "0.1.0/rattle/build/sums").unlink()
            (store / "0.1.0/rattle/build/rattle").write_text("#!/bin/sh\necho rattled 0.1.0 for x\n")
            for number, file in enumerate(("rattle-run", "build/antt", "build/release/crates")):  # half deleted
                shutil.copytree(store / "1.0.0", store / f"5.0.{number}")
                (store / f"5.0.{number}/rattle" / file).unlink()
            shutil.copytree(store / "1.0.0", store / "8.0.0")
            (store / "7.0.0/rattle/build/antt").write_text("x")
            with (store / "8.0.0/rattle/build/sums").open("a") as sums:
                sums.write("no hash\n")

            def call(version):
                command = ["/bin/bash", CI / "install.sh", "--use", version]  # on a Mac, macOS's own
                settings = {"PATH": os.environ["PATH"], "HOME": folder, "XDG_DATA_HOME": f"{folder}/share"}
                done = subprocess.run(command, env=settings, capture_output=True, text=True)
                return done.returncode == 0, done.stdout + done.stderr

            def use(version):
                worked, said = call(version)
                return worked, os.readlink(store / "current"), said

            self.assertEqual(use("1.0.0")[:2], (True, "1.0.0"))
            self.assertIn("Installed: rattled 2.0.0", use("2.0.0")[2])
            self.assertEqual(use("3.0.0")[:2], (False, "2.0.0"))
            self.assertEqual(use("4.0.0")[:2], (False, "2.0.0"))
            self.assertIn("1.0.0/ isn't installed", use("1.0.0/")[2])
            for number, file in enumerate(("rattle-run", "build/antt", "build/release/crates")):
                self.assertIn(f"5.0.{number} is damaged, in ./rattle/{file}: FAILED", use(f"5.0.{number}")[2])
            self.assertIn("3.0.0 isn't whole: it has no rattle/build/sums. Rename it to 3.0.0.old", use("3.0.0")[2])
            self.assertIn("7.0.0 is damaged, in ./rattle/build/antt: FAILED. Rename it to 7.0.0.old", use("7.0.0")[2])
            self.assertIn("8.0.0 is damaged, in rattle/build/sums.", use("8.0.0")[2])
            self.assertIn(f"it has rattled 6.0.0 for vax-linux, and this is {machine}", use("6.0.0")[2])
            self.assertEqual(os.readlink(store / "current"), "2.0.0")
            self.assertIn("0.1.0 has no list of hashes, so nothing checks what is in its files", use("0.1.0")[2])
            self.assertEqual(use("2.0.0")[:2], (True, "2.0.0"))
            (store / "0.1.0/rattle/build/antt").unlink()
            self.assertIn("0.1.0 isn't whole: it has no rattle/build/antt. Rename it to 0.1.0.old", use("0.1.0")[2])
            self.assertEqual(os.readlink(store / "current"), "2.0.0")
            self.assertEqual(use("2.0.0")[:2], (True, "2.0.0"))
            (home / ".local/bin/antt").unlink()
            (home / ".local/bin/antt").touch()
            self.assertEqual(use("1.0.0")[:2], (False, "2.0.0"))
            (home / ".local/bin/antt").unlink()
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                self.assertEqual([said for worked, said in pool.map(call, ["1.0.0", "2.0.0"] * 20) if not worked], [])
            self.assertEqual(len(list((home / ".local/bin").iterdir())), 4)

    def test_no_crate_reads_what_the_image_leaves_out(self):
        left_out = re.compile("".join(re.findall(r"left_out\+?='(.*)'", (CI / "compiler-inputs").read_text())))
        crates = ["antt", "rattle/compiler/antt-facade", "rattle/bootstrap/image"]
        listed = ["git", "ls-files", *(f"{crate}/*{kind}" for crate in crates for kind in (".rs", "Cargo.toml"))]
        files = subprocess.run(listed, cwd=CI.parents[1], check=True, capture_output=True, text=True).stdout.split()
        for file in files:
            if re.search("/(tests|third_party)/", file):
                continue
            text = (CI.parents[1] / file).read_text(encoding="utf-8")
            for named in re.findall(r'(?:\binclude\w*!\(\s*|\bpath\s*=\s*)"(.*?)"', text):
                place = os.path.normpath(os.path.join(os.path.dirname(file), named))
                self.assertIsNone(left_out.match(place), f"{file} reads {place}")

    def test_what_proofs_cost(self):
        header, mark = b"rattle 00aa proof\n\x03" + b"\0" * 9 + b"zzstd 12\n\0", b"--@ kernel antt/1.2.3/src-12.bid-ab\n"
        ours = header + mark + b"x" * 5000 + mark + b"end"
        cases = {
            "same": ours,
            "another compiler": ours.replace(b"00aa", b"00bb"),
            "another AnTT": ours.replace(b"src-12.bid-ab", b"src-345.bid-cdef"),
            "another library": ours.replace(b"std 12", b"std 13"),
            "another version": ours.replace(b"zzstd", b"zystd"),
            "another kind": ours.replace(b"proof", b"interface", 1),
            "another text": ours.replace(b"end", b"ends"),
            "no header": ours.replace(b"rattle", b"Rattle"),
            "empty": b"",
        }
        with tempfile.TemporaryDirectory() as folder:
            rattle, proc = Path(folder, "rattle"), Path(folder, "proc")
            made = {name: rattle / f"bazel-out/k8/bin/{number}/a.contracts" for number, name in enumerate(cases)}
            for name, file in made.items():
                file.parent.mkdir(parents=True)
                file.write_bytes(cases[name])
            for other in (
                "a.contracts.cache/a.contracts",
                "a.compiler-record/a.theorem",
                "a.o",
            ):  # AnTT's folder, and what no proof reads
                (made["same"].parent / other).parent.mkdir(exist_ok=True)
                (made["same"].parent / other).write_bytes(b"x")
            scratch = "/_tmp/" + "0a" * 16
            shared = "a.verdict\0--each\0--baseline\0--each\0--output\0a.baseline.verdict\0--each\0--output\0a.o3.verdict"
            for process, name, output, ticks, variables, place in (
                (7, "rattle", "a.contracts", 100, "A=1", "/execroot/_main"),
                (8, "rattle", "a.contracts", 50, "MY_TEST_TARGET=//no:test", "/execroot/_main/_tmp/0a"),
                (9, "cc1", "b", 9, "", "/"),
                (10, "rattle", "a.contracts", 200, "A=1\0TEST_TARGET=//a:b_test\0B=2", "/"),
                (11, "rattle", "a.contracts", 300, "A=1", f"/execroot/_main{scratch}/verdict/execroot"),
                (12, "rattle", shared, 400, "A=1", "/execroot/_main"),
                (13, "rattle", shared.replace("a.", "b."), 500, "TEST_TARGET=//a:c_test", "/"),
                (14, "rattle", "d.contracts", 4, "TEST_TARGET=//a:b_test", "/"),
                (15, "rattle", "e.contracts", 4, "TEST_TARGET=//a:b_test", "/"),
            ):
                (proc / str(process)).mkdir(parents=True)
                (proc / str(process) / "comm").write_text(name + "\n")
                (proc / str(process) / "environ").write_text(variables + "\0")
                (proc / str(process) / "cwd").symlink_to(place)
                (proc / str(process) / "cmdline").write_text("\0".join(["rattle", "contracts", "--output", output, ""]))
                numbers = ["0"] * 10 + [str(ticks), "0"] + ["0"] * 6 + ["5"]
                (proc / str(process) / "stat").write_text(f"{process} (a ) b) S " + " ".join(numbers))
            kind = {"mnemonic": "RattleContracts", "actionsExecuted": "2", "userTime": "3.5s", "systemTime": "0.250s"}
            events = [{"buildMetrics": {"actionSummary": {"actionData": [kind, {"mnemonic": "Other", "actionsExecuted": "1"}]}}}]

            sysconf = os.sysconf

            def recorded(name="out", with_files=True, **settings):
                said = io.StringIO()
                with (
                    contextlib.redirect_stdout(said),
                    mock.patch.multiple(proof_costs, EVERY=3600, **settings),
                    mock.patch.object(os, "sysconf", side_effect=lambda key: 100 if key == "SC_CLK_TCK" else sysconf(key)),
                ):
                    watch = proof_costs.Watch(rattle, proc)
                    watch.look()
                    watch.record(events, Path(folder, name), with_files)
                return json.loads(gzip.decompress(Path(folder, name).read_bytes())), said.getvalue()

            found, said = recorded()
            self.assertIn("Recorded the processor time of 2 compiler steps and of steps in 3 tests", said)
            self.assertEqual(found["steps"], {"a.contracts": 1.5, "a.verdict": 4.0})
            self.assertEqual(found["together"], {"a.verdict": ["a.baseline.verdict", "a.o3.verdict"]})
            # The two checks of 4 ticks each would both disappear if rounded separately.
            in_tests = {"//a:b_test": {"contracts": 2.1}, scratch: {"contracts": 3.0}, "//a:c_test": {"contracts": 5.0}}
            self.assertEqual(found["tests"], in_tests)
            self.assertEqual(found["kinds"], {"RattleContracts": [2, 3.8], "Other": [1, None]})
            self.assertIn("RattleContracts 3.8 s", said)
            self.assertNotIn("Other", said)
            self.assertEqual((len(found["outputs"]), found["left"]), (len(cases), []))
            result = {name: found["outputs"][str(file.relative_to(rattle))] for name, file in made.items()}
            alike = {"same", "another compiler"}
            for number, same in ((1, {"another AnTT", "another text"}), (2, {"another library", "another version"})):
                equal = {it for it in cases if result[it][number] == result["same"][number]}
                self.assertEqual(equal - {"another kind"}, same | alike)
            self.assertNotEqual(result["another kind"][1], result["same"][1])
            self.assertEqual(result["empty"], [0, "", ""])
            self.assertEqual(found["gone"], ["a.contracts", "a.verdict"])  # the steps' files, for none lies there

            named, said = recorded("named", with_files=False)
            self.assertIn("hashed nothing", said)
            self.assertEqual(named, {it: found[it] for it in ("processors", "kinds", "steps", "together", "tests")})
            with mock.patch.object(os, "getuid", return_value=os.getuid() + 1):  # another job on the same machine
                again = recorded()[0]
                self.assertEqual((again["steps"], again["gone"]), ({}, []))
            (rattle / "a.contracts").write_bytes(ours)
            self.assertEqual(recorded()[0]["gone"], ["a.verdict"])
            (rattle / "a.verdict").write_bytes(ours)
            self.assertEqual(recorded()[0]["gone"], [])

            with mock.patch.object(proof_costs, "hashes", side_effect=ValueError("planted")):
                watch = proof_costs.Watch(rattle, proc)
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    watch.record(events, Path(folder, "out"))
            self.assertIn("isn't recorded: ValueError('planted')", said.getvalue())
            files, left = proof_costs.hashes(rattle, 0)
            self.assertEqual(len(files) + len(left), len(cases))

    def test_the_libraries_that_we_ship(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            places = {"a/upper": {"it": "../../b/lower"}, "a/tests/one": {}, "a/macos": {}, "b/lower": {}}
            for place, mounts in places.items():
                (root / place).mkdir(parents=True)
                said = {"name": Path(place).name, "mounts": mounts}
                (root / place / "antt-project.json").write_text(json.dumps(said))
            (root / "a/upper/BUILD.bazel").write_text('deps = ["//targets/x86_64-linux:target"]')
            (root / "a/macos/BUILD.bazel").write_text('deps = ["//targets/aarch64-macos:target"]')
            own, ordered = second_reading.libraries(root, ["a"])
            forgotten = [second_reading.read_by_none(root, groups) for groups in ({"one": ["a"]}, {"one": ["a"], "two": ["b"]})]
        self.assertEqual([it.name for it in own], ["upper"])
        self.assertEqual([it.name for it in ordered], ["lower", "upper"])
        self.assertEqual(forgotten, [["b/lower"], []])

    def test_each_case_of_a_verdict_is_in_one_of_the_tests(self):
        folder = CI.parents[1] / "rattle/tests/verdict"
        scripts = {file.stem: file.read_text(encoding="utf-8") for file in folder.glob("*.sh")}
        found = {name for name, text in scripts.items() if re.search(r"^source .*/common\.sh", text, re.MULTILINE)}
        on_arm64 = {name: set(re.findall(r'exec "\$here/(\w+)\.sh"', text)) for name, text in scripts.items()}
        self.assertEqual({name: runs for name, runs in on_arm64.items() if runs}, {"command": {"target"}, "programs": {"ordered"}})
        parts = {f"//tests/verdict:{name}_test" for name in found - {"target", "ordered"}}
        self.assertEqual(parts, {it for it in tests.LONG if "/verdict:" in it})
        # Whoever moves a case from one to another sees here if it is in none. Correct this if you add or remove one.
        calls = re.compile(r"^(?:.*? )??(passes|gives|gives_in_order|refused)(?= |$)", re.MULTILINE)
        counts = Counter(call for name in found for call in calls.findall(scripts[name]))
        self.assertEqual(counts, {"passes": 3, "gives": 13, "gives_in_order": 2, "refused": 36})
        for name in found:
            beside = len(re.findall(r"^(?:package=\S+ )?beside ", scripts[name], re.MULTILINE))
            self.assertEqual(re.findall(r"^all_passed (\d+)$", scripts[name], re.MULTILINE), [str(beside)] if beside else [], name)

    def test_a_second_mac_builds_the_same_library(self):
        workflow = (CI.parents[1] / ".github/workflows/macos.yml").read_text(encoding="utf-8")
        job, packers = workflow.split("\n  same-library:\n")[1].split("\n  pack-macos:\n")
        self.assertIn("if: ${{ needs.library.outputs.taken || !inputs.version }}", job)
        self.assertIn("if: inputs.version", packers)
        self.assertIn('for file in rattle rattle.dylib; do cmp "$RUNNER_TEMP/tested/$file" "rattle/build/$file"; done', packers)
        self.assertLess(job.index("name: whole"), job.index("whole.sh library"))
        self.assertLess(job.index("whole.sh library"), job.index("name: library"))
        self.assertIn("path: ${{ runner.temp }}/tested", job)
        script = textwrap.dedent(job.split("        run: |\n")[1].partition("\n\n")[0])
        for case in ("right", "different file", "wrong checksum", "missing file"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                built, tested = (Path(folder, place, "rattle.dylib") for place in ("rattle/build", "tested"))
                for file in (built, tested):
                    file.parent.mkdir(parents=True)
                    file.write_bytes(b"library")
                if case == "different file":
                    tested.write_bytes(b"Library")
                if case == "missing file":
                    tested.unlink()
                digest = hashlib.sha256(b"Library" if case == "wrong checksum" else built.read_bytes()).hexdigest()
                env = dict(os.environ, RUNNER_TEMP=folder, SHA256=digest)
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=folder, env=env, capture_output=True)
                self.assertEqual(done.returncode == 0, case == "right", done)

    def test_a_mac_starts_the_file_that_has_the_verdict_for_counter(self):
        workflow = (CI.parents[1] / ".github/workflows/macos.yml").read_text(encoding="utf-8")
        job = workflow.split("\n  run-proved:\n")[1]
        step = job.split("- name: Run the program with threads, if it is the file that has the verdict\n        run: |\n")[1]
        script = textwrap.dedent(step.partition("\n      - ")[0])
        for case in ("right", "other file", "other verdict", "wrong status", "newline"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                files = Path(folder, "threaded")
                files.mkdir()
                program = files / "counter"
                extra = "echo" if case == "newline" else ""
                program.write_text(f"#!/bin/sh\ntouch ran\n{extra}\nexit 200\n", encoding="utf-8")
                digest = hashlib.sha256(program.read_bytes()).hexdigest()
                if case == "other file":
                    program.write_text("#!/bin/sh\ntouch ran\n# different bytes\nexit 200\n", encoding="utf-8")
                name = "hello" if case == "other verdict" else "counter"
                page = f"VERDICT for //tests/programs/{name}:{name}\nexecutable: /tmp/{name}, SHA-256 {digest}\n"
                (files / "output").write_text(page, encoding="utf-8")
                (files / "status").write_text("10\n" if case == "wrong status" else "200\n", encoding="utf-8")
                done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=folder, capture_output=True)
                self.assertEqual(done.returncode == 0, case == "right", done)
                self.assertEqual(Path(folder, "ran").exists(), case not in ("other file", "other verdict"))

    def test_what_differs(self):
        old = "fn a::f\n  body:\n    Exit(0)\nfn a::g\n  body:\nfn main\n  1\nfn main\n  2\nfn same\n  body:\n"
        new = old.replace("Exit(0)", "Exit(1)").replace("fn a::g", "fn a::h").replace("  2\n", "  3\n")
        lines = diff.summary("//a", *diff.differences(old, new))
        self.assertEqual(lines[:5], ["4 of 5 functions differ in //a and all below it", "  a::f", "  a::h", "  main", "  a::g"])
        self.assertEqual(lines[5:8], ["== a::f", "--- main", "+++ edited"])
        self.assertEqual(lines[8:], ["@@ -1,2 +1,2 @@", "   body:", "-    Exit(0)", "+    Exit(1)"])
        long = "".join(f"fn f{number}\n" + "  x\n" * 50 for number in range(20))
        self.assertEqual(len(diff.summary("//a", *diff.differences("", long))), 36)
        self.assertIn("Something else", diff.summary("//a", *diff.differences(old, old))[1])

    def test_the_same_compiler_builds_a_target_only_once(self):
        for edited, mir, calls in ("one", "x", 1), ("two", "x", 2), ("two", "y", 2), ("one", None, 1):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(diff, "RATTLE", Path(folder, "edited")):
                for side, text in ("main", "one"), ("edited", edited):
                    Path(folder, side, "build").mkdir(parents=True)
                    Path(folder, side, "build/rattle").write_text(text)
                work, built = Path(folder, "work"), []
                work.mkdir()

                def build(compiler, target, where, mir=mir, built=built):
                    built.append(compiler.read_text())
                    where.mkdir()
                    (where / "a.rtm").write_text(f"{built[-1]}\n{mir if built[-1] == 'two' else 'x'}")
                    return [where / "a.rtm"] if mir else []

                # Where the MIR differs, the next step asks whether both can read it.
                with mock.patch.object(diff, "build", build), mock.patch.object(diff, "agree", side_effect=InterruptedError):
                    if mir is None:
                        self.assertRaisesRegex(SystemExit, "has no crate", diff.compare, Path(folder, "main"), "//a", None, work)
                    elif mir == "y":
                        self.assertRaises(InterruptedError, diff.compare, Path(folder, "main"), "//a", None, work)
                    else:
                        said = diff.compare(Path(folder, "main"), "//a", None, work)
                        self.assertTrue(said[0].startswith("No difference: //a"))
                self.assertEqual(len(built), calls)


if __name__ == "__main__":
    unittest.main()
