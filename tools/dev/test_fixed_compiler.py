#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a trial says whose proofs main's compiler checked: which it did, and that it is no evidence for the edited one."""

import contextlib
import io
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
}


class FixedCompiler(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)

    def test_which_theorems_were_checked(self):
        rattle, built = self.folder / "rattle", self.folder / "bin"
        for file in ("build/rattle", *(f"compiler/{it}/BUILD.bazel" for it in ("a", "b", "lists", "proving"))):
            (rattle / file).parent.mkdir(parents=True, exist_ok=True)
            (rattle / file).write_bytes(b"x")
        # The types of b's theorem weren't checked, and a program has no such step.
        steps = ("library/core/core.typing", "compiler/a/a.theorem", "compiler/a/a.typing", "compiler/a/a.tests.theorem")
        for file in (*steps, "compiler/b/b.theorem", "external/other/c.typing"):
            (built / file).parent.mkdir(parents=True, exist_ok=True)
            (built / file).touch()
        # b's types failed, but a test's folder has a link to them all the same, and copies of others.
        there = built / "compiler/b/b_test.sh.runfiles/_main/compiler"
        for place, name in ((there / "b", "b.typing"), (there / "a", "a.typing"), (built / "compiler/b", "linked.typing")):
            place.mkdir(parents=True, exist_ok=True)
            (place / name).symlink_to(built / "compiler" / place.name / name if name != "linked.typing" else "a.typing")
        (there / "a/a.tests.theorem").touch()
        (built / "compiler/lists/lists.checked").mkdir(parents=True)
        for file, end in (("library/core/core.typing", "taken"), ("compiler/a/a.typing", "tar")):
            (built / f"{file}.record").mkdir()
            (built / f"{file}.record/0123.{end}").touch()
        changed = [f"rattle/compiler/{it}" for it in ("a/src/x.rt", "b/proofs/Y.antt", "lists/src/Z.antt", "proving/src/lib.rt")]
        with mock.patch.object(fixed_compiler, "RATTLE", rattle):
            words = ("c0ffee", built, [*changed, "docs/x.md"], ["//a:x_test", "//a:y"])
            compiler, *rest, last = fixed_compiler.report(*words, False)
            self.assertEqual(fixed_compiler.report(*words, True)[:-3], [compiler, *rest])
            failed = "\n".join(fixed_compiler.report(*words, True)[-3:-1])
            self.assertEqual(fixed_compiler.report("c0ffee", built, ["docs/x.md"], [], True)[3:-1], [])
        self.assertRegex(failed, "MAY BE NO MISTAKE OF YOURS: .* before your edit of compiler/a compiler/proving\\.\n.*Try without")
        self.assertRegex(last, "MAIN'S COMPILER CHECKED THESE PROOFS AND BUILT THESE TESTS, NOT YOURS.* no evidence for a merge$")
        self.assertRegex(compiler, "commit c0ffee, SHA-256 2d711642b726b044")
        # The whole list, not only how many: b's proof failed, so the first two lines mustn't name it.
        self.assertEqual(
            rest,
            [
                "  It checked 3 theorems. In this run: //compiler/a:a //compiler/a:a.tests",
                "  In an earlier run, of the same inputs: //library/core:core",
                "  CHANGED SINCE THAT COMMIT, AND NO THEOREM CHECKED THERE: compiler/b compiler/proving",
                "  NOT RUN, since these would only try main's compiler: //a:x_test //a:y",
                "  IT LACKS YOUR CHANGE to how proofs are made, so nothing here has tried that",
            ],
        )

    def run_of(self, *named, **variables):
        """What Bazel is asked to do, and what tests.py says."""
        ran, said = mock.Mock(return_value=mock.Mock(returncode=0)), io.StringIO()
        rules = {label: {"ruleClass": kind, "attribute": []} for label, kind in RULES.items()}
        patches = {"all_targets": lambda _: {label: rules[label] for label in named}, "features": set, "query": lambda _: []}
        bazel, here = mock.patch.object(upstream.subprocess, "run", ran), mock.patch.dict(os.environ, variables)
        with mock.patch.multiple(upstream, **patches), bazel, here, contextlib.redirect_stdout(said):
            error = upstream.main(1, 1, *named)
        return Path("targets").read_text().split() if ran.called else error, said.getvalue()

    def test_what_would_only_try_mains_compiler_is_left_out(self):
        self.assertEqual(self.run_of(*RULES)[0], [*RULES])
        self.assertFalse(Path(fixed_compiler.LEFT_OUT).exists())
        self.assertEqual(self.run_of(*RULES, CHECKED_BY="c0ffee")[0], [*RULES][:3])
        self.assertEqual(Path(fixed_compiler.LEFT_OUT).read_text().split(), [*RULES][3:])
        self.assertIn("none of these targets", self.run_of("//tests/errors:x_test", CHECKED_BY="c0ffee")[0])

    def test_how_an_author_asks_for_it(self):
        with mock.patch.object(on_github, "started", side_effect=SystemExit) as started:
            with self.assertRaises(SystemExit):
                on_github.test("--checked-by=main", "--norun_validations", "//compiler")
            started.assert_called_once_with("tests.yml", "targets=--norun_validations //compiler", "checked_by=main")
            with self.assertRaisesRegex(SystemExit, "only the targets that you name"):
                on_github.test("--checked-by=main")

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

    def test_no_name_of_this_commit_for_mains_compiler(self):
        trial = (fixed_compiler.ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  compiler:\n")[0]
        keep = next(step for step in trial.split("\n\n") if "- name: Keep this commit's compiler\n" in step)
        self.assertIn("        if: ${{ !steps.build.outputs.checked_by }}", keep)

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
        with mock.patch.multiple(fixed_compiler, ROOT=root, RATTLE=root / "rattle"), mock.patch.dict(os.environ, settings):
            fixed_compiler.get()
        first = subprocess.run([*git, "rev-parse", "HEAD~2"], cwd=root, check=True, stdout=subprocess.PIPE, text=True).stdout
        self.assertEqual((root / "rattle/build/rattle").read_text(), "1")
        self.assertEqual(output.read_text(), f"checked_by={first.strip()}\n")


if __name__ == "__main__":
    unittest.main()
