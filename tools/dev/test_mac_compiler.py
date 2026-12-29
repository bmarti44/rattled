#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How ./dev check --mac-compiler handles edits and test failures. No native build here."""

import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import check
import mac_compiler
from test_without_verdicts import RATTLE, runner


class Compiler(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.root = self.home / "checkout"
        self.host = self.home / "the host's bin/bazelisk"
        self.host.parent.mkdir()
        self.host.touch(mode=0o700)
        self.seed = self.home / "pair"
        self.seed.mkdir()
        for name in ("rattle", "rattle.dylib"):
            (self.seed / name).write_bytes(b"original")
            (self.seed / name).chmod(0o755)
        (self.root / "rattle/build").mkdir(parents=True)
        (self.root / "rattle/build/rattle").symlink_to(self.seed / "rattle")
        (self.root / "rattle/compiler").mkdir()
        (self.root / "rattle/compiler/source.rt").write_text("edited")
        (self.root / "rattle/new.rt").symlink_to("compiler/source.rt")
        names = ["rattle/compiler/source.rt", "rattle/new.rt", "rattle/gone.rt"]
        self.tree = SimpleNamespace(root=self.root, names=mock.Mock(return_value=names), changed=names, git=lambda *_: "")

    def invoke(self, run):
        tools = dict(HOME=str(self.home), PATH=str(self.host.parent), CARGO_HOME="cargo", RUSTUP_HOME="rustup", TOKEN="private")
        with (
            mock.patch.object(mac_compiler.sys, "platform", "darwin"),
            mock.patch.object(mac_compiler.platform, "machine", return_value="arm64"),
            mock.patch.object(mac_compiler.pinned, "environment", return_value=tools),
            mock.patch.object(subprocess, "run", side_effect=run),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            return mac_compiler.check(self.tree)

    def test_the_pair_and_the_edits_stay_as_they_were(self):
        steps = []

        def run(command, *, cwd, env, check, **_):
            self.assertTrue(check)
            self.assertNotIn("TOKEN", env)
            steps.append(command[-1])
            if command[-1] == "shutdown":
                self.assertEqual(cwd, self.copy / "rattle")
                return subprocess.CompletedProcess(command, 0, stdout="")
            self.copy = cwd
            self.assertNotEqual(cwd, self.root)
            self.assertEqual((cwd / "rattle/new.rt").read_text(), "edited")
            self.assertTrue((cwd / "rattle/new.rt").is_symlink())
            self.assertFalse((cwd / "rattle/gone.rt").exists())
            for name in ("rattle", "rattle.dylib"):
                file = cwd / "rattle/build" / name
                self.assertEqual(file.read_bytes(), b"original" if steps[-1] in ("build", "library") else b"rebuilt")
                if steps[-1] == "library":
                    file.write_bytes(b"rebuilt")
            if steps[-1] == "1/1":
                self.assertEqual(command[-2], "compiler")
                (cwd / "rattle/new.rt").write_text("temporary")
            return subprocess.CompletedProcess(command, 0, stdout="done")

        self.assertEqual(self.invoke(run), [])
        self.tree.names.assert_called_once_with("ls-files", "--cached", "--others", "--exclude-standard")
        self.assertEqual(steps, ["build", "library", "--version", "1/1", "shutdown"])
        self.assertFalse(self.copy.exists())
        self.assertEqual((self.root / "rattle/compiler/source.rt").read_text(), "edited")
        for name in ("rattle", "rattle.dylib"):
            self.assertEqual((self.seed / name).read_bytes(), b"original")

    def test_a_failed_build_cant_go_on_to_the_tests(self):
        steps = []

        def fail(command, **_):
            steps.append(command[-1])
            if command[-1] == "library":
                raise subprocess.CalledProcessError(1, command)
            return subprocess.CompletedProcess(command, 0, stdout="done")

        self.assertIn("library", self.invoke(fail)[0])
        self.assertEqual(steps, ["build", "library", "shutdown"])

    def test_all_steps_use_the_same_temporary_output_base(self):
        bases = []
        outside = self.home / "outside"
        outside.mkdir()
        original = outside / "read-only"
        original.write_bytes(b"outside")
        original.chmod(0o444)
        outside.chmod(0o555)
        self.addCleanup(outside.chmod, 0o755)

        def run(command, *, env, **_):
            wrapper = Path(shutil.which("bazelisk", path=env["PATH"]))
            self.assertEqual(env["HOME"], str(self.home))
            self.assertEqual(env["CARGO_HOME"], "cargo")
            self.assertEqual(env["RUSTUP_HOME"], "rustup")
            self.assertEqual(wrapper.parent.parent, Path(env["TMPDIR"]))
            base = wrapper.parent.parent / "bazel"
            args = shlex.split(wrapper.read_text().splitlines()[1])
            self.assertEqual(args, ["exec", str(self.host), f"--output_base={base}", "$@"])
            if command[-1] == "build":
                base.mkdir()
                (base / "output").touch()
                package = base / "external/package"
                package.mkdir(parents=True)
                (package / "data").write_bytes(b"read only")
                (package / "data").chmod(0o444)
                (package / "link").symlink_to(original)
                (package / "directory").symlink_to(outside, target_is_directory=True)
                package.chmod(0o555)
                package.parent.chmod(0o555)
            if command[-1] == "1/1":
                # The tests keep only a link to bazelisk on their reduced PATH.
                brew, own = self.home / "brew", base / "tools"
                for name in runner.GNU:
                    (brew / "opt" / name).mkdir(parents=True, exist_ok=True)
                own.mkdir()
                with (
                    mock.patch.dict(os.environ, env),
                    mock.patch.object(runner, "HOMEBREW", brew),
                    mock.patch.object(runner, "mkdtemp", return_value=str(own)),
                ):
                    runner.get_gnu(install=False)
                    self.assertEqual(Path(shutil.which("bazelisk")).resolve(), wrapper)
            self.assertTrue((base / "output").exists())
            bases.append(base)
            return subprocess.CompletedProcess(command, 0, stdout="")

        for _ in range(2):
            self.assertEqual(self.invoke(run), [])
            self.assertFalse(bases[-1].parent.exists())
        self.assertEqual(bases, [bases[0]] * 5 + [bases[-1]] * 5)
        self.assertNotEqual(bases[0], bases[-1])
        self.assertTrue(self.host.exists())
        self.assertEqual(outside.stat().st_mode & 0o777, 0o555)
        self.assertEqual(original.stat().st_mode & 0o777, 0o444)
        self.assertEqual(original.read_bytes(), b"outside")

    def test_a_missing_bazelisk(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIn("bazelisk on PATH", self.invoke(self.fail)[0])
        self.host.unlink()
        self.assertIn("bazelisk", self.invoke(self.fail)[0])

    def test_a_failed_shutdown_keeps_the_first_failure_and_both_logs(self):
        for first in ("build", "1/1", None):
            steps = []

            def fail(command, *, env, first=first, steps=steps, **_):
                self.scratch = Path(env["TMPDIR"])
                steps.append(command[-1])
                if command[-1] == first:
                    raise subprocess.CalledProcessError(1, command, output="the original error\n" * 40)
                if command[-1] == "shutdown":
                    raise subprocess.CalledProcessError(2, command, output="server still running")
                return subprocess.CompletedProcess(command, 0, stdout="")

            with self.subTest(first=first):
                messages = self.invoke(fail)
                self.assertEqual(steps[-1], "shutdown")
                self.assertFalse(self.scratch.exists())
                if first:
                    self.assertIn(first, messages[0])
                    self.assertIn("the original error", messages[2])
                self.assertIn("shutdown", messages[1 if first else 0])
                self.assertEqual(messages[-1], "server still running")

    def test_a_shutdown_that_cannot_start_also_reports_the_build_error(self):
        def fail(command, **_):
            if command[-1] == "shutdown":
                raise OSError("missing tool")
            raise subprocess.CalledProcessError(1, command, output="build log")

        build, shutdown, log = self.invoke(fail)
        self.assertIn("build", build)
        self.assertIn("bazelisk shutdown: missing tool", shutdown)
        self.assertEqual(log, "build log")

    def test_a_loop_in_a_source_or_in_the_starting_pair(self):
        with mock.patch.object(Path, "resolve", side_effect=RuntimeError("Symlink loop")):
            self.assertIn("Symlink loop", self.invoke(self.fail)[0])
        for name in ("new.rt", "build/rattle"):
            link = self.root / "rattle" / name
            link.unlink()
            link.symlink_to(link.name)
            with self.subTest(name=name):
                message = self.invoke(self.fail)[0]
                self.assertIn(name, message)
                self.assertNotIn("needs an executable", message)
            link.unlink()

    def test_a_loop_after_a_removed_directory(self):
        link = self.root / "rattle/new.rt"
        link.unlink()
        link.symlink_to("gone/../new.rt")
        self.assertIn("new.rt", self.invoke(self.fail)[0])

    def test_only_the_copied_rules_can_be_edited(self):
        for name in ("rattle/bazel/rules.bzl", "rattle/tests/defs.bzl", "rattle/tests/other.bzl"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("rule")
            path.chmod(0o444)
            self.tree.names.return_value.append(name)
        copy = self.home / "copy"
        mac_compiler.copy_sources(self.tree, copy)
        for name in ("rattle/bazel/rules.bzl", "rattle/tests/defs.bzl"):
            self.assertEqual((copy / name).stat().st_mode & 0o777, 0o644)
            (copy / name).write_text("edited")
            self.assertEqual((self.root / name).read_text(), "rule")
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o444)
        self.assertEqual((copy / "rattle/tests/other.bzl").stat().st_mode & 0o777, 0o444)

    def test_a_relative_link_in_place_of_a_tracked_directory(self):
        old = self.root / "rattle/compiler"
        old.rename(self.root / "rattle/moved")
        old.symlink_to("moved", target_is_directory=True)
        self.tree.names.return_value.extend(("rattle/compiler", "rattle/moved/source.rt"))
        for index in range(2):
            copy = self.home / f"copy{index}"
            mac_compiler.copy_sources(self.tree, copy)
            self.assertEqual(os.readlink(copy / "rattle/compiler"), "moved")
            self.assertEqual((copy / "rattle/new.rt").read_text(), "edited")
            self.tree.names.return_value.reverse()

    def test_a_relative_link_to_a_removed_file(self):
        (self.root / "rattle/compiler/source.rt").unlink()
        mac_compiler.copy_sources(self.tree, self.home / "copy")
        link = self.home / "copy/rattle/new.rt"
        self.assertTrue(link.is_symlink())
        self.assertFalse(link.exists())
        self.assertEqual(os.readlink(link), "compiler/source.rt")
        (self.root / "rattle/new.rt").unlink()
        (self.root / "rattle/new.rt").symlink_to("../../also-gone")
        self.assertIn("out of the copy", self.invoke(self.fail)[0])

    def test_the_wrong_machine_a_link_out_or_a_missing_library(self):
        with mock.patch.object(mac_compiler.sys, "platform", "linux"):
            self.assertIn("Apple Silicon", mac_compiler.check(self.tree)[0])
        link = self.root / "rattle/new.rt"
        link.unlink()
        link.symlink_to("../../pair/rattle")
        self.assertIn("out of the copy", self.invoke(self.fail)[0])
        (self.seed / "rattle.dylib").unlink()
        self.assertIn("rattle.dylib", self.invoke(self.fail)[0])
        (self.seed / "rattle").unlink()
        self.assertIn("needs an executable", self.invoke(self.fail)[0])

    def test_only_on_request_and_after_the_rules(self):
        with (
            mock.patch.object(check.pinned, "missing", return_value=[]),
            mock.patch.object(check, "Tree", return_value=self.tree),
            mock.patch.object(check, "RULES", []),
            mock.patch.object(check.pinned, "state", return_value=self.home),
            mock.patch.object(mac_compiler, "check", return_value=[]) as run,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(check.main(), 0)
            self.assertEqual(check.main(tests=False, mac=True), 0)
            run.assert_not_called()
            self.assertEqual(check.main(mac=True), 0)
            run.assert_called_once_with(self.tree)
            self.assertIn("proofs and tests that run no program", output.getvalue())
            run.return_value = ["failed to build"]
            self.assertEqual(check.main(mac=True), 1)
            self.assertIn("Again: ./dev check --mac-compiler", output.getvalue())


class Programs(unittest.TestCase):
    def test_the_trial_edits_the_version_and_checks_what_the_mac_built(self):
        workflow = (RATTLE.parent / ".github/workflows/macos.yml").read_text()
        job = workflow.split("\n  check-compiler:\n")[1].split("\n  tests:\n")[0]
        self.assertIn("if: inputs.check_compiler", job)
        self.assertIn("brew install --quiet " + " ".join(runner.GNU), job)
        self.assertIn("./dev check --mac-compiler rattle/compiler", job)
        main = (RATTLE / "compiler/cli/rattle/src/main.rt").read_text()
        self.assertEqual(main.count(", a development build"), 1)
        self.assertNotIn(", built from the edited sources", main)
        self.assertEqual(job.count(", built from the edited sources"), 2)
        self.assertEqual(job.count("cmp rattle/build/whole/rattle rattle/build/rattle"), 2)
        self.assertEqual(job.count("shasum -a 256 --check"), 2)

    def test_the_trial_checks_every_diagnostic_as_it_stands(self):
        labels = ["//compiler/borrowck/tests:x_test", "//tests/errors:y_test"]
        records = [dict(name=label, ruleClass="_errors_test", attribute=[]) for label in labels]
        records.append(dict(name="//compiler/base:run", ruleClass="_crate_test", attribute=[]))
        lines = [json.dumps({"rule": rule}) for rule in records]
        workflow = (RATTLE.parent / ".github/workflows/macos.yml").read_text()
        self.assertIn("rattle/targets/aarch64-linux/tests/run.py diagnostics 1/1", workflow)

        def trial(listed=None, actual=labels, runs=1):
            def test(chosen, *options):
                if not chosen:
                    return {}
                self.assertEqual(chosen, labels)
                self.assertIn("--nocache_test_results", options)
                return {label: {"status": "PASSED", "runs": runs} for label in chosen}

            with (
                tempfile.TemporaryDirectory() as folder,
                mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY=""),
                mock.patch.multiple(runner, ON_MACOS=True, FEWER={}, test=test, Path=Path(folder).__truediv__),
                mock.patch.object(runner, "missing", return_value=(listed or {}, ())),
                mock.patch.object(runner, "get_gnu"),
                mock.patch.object(runner, "query", side_effect=[lines, actual]),
                mock.patch.object(runner, "without_verdicts", side_effect=self.fail),
                contextlib.redirect_stdout(io.StringIO()),
                self.assertRaises(SystemExit) as ended,
            ):
                runner.main("diagnostics", "1/1")
            return ended.exception.code

        self.assertFalse(trial())
        self.assertTrue(trial(runs=0))
        self.assertTrue(trial(actual=[*labels, "//other:missing"]))
        self.assertTrue(trial(listed={labels[0]: "never run here: refused"}))

    def trial(self, status="PASSED", runs=1, message="error: refused", empty=False):
        good, bad = "//compiler/base:run", "//compiler/backend:run"
        labels = [bad, "//library:run"]
        if not empty:
            labels.append(good)
        rules = [dict(name=name, ruleClass="_crate_test", attribute=[]) for name in labels]
        rules.append(dict(name="//compiler/base:proof", ruleClass="_theorem_test", attribute=[]))
        lines = [json.dumps({"rule": rule}) for rule in rules]

        def test(labels, *options):
            if not labels:
                return {}
            if labels == [bad]:
                refused = {"status": "FAILED", "runs": 1, "log": [message]}
                return {bad: refused, "bazelisk test": {"status": "EXIT CODE 3"}}
            self.assertEqual(labels, [good])
            self.assertIn("--nocache_test_results", options)
            return {good: {"status": status, "runs": runs}}

        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.dict(os.environ, GITHUB_STEP_SUMMARY=""),
            mock.patch.multiple(runner, ON_MACOS=True, FEWER={}, test=test, Path=Path(folder).__truediv__),
            mock.patch.object(runner, "missing", return_value=({bad: "error: refused"}, ())),
            mock.patch.object(runner, "get_gnu") as install,
            mock.patch.object(runner, "query", return_value=lines),
            mock.patch.object(runner, "without_verdicts"),
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaises(SystemExit) as ended,
        ):
            runner.main("compiler", "1/1")
        install.assert_called_once_with(install=False)
        return ended.exception.code

    def test_each_program_runs_or_shows_its_own_refusal(self):
        self.assertFalse(self.trial())
        self.assertTrue(self.trial(status="BUILT"))
        self.assertTrue(self.trial(runs=0))
        self.assertTrue(self.trial(message="error: something else"))
        self.assertIn("no tests", self.trial(empty=True))


if __name__ == "__main__":
    unittest.main()
