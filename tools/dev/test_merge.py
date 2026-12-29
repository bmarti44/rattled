#!/usr/bin/env python3
"""A change is refused for each rule that it breaks, and for no other reason."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import merge
from merge import refusals

INTENT = "Intent: yes, goal 2\nIt keeps the rules from being skipped."
JUDGE = "Judge: yes, Astra, it only adds a rule"


PASSED = [("check", "success"), ("all tests", "success")]


def refused(contains_main=True, files=("docs/x.md",), taken_back=(), comments=(INTENT,), checks=PASSED, native=merge.NATIVE):
    jobs = {name for name, how in checks if how == "success"}
    return " ".join(refusals(contains_main, files, taken_back, comments, jobs, native, checks))


class Refusals(unittest.TestCase):
    def test_a_good_one(self):
        self.assertEqual(refused(), "")
        self.assertNotIn("intent", refused(comments=["Intent: yes, goals 1 and 3"]))

    def test_behind_main(self):
        self.assertIn("newest main", refused(contains_main=False))

    def test_no_word_on_its_intent(self):
        self.assertIn("Intent", refused(comments=[]))
        self.assertIn("Intent", refused(comments=["Intent: no, question 3"]))
        self.assertIn("Intent", refused(comments=["I would say Intent: yes, goal 2"]))

    def test_a_command_that_fails_says_why(self):
        with self.assertRaisesRegex(SystemExit, "nonsense"):
            merge.run("git", "nonsense")

    def test_a_binary_file_can_be_read(self):
        self.assertEqual(merge.run("printf", r"\377"), "\ufffd")

    def test_the_last_word_counts(self):
        self.assertIn("Intent", refused(comments=[INTENT, "Intent: no, question 4"]))
        self.assertEqual(refused(comments=["Intent: no, question 4", INTENT]), "")
        self.assertIn("Judge", refused(files=["dev"], comments=[INTENT, JUDGE, "Judge: no, Astra, it drops a rule"]))

    def test_lessons_need_no_judge(self):
        self.assertEqual(refused(files=["tools/dev/lessons.json"]), "")

    def test_checks_need_a_judge(self):
        for file in (
            "dev",
            "tools/dev/check.py",
            ".github/workflows/é.yml",
            "antt/kernels/x.rs",
            "antt/third_party/cubical/crates/antt-core/built-in/prim.core.antt",
            "rattle/third_party/iris/logic/assertions/src/Assertion.antt",
            "rattle/compiler/antt-facade/src/check.rs",
            "rattle/compiler/backend/refinement/behavior/src/Behavior.antt",
            "rattle/compiler/cli/defs.bzl",
            "rattle/compiler/proving/prover/src/select.rt",
            "rattle/compiler/driver/src/testing.rt",
            "rattle/examples/exprc/cli/run.sh",
            "rattle/targets/aarch64-linux/runtime/src/kernel.rt",
            "rattle/targets/os/macos/process/src/Theorem.antt",
            "rattle/.bazelrc",
            "rattle/.bazelversion",
            ".bazeliskrc",
            "rattle/.bazeliskrc",
            "rattle/.bazelignore",
            "rattle/tools/bazel",
            "rattle/tools/bazel.linux-x86_64",
            "rattle/MODULE.bazel.lock",
            "rattle/rattle-run",
            "rattle/docs/THREAT_MODEL.md",
            "rattle/docs/THREAT_MODEL_DETAILS.md",
            ".claude/settings.json",
            "AGENTS.md",
            "rattle/library/CLAUDE.md",
            "rattle/.claude/skills",
            ".agents/skills",
            "skills/rattle/SKILL.md",
            "docs/WORKING.md",
            "docs/READY.md",
        ):
            self.assertIn("Judge", refused(files=[file]))
            self.assertEqual(refused(files=[file], comments=[INTENT, JUDGE]), "")
        self.assertEqual(
            refused(files=["rattle/compiler/lower/src/lib.rt", "rattle/library/std/src/vec.rt", "rattle/docs/GUIDE.md"]), ""
        )

    def test_a_judge_gives_a_reason(self):
        for word in ("Judge: yes, Astra", "Judge: yes, Astra,", "Judge: yes, Astra, ", "Judge: yes, , it is right"):
            self.assertIn("Judge", refused(files=["dev"], comments=[INTENT, word]))

    def test_a_long_list_says_that_it_goes_on(self):
        self.assertIn("  and 5 more", refused(files=[f"tools/{number}" for number in range(25)]))

    def test_a_promise_that_is_taken_back_needs_a_judge(self):
        self.assertIn("  the contract of at in vec.rt", refused(taken_back=["the contract of at in vec.rt"]))
        self.assertEqual(refused(taken_back=["the contract of at in vec.rt"], comments=[INTENT, JUDGE]), "")

    def test_github_has_to_pass(self):
        self.assertIn("failure", refused(checks=[("check", "failure")]))
        self.assertIn("nothing yet", refused(checks=[("check", None)]))
        self.assertIn("GitHub's check", refused(checks=[]))
        self.assertIn("build", refused(checks=[*PASSED, ("build", "failure")]))

    def test_a_skipped_check_is_no_pass(self):
        self.assertIn("GitHub's check", refused(checks=[("check", "skipped")]))
        self.assertEqual(refused(checks=[*PASSED, ("publish", "skipped")]), "")

    def test_a_failure_beside_a_pass_of_the_same_name(self):
        self.assertIn("failure", refused(checks=[*PASSED, ("build", "failure"), ("build", "success")]))

    def test_code_needs_all_tests(self):
        few, code = [("check", "success"), ("all tests", "skipped")], "rattle/compiler/lower/src/lib.rt"
        self.assertEqual(refused(checks=few), "")
        for file in (code, "tools/ci/measure.py", ".github/workflows/tests.yml"):
            self.assertIn("all tests", refused(checks=few, files=["docs/x.md", file]))
        self.assertEqual(refused(checks=[*few, *PASSED], files=[code]), "")

    def test_a_target_needs_its_own_machines(self):
        mac, linux = merge.NATIVE
        for file, asked in (
            ("rattle/targets/aarch64-macos/plain-build/BUILD.bazel", {mac, linux}),
            ("rattle/targets/os/macos/std/specs/Allows.antt", {mac}),
            ("rattle/logic/macos/calls/src/Calls.antt", {mac}),
            ("rattle/targets/aarch64-linux/tests/run.py", {mac, linux}),
            ("rattle/targets/os/linux/BUILD.bazel", {linux}),
            ("rattle/logic/linux/calls/src/Calls.antt", {linux}),
            ("rattle/targets/cpu/arm64/BUILD.bazel", {mac, linux}),
            ("rattle/targets/table.bzl", {mac, linux}),
            ("rattle/compiler/backend/build/src/lib.rt", {mac, linux}),
            ("rattle/bazel/rules.bzl", {mac, linux}),
            ("rattle/tests/defs.bzl", {mac, linux}),
            *((f"rattle/{name}", {mac, linux}) for name in ("BUILD.bazel", "MODULE.bazel", "MODULE.bazel.lock", ".bazelrc")),
            ("antt/crates/antt-elab/src/artifact.rs", {mac, linux}),
            (mac, {mac}),
            (linux, {linux}),
            ("rattle/targets/x86_64-linux/verdict.txt", set()),
            ("rattle/compiler/typeck/src/lib.rt", set()),
            ("rattle/library/std/src/fs.rt", set()),
            ("rattle/library/std/BUILD.bazel", set()),
            ("rattle/compiler/backend/README.md", set()),
        ):
            for passed in (set(), {mac}, {linux}, {mac, linux}):
                said = refused(files=["docs/x.md", file], comments=[INTENT, JUDGE], native=passed)
                missing = {workflow for workflow in merge.NATIVE if f"hasn't passed {Path(workflow).name}, for {file}" in said}
                self.assertEqual(missing, asked - passed, f"{file} after {passed}: {said}")
                self.assertEqual(bool(said), bool(missing), said)

    def test_the_folders_that_ask_for_a_targets_machines_are_there(self):
        """Or a folder that moves would no longer ask for them."""
        files = merge.run("git", "ls-files").splitlines()
        for workflow, asks in merge.NATIVE.items():
            self.assertIn(workflow, files)
            for folder in ("antt/", "rattle/bazel/", "rattle/compiler/backend/", "rattle/targets/cpu/", "rattle/targets/aarch64-"):
                self.assertTrue(any(file.startswith(folder) and merge.re.match(asks, file) for file in files), folder)
        targets = {file.split("/")[2] for file in files if file.startswith("rattle/targets/") and file.count("/") > 2}
        self.assertEqual(targets, {"aarch64-linux", "aarch64-macos", "cpu", "os", "x86_64-linux"})
        for system, workflow in (("macos", ".github/workflows/macos.yml"), ("linux", ".github/workflows/arm64-linux.yml")):
            for folder in (f"rattle/targets/os/{system}/", f"rattle/logic/{system}/"):
                found = [file for file in files if file.startswith(folder)]
                self.assertTrue(found and all(merge.re.match(merge.NATIVE[workflow], file) for file in found), folder)


class MovingMain(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.remote, self.clone = Path(scratch.name) / "remote", Path(scratch.name) / "clone"
        self.git("init", "--quiet", "--bare", str(self.remote), at=scratch.name)
        self.git("init", "--quiet", str(self.clone), at=scratch.name)
        self.git("remote", "add", "origin", str(self.remote))
        patch = mock.patch.object(merge.pinned, "ROOT", self.clone)
        patch.start()
        self.addCleanup(patch.stop)
        (self.clone / "tools/dev").mkdir(parents=True)
        (self.clone / "tools/dev/merge.py").write_text("import os\nraise SystemExit(int(os.environ['SAYS']))\n")
        self.git("add", ".")
        self.first, self.second, self.third = (self.commit(name) for name in ("first", "second", "third"))
        self.git("push", "--quiet", "origin", f"{self.first}:refs/heads/main", f"{self.second}:refs/heads/work")

    def git(self, *arguments, at=None):
        who = ["-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
        done = subprocess.run(["git", *who, *arguments], cwd=at or self.clone, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(self, message):
        self.git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.git("rev-parse", "HEAD")

    def branches(self):
        found = self.git("for-each-ref", "--format=%(refname:short) %(objectname)", at=self.remote)
        return dict(line.split() for line in found.splitlines())

    def test_main_moves_and_the_branch_goes(self):
        merge.move_main("work", self.second, judged_by=self.first)
        self.assertEqual(self.branches(), {"main": self.second})

    def test_mains_own_copy_decides(self):
        with mock.patch.dict(os.environ, SAYS="1"):
            self.assertEqual(merge.main("work"), 1)
        self.assertEqual(self.branches(), {"main": self.first, "work": self.second})
        with mock.patch.dict(os.environ, SAYS="0"):
            self.assertEqual(merge.main("work"), 0)
        self.assertEqual(self.branches(), {"main": self.second})

    def judge(self, commit, checks=PASSED, comments=(INTENT,), run_of=merge.OURS, native=()):
        """What it asks a person for, and what it compares with when it checks the rules. Each answer has its own page."""
        run, said = merge.run, io.StringIO()
        github = {"comments": [[{"author_association": "OWNER", "body": body}] for body in comments]}
        jobs = [{"name": name, "conclusion": how} for name, how in checks]
        github["check-runs"] = [{"check_runs": [job]} for job in jobs]
        runs = [*((path, event, "success") for path, event in run_of), *native]
        github["runs"] = [
            {"workflow_runs": [{"id": 7, "path": path, "event": event, "conclusion": how}]} for path, event, how in runs
        ]
        github["jobs"] = [{"jobs": [job]} for job in jobs]

        def without_github(*command):
            if command[0] == "git":
                return run(*command)
            asked = command[-1].split("/")[-1].split("?")[0]
            self.assertIn(commit, command[-1] if asked != "jobs" else commit, "it asks for another commit")
            return json.dumps(github[asked])

        rules = mock.Mock(return_value=0)
        with mock.patch.multiple(merge, run=without_github, check=mock.Mock(main=rules)), contextlib.redirect_stdout(said):
            self.assertEqual(merge.judge(commit, self.clone), rules.called)
        return said.getvalue(), rules.called and rules.call_args.kwargs["since"]

    def test_it_compares_with_the_main_that_it_runs_in(self):
        self.git("update-ref", "refs/remotes/origin/main", self.first)  # by an older fetch that ended late
        self.assertIn("newest main", self.judge(self.second)[0])
        self.assertEqual(self.judge(self.third), ("", self.third))

    def test_a_later_page_counts(self):
        self.assertIn("build", self.judge(self.third, [*PASSED, ("build", "failure")])[0])
        self.assertIn("Intent", self.judge(self.third, comments=[INTENT, "Intent: no, question 4"])[0])

    def test_a_commit_that_a_later_one_takes_back_counts(self):
        for name in ("rattle/x.rt", "tools/x.py"):
            (self.clone / name).parent.mkdir(exist_ok=True)
            (self.clone / name).write_text("new")
            self.git("add", ".")
            self.commit("add it")
            self.git("rm", "--quiet", name)
            tip = self.commit("take it back")
            self.git("reset", "--quiet", "--hard", self.third)
            said = self.judge(tip, PASSED[:1])[0]
            self.assertEqual(("all tests" in said, "Judge" in said), (name.startswith("rattle"), name.startswith("tools")), said)

    def test_a_contract_that_a_later_commit_mends_counts(self):
        (self.clone / "a.rt").write_text("fn f() -> u8\n    ensures { result ≡ 4 }\n{ 4 }\n")
        self.git("add", ".")
        main, code = self.commit("a contract"), (self.clone / "a.rt").read_text()
        for text in (code.replace("≡ 4", "≡ result"), code):
            (self.clone / "a.rt").write_text(text)
            self.git("add", ".")
            tip = self.commit("another")
        self.git("reset", "--quiet", "--hard", main)
        self.assertEqual(self.judge(tip)[0].count("the contract of f in a.rt"), 1)

    def test_only_our_own_jobs_say_that_it_passed(self):
        (check, push), (tests, _) = merge.OURS
        self.assertEqual(self.judge(self.third)[0], "")
        for run_of in ((".github/workflows/other.yml", push),), ((check, "pull_request"), (tests, "pull_request")), ():
            self.assertIn("GitHub's check", self.judge(self.third, run_of=run_of)[0])

    def test_only_a_whole_run_shows_a_target(self):
        (self.clone / "antt").mkdir()
        (self.clone / "antt/x.rs").write_text("new")
        self.git("add", ".")
        tip = self.commit("AnTT runs on each target")
        self.git("reset", "--quiet", "--hard", self.third)
        mac, linux = merge.NATIVE
        whole = [(mac, "workflow_dispatch", "success"), (linux, "workflow_dispatch", "success")]
        comments = [INTENT, JUDGE]
        self.assertEqual(self.judge(tip, comments=comments, native=whole)[0], "")
        for other in (("workflow_dispatch", "failure"), ("workflow_dispatch", None), ("push", "success")):
            said = self.judge(tip, comments=comments, native=[whole[0], (linux, *other)])[0]
            self.assertIn("hasn't passed arm64-linux.yml, for antt/x.rs", said)
            self.assertNotIn("macos.yml", said)

    def test_a_reader_follows_links(self):
        (self.clone / "file").write_text("text\nof it")
        (self.clone / "link").symlink_to("file")
        self.git("add", ".")
        commit = self.commit("a link")
        self.assertEqual(merge.content(commit, "link"), "text\nof it\n")
        self.assertEqual(merge.content(commit, "gone"), "")

    def test_a_constant_that_contracts_name(self):
        for name, text in {
            "a.rt": "const STEP: u8 = 2; // small\nconst NEAR: u8 = 2 * STEP;\nconst FREE: u8 = 1;\nstatic LIMIT: u8 = 9;\n"
            'fn say() {\n    print("write `&raw const NEAR` once");\n}\n',
            "b.rt": "fn f() -> u8\n    ensures { result ≡ types.tokens-NEAR }\n{ 4 }\n",
            "specs/B.antt": "abbrev limit = types.LIMIT",
        }.items():
            (self.clone / name).parent.mkdir(exist_ok=True)
            (self.clone / name).write_text(text)
        self.git("add", ".")
        main, code = self.commit("constants"), (self.clone / "a.rt").read_text()
        self.assertEqual(merge.cited(main), {"NEAR", "LIMIT"})
        self.assertEqual(merge.cited(self.first), set())
        for old, new, found in (
            ("= 2;", "= 3;", "STEP"),
            ("= 9", "= 8", "LIMIT"),
            ("2 *", "4 *", "NEAR"),
            ("= 1;", "= 7;", ""),
            ("once", "", ""),
        ):
            (self.clone / "a.rt").write_text(code.replace(old, new))
            self.git("add", ".")
            commit = self.commit("another value")
            self.git("reset", "--quiet", "--hard", main)
            said = self.judge(commit)[0]
            self.assertEqual("Judge" in said, bool(found), said)
            self.assertIn(found and f"the contracts that rest on {found} in a.rt", said)

    def test_a_constant_that_an_earlier_commit_brings(self):
        code = "const LIMIT: u8 = 9;\nfn f() -> u8\n    ensures { result ≡ types.LIMIT }\n{ LIMIT }\n"
        main = self.git("rev-parse", "HEAD").strip()
        for text in (code, code.replace("9", "8")):
            (self.clone / "a.rt").write_text(text)
            self.git("add", ".")
            tip = self.commit("another")
        self.git("reset", "--quiet", "--hard", main)
        self.assertIn("the contracts that rest on LIMIT in a.rt", self.judge(tip)[0])

    def test_newer_work_on_the_branch_stays(self):
        self.git("push", "--quiet", "origin", f"{self.third}:refs/heads/work")
        with self.assertRaises(SystemExit):
            merge.move_main("work", self.second, judged_by=self.first)
        self.assertEqual(self.branches(), {"main": self.first, "work": self.third})

    def test_a_main_that_moved_on_judges_again(self):
        self.git("push", "--quiet", "origin", f"{self.second}:refs/heads/main", f"{self.third}:refs/heads/work")
        with self.assertRaises(SystemExit):
            merge.move_main("work", self.third, judged_by=self.first)
        self.assertEqual(self.branches(), {"main": self.second, "work": self.third})


if __name__ == "__main__":
    unittest.main()
