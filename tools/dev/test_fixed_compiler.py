#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a trial says whose proofs main's compiler checked: which it did, and that it is no evidence for the edited one."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import on_github
from on_github import fixed_compiler
from on_github import tests as upstream

RULES = {
    "//compiler/a": "_library",
    "//compiler/a:a_test": "_theorem_test",
    "//compiler/a/tests:a_tests_run": "_crate_test",
    "//compiler/a/tests:starts_test": "sh_test",
    "//tests/errors:x_test": "_errors_test",
    "//bazel:compiler_logic": "logic",
}


class FixedCompiler(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)

    def test_results_are_read_as_everywhere(self):
        good, file = {"//a:a": {"status": "BUILT", "hoped": "BUILT"}}, Path("results-1-of-1.json")
        file.write_text(json.dumps(good))
        self.assertEqual(fixed_compiler.results_here(), [good])
        for word, needed in (("PASSED", None), ("FAILED", "FAILED")):
            file.write_text(json.dumps({"//a:a": {"status": word, "hoped": needed}}))
            with self.subTest(word), self.assertRaisesRegex(SystemExit, f"results-1-of-1.json says that //a:a needs {needed!r}"):
                fixed_compiler.results_here()

    def test_which_theorems_were_checked(self):
        rattle, built = self.folder / "rattle", self.folder / "bin"
        for file in ("build/rattle", *(f"compiler/{it}/BUILD.bazel" for it in ("a", "b", "lists", "proving"))):
            (rattle / file).parent.mkdir(parents=True, exist_ok=True)
            (rattle / file).write_bytes(b"x")
        for crate, words in (("core", ', unproved = ["io-unproved", "x-unproved"]'), ("half", "")):
            (rattle / f"library/{crate}").mkdir(parents=True)
            (rattle / f"library/{crate}/BUILD.bazel").write_text(f'load("//a:b.bzl", "c")\n\nc(name = "{crate}"{words})\n')
        # The types of b's theorem weren't checked, and a program has no such step.
        steps = ("library/core/core.typing", "compiler/a/a.theorem", "compiler/a/a.typing", "compiler/a/a.tests.theorem")
        others = ("library/core/core.tests.theorem", "library/half/half.typing")
        for file in (*steps, *others, "compiler/b/b.theorem", "external/other/c.typing"):
            (built / file).parent.mkdir(parents=True, exist_ok=True)
            (built / file).write_bytes(b"checked")
        # An empty file for a crate that had no test code mustn't give it a proof in the report.
        (built / "compiler/b/b.tests.theorem").touch()
        # b's types failed, but a test's folder has a link to them all the same, and copies of others.
        there = built / "compiler/b/b_test.sh.runfiles/_main/compiler"
        for place, name in ((there / "b", "b.typing"), (there / "a", "a.typing"), (built / "compiler/b", "linked.typing")):
            place.mkdir(parents=True, exist_ok=True)
            (place / name).symlink_to(built / "compiler" / place.name / name if name != "linked.typing" else built / steps[2])
        (there / "a/a.tests.theorem").write_bytes(b"checked")
        (built / "compiler/lists/lists.checked").mkdir(parents=True)
        (built / "compiler/lists/lists.checked/X.oantt").write_bytes(b"library")
        # half's theorem comes from an earlier run, and only its types were made in this one.
        half = (("library/half/half.theorem", "taken"), ("library/half/half.typing", "tar"))
        for file, end in (("library/core/core.typing", "taken"), ("compiler/a/a.typing", "tar"), *half):
            (built / f"{file}.record").mkdir()
            (built / f"{file}.record/0123.{end}").touch()
        changed = [f"rattle/compiler/{it}" for it in ("a/src/x.rt", "b/proofs/Y.antt", "lists/src/Z.antt", "proving/src/lib.rt")]
        with mock.patch.object(fixed_compiler, "RATTLE", rattle):
            words = ("c0ffee", built, [*changed, "docs/x.md"], ["//a:x_test", "//a:y"])
            compiler, *rest, last = fixed_compiler.report(*words, False)
            self.assertEqual(fixed_compiler.report(*words, True)[:-3], [compiler, *rest])
            failed = "\n".join(fixed_compiler.report(*words, True)[-3:-1])
            self.assertEqual(fixed_compiler.report("c0ffee", built, ["docs/x.md"], [], True)[6:-1], [])
        self.assertRegex(failed, "MAY BE NO MISTAKE OF YOURS\\. .*\n.*Try without")
        self.assertRegex(last, "THIS TRIAL SELECTED MAIN'S COMPILER.* no evidence for a merge$")
        self.assertRegex(compiler, "commit c0ffee, SHA-256 2d711642b726b044")
        # The whole list, not only how many: b's proof failed, so the first two lines mustn't name it.
        self.assertEqual(
            rest,
            [
                "  5 completed crate theorems. All steps in this run — "
                "//compiler/a:a //compiler/a:a.tests //library/core:core.tests",
                "  All steps reused from the same inputs — none",
                "  //library/core:core used earlier typing and checked contracts, theorem in this run",
                "  //library/half:half used earlier theorem and checked contracts, typing in this run",
                "  NOT WHOLE, since these theorems leave out modules of their crates: //library/core:core (io-unproved x-unproved)"
                ", //library/core:core.tests (io-unproved x-unproved)",
                "  CHANGED SINCE THAT COMMIT, AND NO THEOREM CHECKED THERE: compiler/b compiler/proving",
                "  NOT RUN in this trial — //a:x_test //a:y",
                "  IT LACKS YOUR CHANGE to how proofs are made",
                "  IT LACKS YOUR EDIT of compiler/a compiler/proving, so nothing here was compiled or proved with that",
            ],
        )

    def test_standalone_logic_and_an_unchecked_rust_syntax_crate(self):
        rattle, built = self.folder / "rattle", self.folder / "bin"
        crate = "compiler/proving/proof-terms/tests/examples/bounds/chains"
        for name in ("build/rattle", "logic/assembly/BUILD.bazel", f"{crate}/BUILD.bazel"):
            (rattle / name).parent.mkdir(parents=True, exist_ok=True)
            (rattle / name).write_bytes(b"x")
        output = built / "logic/assembly/assembly.checked"
        output.mkdir(parents=True)
        (output / "Assembly.oantt").write_bytes(b"checked")
        label = "//logic/assembly:assembly"
        changed = ["rattle/logic/assembly/A.antt", f"rattle/{crate}/src/lib.rs", "rattle/compiler/antt-facade/src/check.rs"]
        with mock.patch.object(fixed_compiler, "RATTLE", rattle):
            lines = fixed_compiler.report("c0ffee", built, changed, [], False, {label: "_library"}, {label: {"status": "BUILT"}})
        self.assertIn(f"  CHANGED SINCE THAT COMMIT, AND NO THEOREM CHECKED THERE: {crate}", lines)
        self.assertIn(f"  Libraries checked by standalone AnTT — {label}", lines)
        self.assertIn("  IT LACKS YOUR CHANGE to the logic embedded in the compiler", lines)
        self.assertNotIn("nothing here has tried", "\n".join(lines))

    def test_contract_reuse_can_leave_a_new_theorem(self):
        rattle, built = self.folder / "rattle", self.folder / "bin"
        (rattle / "build").mkdir(parents=True)
        (rattle / "build/rattle").write_bytes(b"x")
        (rattle / "library").mkdir()
        (rattle / "library/BUILD.bazel").write_text('lib(name="core", unproved_tests=["trial-unproved"])')
        (built / "library").mkdir(parents=True)
        for file in ("core.typing", "core.tests.theorem"):
            (built / "library" / file).write_bytes(b"checked")
        for step in ("contracts", "tests.theorem"):
            record = built / f"library/core.{step}.record"
            record.mkdir()
            (record / "0123.taken").touch()
        with mock.patch.object(fixed_compiler, "RATTLE", rattle):
            lines = fixed_compiler.report("c0ffee", built, [], [], False)
        self.assertIn("  //library:core used earlier contracts and checked theorem, typing in this run", lines)
        self.assertIn("  All steps reused from the same inputs — //library:core.tests", lines)
        self.assertTrue(lines[-2].endswith("//library:core.tests (trial-unproved)"))
        self.assertNotIn("//library:core (", lines[-2])

    def test_another_call_with_a_computed_name_does_not_hide_the_module_list(self):
        build = self.folder / "BUILD.bazel"
        build.write_text('c(name = which, unproved = other)\nc(name = "first", unproved = ["writer"])\nc(name = "second")\n')
        with mock.patch.object(fixed_compiler, "RATTLE", self.folder):
            self.assertEqual(fixed_compiler.left_out_of("//:first"), ["writer"])
            self.assertEqual(fixed_compiler.left_out_of("//:second"), [])
            self.assertEqual(fixed_compiler.left_out_of("//:other"), ["module list unknown"])

    def test_builds_alone_and_standalone_checks_are_not_theorems(self):
        built = self.folder / "bin"
        rattle = self.folder / "rattle"
        (rattle / "build").mkdir(parents=True)
        (rattle / "build/rattle").write_bytes(b"x")
        (built / "bazel/checked_logic.logic").mkdir(parents=True)
        (built / "antt/std.checked").mkdir(parents=True)
        (built / "antt/std.checked/Some.oantt").touch()
        named = {"//bazel:checked_logic": "checked_logic", "//antt:std": "_library", "//compiler:code": "_library"}
        results = {label: {"status": "BUILT"} for label in named}
        named.update({"//a:good": "_crate_test", "//a:bad": "_crate_test", "//b:x": "_checked_test"})
        results.update({"//a:good": {"status": "PASSED"}, "//a:bad": {"status": "FAILED"}, "//b:x": {"status": "PASSED"}})
        with mock.patch.object(fixed_compiler, "RATTLE", rattle):
            lines = fixed_compiler.report("c0ffee", built, [], [], False, named, results)
        self.assertIn("NO CRATE THEOREM", "\n".join(lines))
        self.assertEqual(
            fixed_compiler.other_results(built, {}, named, results),
            [
                "  Tests passed — //a:good",
                "  Libraries checked by standalone AnTT — //antt:std",
                "  Standalone AnTT tests passed — //b:x",
                "  Logic checked in this run — //bazel:checked_logic",
                "  Built with no completed theorem reported for this target — //compiler:code",
            ],
        )
        record = built / "bazel/checked_logic.logic.record"
        record.mkdir()
        (record / f"{'a' * 64}.taken").touch()
        self.assertIn("  Logic reused — //bazel:checked_logic", fixed_compiler.other_results(built, {}, named, results))

    def run_of(self, *named, **variables):
        """What Bazel is asked to do, and what tests.py says."""
        ran, said = mock.Mock(return_value=mock.Mock(returncode=0)), io.StringIO()
        rules = {label: {"ruleClass": kind, "attribute": []} for label, kind in RULES.items()}
        patches = {"all_targets": lambda names: {label: rules[label] for label in names}, "features": set, "query": lambda _: []}
        patches["RATTLE"] = self.folder
        bazel, here = (
            mock.patch.object(upstream.subprocess, "run", ran),
            mock.patch.dict(os.environ, {"CHECKED_BY": "", **variables}),
        )
        with mock.patch.multiple(upstream, **patches), bazel, here, contextlib.redirect_stdout(said):
            error = upstream.main(1, 1, *named)
        self.command = ran.call_args.args[0] if ran.called else []
        return Path("targets").read_text().split() if ran.called else error, said.getvalue()

    def test_only_the_last_checked_mode_counts(self):
        mode = "--define=checked=take"
        keep = "--define=checked=keep"
        self.assertIn("needs a record", self.run_of("//compiler/a", keep, mode, CHECKED_BY="c0ffee")[0])
        self.assertEqual(self.run_of("//compiler/a", mode, keep, CHECKED_BY="c0ffee")[0], ["//compiler/a"])
        self.assertEqual(self.command[-3], keep)

    def test_what_would_only_try_mains_compiler_is_left_out(self):
        self.assertIn("only the targets that you name", self.run_of(CHECKED_BY="c0ffee")[0])
        mode = "--define=checked=take"
        self.assertIn("needs a record", self.run_of("//compiler/a", mode, CHECKED_BY="c0ffee")[0])
        self.assertIn("default output groups", self.run_of("//compiler/a", "--output_groups=code", CHECKED_BY="c0ffee")[0])
        self.assertIn("default output groups", self.run_of("//compiler/a", "--output_groups", CHECKED_BY="c0ffee")[0])
        for flag in "--symlink_prefix=other-", "--experimental_convenience_symlinks=ignore", "--convenience_symlinks=clean":
            self.assertIn("reads bazel-bin", self.run_of("//compiler/a", flag, CHECKED_BY="c0ffee")[0])
            self.assertEqual(self.run_of("//compiler/a", flag)[0], ["//compiler/a"])
            self.assertEqual(self.command[-1], flag)
        override = "--//bazel:rattle=//:other"
        for flag in override, "--@rattle//bazel:rattle=//:other", "--@@//bazel:antt=//:other", "--//bazel:antt=//:other":
            self.assertIn("selects the compiler", self.run_of("//compiler/a", flag, CHECKED_BY="c0ffee")[0])
        self.assertEqual(self.run_of("//compiler/a", override)[0], ["//compiler/a"])
        self.assertEqual(self.command[-1], override)
        self.assertEqual(self.run_of(*RULES)[0], [*RULES])
        self.assertFalse(Path(fixed_compiler.LEFT_OUT).exists())
        self.assertEqual(self.run_of(*RULES, "--config=mine", CHECKED_BY="c0ffee")[0], [*RULES][:3])
        self.assertEqual(self.command[-5:-3], ["--config=mine", "--symlink_prefix=bazel-"])
        self.assertEqual(self.command[-1], "--//bazel:rattle=//:bootstrapped")
        self.assertEqual(self.command[-3:-1], ["--define=checked=off", "--//bazel:antt=@antt_src//:antt"])
        (self.folder / "build/checked").mkdir(parents=True)
        self.run_of(*RULES, "--config=mine", CHECKED_BY="c0ffee")
        self.assertEqual(self.command[-3:-1], ["--define=checked=keep", "--//bazel:antt=@antt_src//:antt"])
        self.run_of(*RULES, "--define=checked=off", "--config=mine", CHECKED_BY="c0ffee")
        self.assertEqual(self.command[-3], "--define=checked=off")
        self.assertEqual(json.loads(Path(fixed_compiler.NAMED).read_text()), {label: RULES[label] for label in [*RULES][:3]})
        self.assertEqual(Path(fixed_compiler.LEFT_OUT).read_text().split(), [*RULES][3:])
        self.assertIn("none of these targets", self.run_of("//tests/errors:x_test", CHECKED_BY="c0ffee")[0])
        self.assertIn("none of these targets", self.run_of("//bazel:compiler_logic", CHECKED_BY="c0ffee")[0])

    def test_how_an_author_asks_for_it(self):
        with mock.patch.object(on_github, "started", side_effect=SystemExit) as started:
            with self.assertRaises(SystemExit):
                on_github.test("--checked-by=main", "--norun_validations", "//compiler")
            started.assert_called_once_with("tests.yml", "targets=--norun_validations //compiler", "checked_by=main")
            with self.assertRaises(SystemExit):
                on_github.test("--machine=own-checked-by", "//compiler")
            started.assert_called_with("tests.yml", "targets=//compiler", "machine=own-checked-by")
            with self.assertRaisesRegex(SystemExit, "only the targets that you name"):
                on_github.test("--checked-by=main")
            with self.assertRaisesRegex(SystemExit, "only --checked-by=main"):
                on_github.test("--checked-by=other", "//compiler")

    def test_the_answers_last_line_says_it(self):
        def run(*command):
            Path(command[-1], "part-1").mkdir()
            Path(command[-1], "part-1", fixed_compiler.REPORT).write_text("  A\n  NO EVIDENCE\n")
            Path(command[-1], "part-1/results-1-of-1.json").write_text('{"//compiler/a:a_test": {"status": "PASSED"}}')

        said = io.StringIO()
        ended = {"started": lambda *_: (True, "7", "https://a.run", "at abc"), "run": run}
        with mock.patch.multiple(on_github, **ended), contextlib.redirect_stdout(said):
            self.assertFalse(on_github.test("--checked-by=main", "//compiler"))
        self.assertRegex(said.getvalue(), r"^PASS 1 targets: .*, with --checked-by=main, ")
        self.assertTrue(said.getvalue().endswith("  All of it: https://a.run\n  A\n  NO EVIDENCE\n"), said.getvalue())

        def without(*command):
            run(*command)
            Path(command[-1], "part-1", fixed_compiler.REPORT).unlink()

        said = io.StringIO()
        with mock.patch.multiple(on_github, **ended | {"run": without}), contextlib.redirect_stdout(said):
            self.assertTrue(on_github.test("--checked-by=main", "//compiler"))
        self.assertRegex(said.getvalue(), r"^FAIL 1 targets: (.*\n)+  The run doesn't say which compiler checked what")

    def test_the_step_that_tests_knows_whose_compiler_it_is(self):
        """Or it would run what only tries main's compiler, and that passes."""
        trial = (fixed_compiler.ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  compiler:\n")[0]
        step = next(step for step in trial.split("\n\n") if "- name: Test\n" in step)
        self.assertIn("          CHECKED_BY: ${{ steps.build.outputs.checked_by }}\n", step.partition("        run:")[0])

    def test_a_file_that_moved_has_changed_under_both_names(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        for command in (
            ("init", "--quiet"),
            ("add", "."),
            ("commit", "--quiet", "--message", "1"),
            ("mv", "x.rt", "moved\u2099.rt"),
            ("commit", "--quiet", "--message", "2"),
        ):
            if command[0] == "init":
                (self.folder / "x.rt").write_text("the same\n")
            subprocess.run([*git, *command], check=True)
        with mock.patch.object(fixed_compiler, "ROOT", self.folder):
            self.assertEqual(sorted(fixed_compiler.changed_since("HEAD~1")), ["moved\u2099.rt", "x.rt"])

    def test_no_name_of_this_commit_for_mains_compiler(self):
        trial = (fixed_compiler.ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  compiler:\n")[0]
        keep = next(step for step in trial.split("\n\n") if "- name: Keep this commit's compiler\n" in step)
        self.assertIn("        if: ${{ !inputs.checked_by }}", keep)

    def test_the_last_commit_of_main_with_a_published_compiler(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        root, tools = self.folder / "root", self.folder / "root/tools/ci"
        tools.mkdir(parents=True)
        (tools / "compiler-inputs").write_text("#!/bin/sh\ncat version\n")
        (tools / "get-compiler").write_text('#!/bin/sh\nmkdir -p "$1/rattle/build" && cp "$1/version" "$1/rattle/build/rattle"\n')
        for tool in tools.iterdir():
            tool.chmod(0o755)
        subprocess.run([*git, "init", "--quiet"], cwd=root, check=True)
        for version in ("1", "2", "3"):  # 2 has none published, and 3 is the branch's own
            (root / "version").write_text(version)
            subprocess.run([*git, "add", "."], cwd=root, check=True)
            subprocess.run([*git, "commit", "--quiet", "--message", version], cwd=root, check=True)
            if version == "2":
                subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=root, check=True)
        gh, output = self.folder / "gh", self.folder / "output"
        gh.write_text("#!/bin/sh\necho rattle-1.sha256\n")
        gh.chmod(0o755)
        settings = {"PATH": f"{self.folder}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b", "GITHUB_OUTPUT": str(output)}
        settings["HOME"] = str(self.folder)
        with mock.patch.multiple(fixed_compiler, ROOT=root, RATTLE=root / "rattle"), mock.patch.dict(os.environ, settings):
            (built := self.folder / ".cache/bazel/_bazel_x").mkdir(parents=True)
            with self.assertRaisesRegex(SystemExit, "Bazel has built something on this machine before"):
                fixed_compiler.get()
            built.rmdir()
            gh.write_text("#!/bin/sh\necho rattle-3.sha256\n")
            with self.assertRaisesRegex(SystemExit, "none of the last 20 commits of main below this one"):
                fixed_compiler.get()
            self.assertFalse(output.exists() or (root / "rattle/build/rattle").exists())
            self.assertEqual(fixed_compiler.said_by("git", "worktree", "list", "--porcelain").count("worktree "), 1)
            gh.write_text("#!/bin/sh\necho rattle-1.sha256\n")
            fixed_compiler.get()
        first = subprocess.run([*git, "rev-parse", "HEAD~2"], cwd=root, check=True, stdout=subprocess.PIPE, text=True).stdout
        self.assertEqual((root / "rattle/build/rattle").read_text(), "1")
        self.assertEqual(output.read_text(), f"checked_by={first.strip()}\n")


if __name__ == "__main__":
    unittest.main()
