#!/usr/bin/env python3
"""Plants one fault for each rule of check.py's, and sees that this rule turns red."""

import ast
import contextlib
import fcntl
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import check

HERE = Path(__file__).resolve().parent


def git(folder, *arguments):
    done = subprocess.run(["git", *arguments], cwd=folder, capture_output=True, text=True)
    assert not done.returncode, done.stderr
    return done.stdout.strip()


@contextlib.contextmanager
def alone():
    """Git can fail if two processes add or remove worktrees at once, and run_tests.py runs four of this one."""
    with open(__file__, encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


class PlantedFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.copy = Path(cls.scratch.name) / "copy"
        with alone():
            git(HERE, "worktree", "add", "--detach", str(cls.copy), "HEAD")
        cls.start = git(cls.copy, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        with alone():
            git(HERE, "worktree", "remove", "--force", str(cls.copy))
        cls.scratch.cleanup()

    def tearDown(self):
        git(self.copy, "reset", "--hard", self.start)
        git(self.copy, "clean", "-fd")

    def check(self, crates=False):
        """The first line that the check prints. Only with `crates` does it also build and test the crates that differ."""
        command = [sys.executable, "-B", str(HERE / "check.py"), str(self.copy), *([] if crates else ["--rules"])]
        return subprocess.run(command, capture_output=True, text=True).stdout.splitlines()[0]

    def commit(self, message, *options, address="x@users.noreply.github.com"):
        person = ["-c", "user.name=x", "-c", f"user.email={address}", "-c", "commit.gpgsign=false"]
        git(self.copy, *person, "commit", "--allow-empty", "--message", message, *options)

    def append(self, file, text):
        with open(self.copy / file, "a", encoding="utf-8") as opened:
            opened.write(text)

    def problem(self, state):
        self.append("docs/known-problems.csv", f"ZZ1,A new one,here,{state}\n")

    def test_it_compares_with_the_commit_that_it_is_given(self):
        self.problem("no,no,3,open,")
        self.commit("a new problem", "--all")
        since = git(self.copy, "rev-parse", "HEAD")
        git(self.copy, "revert", "--no-commit", "HEAD")
        self.assertEqual(check.problems(check.Tree(self.copy, "origin/main")), [])
        self.assertIn("ZZ1 is gone", "".join(check.problems(check.Tree(self.copy, since))))

    def test_nothing_planted(self):
        self.assertTrue(self.check().startswith("PASS"))

    def test_python(self):
        self.append("tools/ci/measure.py", "import os\n")
        self.assertEqual(self.check(), "FAIL python")

    def test_an_annotation_that_python_3_9_cannot_read(self):
        self.append("tools/ci/measure.py", "\n\ndef same(limit: int | None):\n    return limit\n")
        self.assertEqual(self.check(), "FAIL python")

    def test_shell(self):
        self.append("tools/ci/compiler-inputs", "echo $undefined_thing\n")
        self.assertEqual(self.check(), "FAIL shell")

    def test_settings_in_the_root(self):
        (self.copy / "docs/cargo").mkdir()
        self.append("docs/cargo/config.toml", "[profile.release]\noverflow-checks = false\n")
        self.assertTrue(self.check().startswith("PASS"))
        (self.copy / ".cargo").symlink_to("docs/cargo")  # as good as a folder
        self.assertEqual(self.check(), "FAIL root")

    def test_workflows(self):
        self.append(".github/workflows/compiler.yml", "      - run: echo ${{ nope.x }}\n")
        self.assertEqual(self.check(), "FAIL workflows")

    def test_link_to_no_file(self):
        self.append("SECURITY.md", "[x](nowhere.md)\n")
        self.assertEqual(self.check(), "FAIL links")

    def test_link_to_no_heading(self):
        self.append("SECURITY.md", "[x](ROADMAP.md#nope)\n")
        self.assertEqual(self.check(), "FAIL links")

    def test_page_that_moved(self):
        git(self.copy, "mv", "rattle/docs/GUIDE.md", "rattle/docs/MOVED.md")
        self.assertEqual(self.check(), "FAIL links")

    def test_fixed_with_no_test(self):
        self.problem("no,no,3,fixed,")
        self.assertEqual(self.check(), "FAIL problems")

    def test_open_with_no_phase(self):
        self.problem("no,no,,open,")
        self.assertEqual(self.check(), "FAIL problems")

    def test_call_that_arm64_lacks(self):
        table = self.copy / "rattle/targets/aarch64-linux/runtime/src/kernel.rt"
        table.write_text(re.sub(r'.*"ioctl_fionread".*\n', "", table.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertEqual(self.check(), "FAIL calls")

    def test_shared_package_that_names_a_target(self):
        self.append(
            "rattle/logic/system/BUILD.bazel", '# "//targets/cpu/arm64/model"\nalias(name = "x", actual = "//targets:chosen")\n'
        )
        self.assertTrue(self.check().startswith("PASS"))
        self.append("rattle/tests/ffi/threads/BUILD.bazel", '# "x"\nX = "//targets:macos"\n')
        self.assertNotIn("boundary", self.check())
        git(self.copy, "checkout", "--", "rattle/tests")
        labels = ["//targets/cpu/arm64/model", "//targets:cpu/arm64/table.bzl", "@rattle//logic/macos:x", "//targets:macos"]
        for label in [*labels, "//targets:arm64", "//targets:chosen_by_me"]:
            self.append("rattle/bazel/visibility.bzl", f'X = "{label}"\n')
            self.assertEqual(self.check(), "FAIL boundary")
            git(self.copy, "checkout", "--", "rattle/bazel/visibility.bzl")

    def test_calls_under_another_name(self):
        lists = self.copy / "rattle/library/std/specs/Allows.antt"
        lists.write_text(lists.read_text(encoding="utf-8").replace("calls_named", "only_calls"), encoding="utf-8")
        self.assertEqual(self.check(), "FAIL generated, calls")

    def test_changed_with_no_notice(self):
        self.append("antt/lib/src/Algebra.antt", "-- x\n")
        self.assertEqual(self.check(), "FAIL notices")

    def test_marker_of_a_merge(self):
        self.append("ROADMAP.md", "<" * 7 + " HEAD\n")
        self.assertEqual(self.check(), "FAIL merged")

    def test_second_notice(self):
        page = self.copy / "antt/README.md"
        text = page.read_text(encoding="utf-8")
        page.write_text("<!-- Changed by the Rattled project: one. -->\n" * 2 + text, encoding="utf-8")
        self.assertEqual(self.check(), "FAIL merged")

    def test_two_forms_of_one_change(self):
        page = self.copy / "docs/CHANGES.md"
        row = page.read_text(encoding="utf-8").splitlines()[6]
        self.append("docs/CHANGES.md", row.replace(" |", ", and more |") + "\n")
        self.assertEqual(self.check(), "FAIL merged")

    def test_changed_result_of_a_test(self):
        for name in ["rattle/tests/errors/bindings/async_clauses.stderr", "rattle/tests/language/patterns/keys/stdout"]:
            self.append(name, "x\n")
        self.assertRegex(self.check(), "^PASS")

    def test_intent(self):
        self.append("INTENT.md", "x\n")
        self.assertEqual(self.check(), "FAIL owner")

    def test_intent_that_the_owner_asked_for(self):
        self.append("INTENT.md", "x\n")
        self.commit('Add x\n\nOwner: ""', "--all")
        self.assertEqual(self.check(), "FAIL owner")
        self.commit('Add x\n\nOwner: "please\nadd x"', "--amend")
        self.assertRegex(self.check(), "^PASS")

    def test_intent_that_a_later_commit_restores(self):
        before = (self.copy / "INTENT.md").read_text(encoding="utf-8")
        self.append("INTENT.md", "x\n")
        self.commit("Add x", "--all")
        (self.copy / "INTENT.md").write_text(before, encoding="utf-8")
        self.commit("Take x back", "--all")
        self.assertEqual(self.check(), "FAIL owner")

    def test_intent_that_moved(self):
        git(self.copy, "mv", "INTENT.md", "docs/INTENT.md")
        self.assertIn("owner", self.check())

    def test_problem_that_vanished(self):
        file = self.copy / "docs/known-problems.csv"
        file.write_text(re.sub(r"(?m)^HO1,.*\n", "", file.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertEqual(self.check(), "FAIL problems")

    def test_silent_problem_that_blocks_nothing(self):
        for blocks in ("no", ""):
            self.problem(f"yes,{blocks},3,open,")
            self.assertEqual(self.check(), "FAIL problems")

    def test_comma_outside_of_quotes(self):
        self.problem("no,no,3,fixed,SECURITY.md (this, that)")
        self.assertEqual(self.check(), "FAIL problems")

    def test_limit_that_has_a_phase(self):
        self.problem("no,no,3,limit,A reason")
        self.assertEqual(self.check(), "FAIL problems")

    def test_changed_file_that_moved(self):
        for number in range(100):
            self.append(f"docs/{number}.md", f"{number}\n")
        git(self.copy, "add", "docs")
        git(self.copy, "mv", "antt/lib/src/Algebra.antt", "antt/lib/src/Moved.antt")
        self.assertNotIn("notices", self.check())
        self.append("antt/lib/src/Moved.antt", "-- one more line\n")
        self.assertIn("notices", self.check())

    def test_changed_file_with_a_symbol_in_its_name(self):
        name = next(name for name in git(self.copy, "ls-files", "-z", "antt/third_party").split("\0") if not name.isascii())
        self.append(name, "\n")
        self.assertEqual(self.check(), "FAIL notices")

    def test_odd_file_name(self):
        (self.copy / '.github/workflows/a"b.yml').write_text("nonsense: true\n", encoding="utf-8")
        self.assertEqual(self.check(), "FAIL workflows")

    def test_long_guide(self):
        self.append("AGENTS.md", "line\n" * 60)
        self.assertEqual(self.check(), "FAIL short")

    def test_home_folder(self):
        self.append("ROADMAP.md", "/" + "Users/someone\n")
        self.assertEqual(self.check(), "FAIL private")

    def test_address_in_a_commit(self):
        self.commit("x", address="x@example.com")
        self.assertEqual(self.check(), "FAIL private")

    def test_link_to_a_page_of_others_in_a_commit(self):
        pages = ["https://github.com/anthropics/rattle/pull/171", "anthropics/rattle#171", "bmarti44/rattled#1, and #2"]
        for page, says in zip(pages, ["FAIL quiet", "FAIL quiet", "PASS"]):
            git(self.copy, "reset", "--hard", self.start)
            self.commit(f"From {page}")
            self.assertTrue(self.check().startswith(says), page)

    def test_a_list_that_macos_has_too(self):
        for name in ["specs/Allows.antt", "proofs/Invariants.antt"]:
            git(self.copy, "reset", "--hard", self.start)
            self.append(f"rattle/library/std/{name}", "-- x\n")
            self.assertEqual(self.check(), "FAIL generated", name)
        self.append("rattle/library/std/generate-allowances.py", "# x\n")
        self.assertRegex(self.check(), "^PASS")

    def test_rules_of_threads_that_a_test_has_a_copy_of(self):
        order = "rattle/targets/cpu/arm64/threads/src/Order.antt"
        self.append(order, "\n-- x\n")
        self.assertRegex(self.check(), "^PASS")
        rule = "  pub is_in_order : IsInOrder p id i (access_of i (registers_of p id))\n"
        for system in ["linux", "macos"]:
            process = self.copy / f"rattle/targets/os/{system}/threads/src/Process.antt"
            text = process.read_text(encoding="utf-8")
            self.assertIn(rule, text)
            process.write_text(text.replace(rule, ""), encoding="utf-8")
            self.assertEqual(self.check(), "FAIL copied", system)
            process.write_text(text, encoding="utf-8")
        (self.copy / order).unlink()
        found = "".join(check.copied(check.Tree(self.copy, "origin/main")))
        self.assertIn(f"{order} isn't there", found)
        self.assertNotIn("write", found)

    def test_unformatted_rust(self):
        self.append("antt/crates/antt-bytes/src/lib.rs", "// Changed by the Rattled project.\nfn  spaces() {}\n")
        self.assertEqual(self.check(), "FAIL rust")

    def test_a_formatter_that_the_tree_brings_along(self):
        ran = Path(self.scratch.name) / "ran"
        (self.copy / "antt/mine/bin").mkdir(parents=True)
        (self.copy / "antt/mine/lib").mkdir()
        for name in ("rustc", "rustfmt"):
            (self.copy / "antt/mine/bin" / name).write_text(f"#!/bin/sh\ntouch '{ran}'\n")
            (self.copy / "antt/mine/bin" / name).chmod(0o755)
        (self.copy / "antt/rust-toolchain.toml").write_text(f'[toolchain]\npath = "{self.copy.resolve()}/antt/mine"\n')
        self.append("antt/crates/antt-bytes/src/lib.rs", "fn  spaces() {}\n")
        self.assertIn("rust", self.check())
        self.assertFalse(ran.exists())

    def test_broken_crate(self):
        self.append("antt/crates/antt-bytes/src/lib.rs", "// Changed by the Rattled project.\nfn unused() {}\n")
        self.assertEqual(self.check(crates=True), "FAIL crates")

    def test_crate_that_others_use(self):
        file = self.copy / "antt/crates/antt-bytes/src/span.rs"
        text = file.read_text(encoding="utf-8").replace("fn in_words", "fn in_other_words")
        file.write_text(text + "// Changed by the Rattled project.\n", encoding="utf-8")
        self.assertEqual(self.check(crates=True), "FAIL crates")

    def test_log_that_a_link_leads_elsewhere(self):
        victim = Path(self.scratch.name) / "victim"
        victim.write_text("mine")
        (self.copy / ".agent").mkdir()
        (self.copy / ".agent/check.log").symlink_to(victim)
        (self.copy / f".agent/check-{self.copy.name}.log").symlink_to(victim)
        self.append("SECURITY.md", "[x](nowhere.md)\n")
        self.assertEqual(self.check(), "FAIL links")
        self.assertEqual(victim.read_text(), "mine")


class Selection(unittest.TestCase):
    """Which tests a changed file asks for."""

    def selected(self, *files, path=None):
        return check.crates(SimpleNamespace(root=check.pinned.ROOT, changed=files), path)

    def test_a_manifest_that_cargo_cannot_read(self):
        failed = SimpleNamespace(returncode=101, stdout="", stderr="error: unclosed table\n --> Cargo.toml:3:9")
        said = self.assertRaisesRegex(SystemExit, "FAIL cargo metadata .*\nerror: unclosed table")
        with mock.patch.object(check.subprocess, "run", return_value=failed), said:
            self.selected("antt/Cargo.toml")

    def test_a_program_that_cargo_calls_by_another_name(self):
        self.assertEqual(self.selected("antt/crates/antt/tests/report.rs"), {"antt": ["--test=antt_report"]})

    def test_a_program_that_is_a_folder(self):
        self.assertEqual(
            self.selected("antt/crates/antt-core/tests/core/main.rs"), self.selected("antt/crates/antt-core/tests/core/x.rs")
        )
        self.assertEqual(self.selected("antt/crates/antt-core/tests/core/x.rs"), {"antt-core": ["--test=antt_core_alone"]})

    def test_a_file_that_many_programs_share(self):
        self.assertEqual(self.selected("antt/crates/antt/tests/common/mod.rs"), {"antt": ["--bins"]})
        self.assertEqual(self.selected("antt/crates/antt-elab/tests/common/mod.rs"), {"antt-elab": []})

    def test_crates_in_other_places(self):
        self.assertEqual(self.selected("antt/tools/agda2antt/src/main.rs"), {"agda2antt": []})
        self.assertEqual(len(self.selected("antt/kernels/proved/src/lib.rs", "antt/kernels/proved/store/src/lib.rs")), 2)

    def test_only_what_the_path_names(self):
        files = ["antt/crates/antt-bytes/src/lib.rs", "antt/crates/antt-text/src/lib.rs"]
        self.assertEqual(list(self.selected(*files, path="antt/crates/antt-text")), ["antt-text"])
        self.assertEqual(self.selected("README.md"), {})

    def test_what_is_left_out_is_said(self):
        tree = SimpleNamespace(changed=["antt/crates/antt/tests/common/mod.rs", "antt/lib/Prim.antt", "docs/x.md"])
        self.assertEqual(check.not_run(tree, {"antt": ["--bins"]}), ["antt/lib", "the test programs of the crate antt"])
        self.assertEqual(check.not_run(tree, {}), ["antt/lib"])


# What was used here and came after Python 3.9. contexts.py has what tests need of it.
LATER = {"self.enterContext", "cls.enterClassContext", "contextlib.chdir", "hashlib.file_digest", "datetime.UTC", "zip with strict"}


def later(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            yield f"{node.value.id}.{node.attr}", node
        elif isinstance(node, ast.ImportFrom):
            yield from ((f"{node.module}.{name.name}", node) for name in node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and "strict" in [it.arg for it in node.keywords]:
            yield f"{node.func.id} with strict", node


class OldPython(unittest.TestCase):
    def test_nothing_that_only_a_newer_python_has(self):
        """Tests too, since agents run them on a Mac. Ruff can't tell, and on Linux nothing runs with 3.9."""
        found = []
        for file in sorted(HERE.parent.rglob("*.py")):
            names = later(ast.parse(file.read_text(encoding="utf-8")))
            found += [f"{file.relative_to(HERE.parent)}:{node.lineno} uses {name}" for name, node in names if name in LATER]
        self.assertEqual(found, [])

    @unittest.skipUnless(sys.platform == "darwin", "only a Mac has it")
    def test_a_mac_s_own_python_loads_the_tools(self):
        """`./dev` runs with it if no newer one comes first. Ruff knows the grammar of 3.9, but not what its modules lack."""
        folders = [HERE, HERE.parent / "ci"]
        names = sorted(file.stem for folder in folders for file in folder.glob("*.py"))
        code = f"import sys; sys.path[:0] = {[*map(str, folders)]}; import {', '.join(names)}"
        done = subprocess.run(["/usr/bin/python3", "-B", "-c", code], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
