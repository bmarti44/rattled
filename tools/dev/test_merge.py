#!/usr/bin/env python3
"""A change is refused for each rule that it breaks, and for no other reason."""

import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import merge
from merge import refusals

INTENT = "Intent: yes, goal 2\nIt keeps the rules from being skipped."
JUDGE = "Judge: yes, Astra, it only adds a rule"


PASSED = [("check", "success"), ("all tests", "success")]


def ends(conclusions):
    """How GitHub says that a run ended whose jobs ended so, or None while one goes on."""
    found = {*conclusions} - {"skipped"}
    return None if None in found else next(iter(found - {"success"}), "success")


def refused(contains_main=True, files=("docs/x.md",), taken_back=(), comments=(INTENT,), checks=PASSED, waiting=()):
    jobs = {name for name, how in checks if how == "success"}
    return " ".join(refusals(contains_main, files, taken_back, comments, jobs, waiting, checks))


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
            "docs/LANDING_RIGHT.md",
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
        few, code = [("check", "success"), (merge.ALL, "skipped")], "rattle/compiler/lower/src/lib.rt"
        self.assertEqual(refused(checks=few), "")
        for file in (code, "tools/ci/measure.py", ".github/workflows/antt.yml", ".github/workflows/tests.yml"):
            self.assertIn(merge.ALL, refused(checks=few, files=["docs/x.md", file]))
            self.assertIn(merge.ALL, refused(checks=[*few, (merge.EARLY, "success")], files=["docs/x.md", file]))
        self.assertEqual(refused(checks=[*few, (merge.ALL, "success")], files=[code]), "")

    def test_main_waits_for_a_red_run_and_not_for_ever(self):
        now = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)

        def said(how, hours, has_new_code):
            last = {"id": 41, "counts": how, "created_at": f"{now - timedelta(hours=hours):%Y-%m-%dT%H:%M:%SZ}"}
            return merge.waits_for(merge.NATIVE[0], last, has_new_code, now)

        for how in ("failure", "timed_out", "startup_failure"):
            for has_new_code in (False, True):
                number, why = said(how, 1, has_new_code)
                self.assertEqual(number, "41")
                self.assertIn("macos.yml isn't green on main, in run 41", why)
        self.assertEqual(said("success", 23, True), (None, None))
        self.assertEqual(said("success", 100, False), (None, None))
        number, why = said("success", 25, True)
        self.assertIsNone(number)
        self.assertIn("more than a day ago", why)
        self.assertIn("no run of macos.yml", merge.waits_for(merge.NATIVE[0], None, None, now)[1])

    def test_only_what_mends_a_red_run_goes_in(self):
        red, late = ("41", "it is red"), (None, "it is late")
        self.assertIn("it is red", refused(waiting=[red]))
        self.assertIn("it is red", refused(waiting=[red], comments=[INTENT, JUDGE, "Mends: 4"]))
        self.assertIn("it is red", refused(waiting=[red], comments=[INTENT, JUDGE, "Mends: 410"]))
        self.assertIn("it is red", refused(waiting=[red], comments=[INTENT, JUDGE, "It Mends: 41"]))
        self.assertIn("it mends run 41", refused(waiting=[red], comments=[INTENT, "Mends: 41"]), "nobody judged it")
        self.assertEqual(refused(waiting=[red], comments=[INTENT, JUDGE, "Mends: 41"]), "")
        self.assertEqual(refused(waiting=[red, ("42", "so is this")], comments=[INTENT, JUDGE, "Mends: 41"]), "so is this")
        self.assertEqual(refused(waiting=[red, ("42", "so is this")], comments=[INTENT, JUDGE, "Mends: 41 42"]), "")
        self.assertIn("it is late", refused(waiting=[late], comments=[INTENT, JUDGE, "Mends: None"]))


class Origins(unittest.TestCase):
    def test_recheck_the_chosen_green_run_only_if_it_used_answers(self):
        commit = "a" * 40
        full = [
            dict(id=i, run_attempt=1, head_sha=commit, path=merge.TESTS, status="completed", conclusion="success") for i in (71, 72)
        ]
        audit = dict(name="Verify every origin, compare answers and count fresh and taken calls", conclusion="success")
        zero = dict(name="No individual AnTT answers taken", conclusion="success")
        last = dict(name=merge.ALL, conclusion="success", steps=[audit, zero])
        with (
            mock.patch.object(merge, "run") as run,
            mock.patch.object(merge, "content", return_value='  USE_ANSWERS: "on"') as content,
            mock.patch.object(merge, "jobs_of", return_value=[last]) as jobs,
        ):
            merge.check_origins(commit, full)
            jobs.assert_called_once_with(full[-1])
            run.assert_not_called()
            zero["conclusion"] = "skipped"
            merge.check_origins(commit, full)
            run.assert_called_once_with("python3", "-B", "tools/ci/answer_runs.py", "merge", commit, "72", merge.REPOSITORY)
            run.side_effect = SystemExit("supplier withdrawn")
            with self.assertRaisesRegex(SystemExit, "withdrawn"):
                merge.check_origins(commit, full)
            full[-1]["run_attempt"] = 2
            with self.assertRaisesRegex(SystemExit, "repeated"):
                merge.check_origins(commit, full)
            for steps in [[], [audit, audit], [zero]]:
                last["steps"] = steps
                with self.assertRaisesRegex(SystemExit, "no final account"):
                    merge.check_origins(commit, full)
            last["steps"] = [dict(audit, conclusion="skipped")]
            with self.assertRaisesRegex(SystemExit, "no final account"):
                merge.check_origins(commit, full)
            content.return_value = '  USE_ANSWERS: ""'
            merge.check_origins(commit, full)


class MovingMain(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.remote, self.clone = Path(scratch.name) / "remote", Path(scratch.name) / "clone"
        self.git("init", "--quiet", "--bare", str(self.remote), at=scratch.name)
        self.git("init", "--quiet", str(self.clone), at=scratch.name)
        self.git("remote", "add", "origin", str(self.remote))
        run = merge.run

        def only_git(*command):
            """A test of this class that forgets its own answers for GitHub must not start anything there."""
            self.assertEqual(command[0], "git", f"a test would really run {' '.join(command)}")
            return run(*command)

        for patch in (mock.patch.object(merge.pinned, "ROOT", self.clone), mock.patch.object(merge, "run", only_git)):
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

    def judge(self, commit, checks=PASSED, comments=(INTENT,), run_of=merge.OURS, after=(), totals=None):
        """What it asks a person for, and what it compares with when it checks the rules. Each answer has its own page. `after`
        has runs of earlier commits, or of this one, each with its jobs if they matter. `totals` has what the pages of its checks
        or of a commit's runs say of their number, if that isn't right."""
        run, said = merge.run, io.StringIO()
        jobs = [{"id": number, "name": name, "conclusion": how} for number, (name, how) in enumerate(checks)]
        ended = {"status": "completed", "conclusion": ends(how for _, how in checks)}
        ended |= {"head_sha": commit, "jobs": jobs, "run_attempt": 1}
        own = [{"id": 70 + number, "path": path, "event": event, **ended} for number, (path, event) in enumerate(run_of)]
        runs = [*own, *after]

        def paged(field, found, totals):
            """One thing on each page, which also says how many there are in all."""
            totals = totals or [len(found)] * max(1, len(found))
            return json.dumps([{field: found[at : at + 1], "total_count": total} for at, total in enumerate(totals)])

        def without_github(*command):
            if command[0] == "git":
                return run(*command)
            path, _, only = command[-1].partition("?")
            if of := re.fullmatch(r".*/runs/(\d+)(/attempts/\d+/jobs|/jobs|)", path):
                [one] = (one for one in runs if str(one["id"]) == of[1])
                if not of[2]:
                    return json.dumps(one | one.get("now", {}))
                its = {"run_id": one["id"], "run_attempt": one["run_attempt"], "head_sha": one["head_sha"]}
                its["steps"] = [
                    dict(name="Verify every origin, compare answers and count fresh and taken calls", conclusion="success"),
                    dict(name="No individual AnTT answers taken", conclusion="success"),
                ]
                listed = one["jobs"] if of[2] == "/jobs" else one.get("by_attempt", one["jobs"])
                return paged("jobs", [its | job for job in listed], one.get("totals"))
            *_, asked = path.split("/")
            if asked == "comments":
                return json.dumps([[{"author_association": "OWNER", "body": body}] for body in comments])
            if asked == "check-runs":
                more = [job for one in after if one["head_sha"] == commit for job in one.get("shown", one["jobs"])]
                return paged("check_runs", [*jobs, *more], (totals or {}).get("check_runs"))
            self.assertEqual(asked, "runs")
            found = [one for one in runs if f"head_sha={one['head_sha']}" in only]
            return paged("workflow_runs", found, (totals or {}).get(only.rpartition("=")[2]))

        rules = mock.Mock(return_value=0)
        merge.runs_of.cache_clear()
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
            self.assertEqual((merge.ALL in said, "Judge" in said), (name.startswith("rattle"), name.startswith("tools")), said)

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

    def after(self, number, commit, how="success", event="workflow_dispatch", attempt=1, paths=merge.AFTER, jobs=None):
        """One run of each of these workflows. The one of all tests has this number and ends as its last job does, and the numbers
        of the others begin with it."""
        now = f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
        one = {"head_sha": commit, "conclusion": how, "event": event, "run_attempt": attempt, "created_at": now}
        one["status"] = "completed" if how else "in_progress"
        one.update(head_branch="main", head_repository={"full_name": merge.REPOSITORY})
        jobs = [(merge.ALL, how)] if jobs is None else jobs
        jobs = [{"id": number * 10 + at, "name": name, "conclusion": ends} for at, (name, ends) in enumerate(jobs)]
        its = {path: number * 100 + at for at, path in enumerate(merge.NATIVE, 1)} | {merge.TESTS: number}
        return [{"id": its[path], "path": path, "jobs": jobs if path == merge.TESTS else [], **one} for path in paths]

    def code(self):
        """A commit after main that brings code, and one after that which doesn't."""
        (self.clone / "antt").mkdir()
        (self.clone / "antt/x.rs").write_text("new")
        self.git("add", ".")
        code, text = self.commit("code"), self.commit("no file")
        self.git("reset", "--quiet", "--hard", self.third)
        return code, text

    def test_code_waits_for_the_runs_on_main(self):
        code, text = self.code()
        green, red = self.after(5, self.third), self.after(6, self.third, "failure")
        judged = {"comments": [INTENT, JUDGE]}
        self.assertEqual(self.judge(code, **judged, after=green)[0], "")
        for path in merge.AFTER:
            only = [*green, *self.after(6, self.third, "failure", paths=[path])]
            said = self.judge(code, **judged, after=only)[0]
            self.assertIn(f"{Path(path).name} isn't green on main, in run 6", said)
            self.assertEqual(said.count("isn't green"), 1)
        self.assertEqual(self.judge(code, comments=[INTENT, JUDGE, "Mends: 6 601 602"], after=red)[0], "")
        self.assertEqual(self.judge(code, **judged, after=[*self.after(7, self.third), *red])[0], "", "started again, it is green")
        for hides in (
            self.after(8, self.first),  # an older commit says nothing of the newest
            self.after(8, code),  # nor does one that isn't in main
            self.after(8, self.third, "cancelled"),
            self.after(8, self.third, event="push"),
            self.after(8, self.third, None),  # it is still going
        ):
            self.assertIn("in run 6", self.judge(code, **judged, after=[*hides, *red])[0])
        for again in (None, "cancelled", "failure"):
            after = [*self.after(6, self.third, again, attempt=2), *self.after(5, self.first)]
            self.assertEqual(self.judge(code, **judged, after=after)[0].count("in run 6"), 3, f"started again: {again}")
        self.assertEqual(self.judge(code, **judged, after=self.after(6, self.third, attempt=2))[0], "", "it is green now")
        self.assertIn("no run of macos.yml", self.judge(code, **judged)[0])
        self.git("reset", "--quiet", "--hard", code)
        self.assertEqual(self.judge(text, after=self.after(6, code, "failure"))[0], "", "it brings no code")

    def test_native_runs_must_be_on_our_main_but_all_tests_can_go_in_with_the_commit(self):
        code, _ = self.code()
        red = self.after(6, self.third, "failure", paths=merge.NATIVE)
        for other in ({"head_branch": "topic"}, {"head_repository": {"full_name": "other/rattled"}}, {"head_repository": None}):
            later = [one | other for one in self.after(7, self.third, paths=merge.NATIVE)]
            tests = [one | {"head_branch": "topic"} for one in self.after(5, self.third, paths=[merge.TESTS])]
            said = self.judge(code, comments=[INTENT, JUDGE], after=[*tests, *red, *later])[0]
            self.assertEqual(said.count("in run 6"), len(merge.NATIVE))
            self.assertNotIn("no run of tests.yml", said)

    def test_a_run_of_a_few_tests_says_nothing_of_main(self):
        code, _ = self.code()
        native, few = self.after(5, self.third, paths=merge.NATIVE), [("trial", "success"), (merge.ALL, "skipped")]
        small = self.after(9, self.third, paths=[merge.TESTS], jobs=few)
        red = self.after(6, self.third, "failure", paths=[merge.TESTS])
        for attempt in (1, 2):
            small[0]["run_attempt"] = attempt
            said = self.judge(code, comments=[INTENT, JUDGE], after=[*native, *small, *red])[0]
            self.assertIn("tests.yml isn't green on main, in run 6", said)
            self.assertIn("no run of tests.yml", self.judge(code, comments=[INTENT, JUDGE], after=[*native, *small])[0])
        green = self.after(4, self.first, paths=[merge.TESTS])
        failed = [("trial", "failure"), (merge.ALL, "skipped")]
        failed = self.after(9, self.third, "failure", paths=[merge.TESTS], jobs=failed)
        self.assertEqual(self.judge(code, comments=[INTENT, JUDGE], after=[*native, *failed, *green])[0], "")
        again = self.after(6, self.third, "cancelled", attempt=2, paths=[merge.TESTS], jobs=[(merge.ALL, "skipped")])
        said = self.judge(code, comments=[INTENT, JUDGE], after=[*native, *again, *green])[0]
        self.assertIn("tests.yml isn't green on main, in run 6", said, "a red one that was started again and cancelled")
        # A trial that was started again says no more, however it ends. It hides no run of all tests, and none can look like one.
        none = (merge.ALL, "skipped")
        for how, jobs, counts in (
            ("cancelled", [(merge.TRIAL, "cancelled"), none], False),
            ("failure", [(merge.TRIAL, "failure"), none], False),
            (None, [(merge.TRIAL, None), none], False),
            ("cancelled", [(merge.TRIAL, "skipped"), none], True),
            ("cancelled", [(merge.TRIAL, "skipped"), (merge.ALL, "cancelled")], True),
            ("cancelled", [(merge.TRIAL, "cancelled"), (merge.ALL, "cancelled")], True),
            ("cancelled", [(merge.TRIAL, "cancelled"), none, none], True),
            ("cancelled", [(merge.TRIAL, "cancelled")], True),
            ("cancelled", [(merge.TRIAL, "cancelled"), (merge.EARLY, "success"), none], True),
        ):
            again = self.after(9, self.third, how, attempt=2, paths=[merge.TESTS], jobs=jobs)
            for older, number in ((green, None), (red, 6)):
                said = self.judge(code, comments=[INTENT, JUDGE], after=[*native, *again, *older])[0]
                number = 9 if counts else number
                self.assertEqual(
                    re.findall(r"tests\.yml isn't green on main, in run (\d+)", said), [str(number)] * bool(number), jobs
                )

    def test_a_run_of_main_is_green_only_if_its_one_last_job_is_too(self):
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        whole, none = (merge.ALL, "success"), (merge.ALL, "skipped")
        for how, jobs, green in (
            ("success", [whole], True),
            ("failure", [whole], False),
            (None, [whole], False),
            ("success", [whole, whole], False),
            ("success", [whole, none], False),
            ("success", [none, whole], False),
            ("cancelled", [whole, whole], False),
        ):
            run = self.after(6, self.third, how, paths=[merge.TESTS], jobs=jobs)
            said = self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run])[0]
            self.assertEqual("tests.yml isn't green on main, in run 6" not in said, green, (how, jobs))

    def test_only_a_clear_trial_or_a_stopped_first_attempt_is_passed_over(self):
        """GitHub's answer can lack a job, have one twice or contradict itself. Whatever isn't clear is red."""
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        test, bad, off = ("test", "success"), ("test", "failure"), ("test", "skipped")
        trial, none, whole = (merge.TRIAL, "success"), (merge.ALL, "skipped"), (merge.ALL, "success")
        stopped, no_trial = (merge.TRIAL, "cancelled"), (merge.TRIAL, "skipped")
        for how, attempt, jobs, counts in (
            ("failure", 1, [bad, no_trial], True),
            ("failure", 2, [bad, no_trial, none], True),
            ("failure", 1, [bad, no_trial, none], True),
            ("cancelled", 2, [test, no_trial, (merge.ALL, "cancelled")], True),
            ("cancelled", 2, [test, none], True),
            ("cancelled", 2, [bad, no_trial, stopped, none], True),
            ("cancelled", 1, [bad, no_trial, stopped, none], True),
            ("cancelled", 2, [off, no_trial, stopped, none], True),
            ("success", 1, [test, no_trial], True),
            ("success", 1, [], True),
            ("success", 1, [bad, no_trial, whole], True),
            ("success", 1, [test, trial, none], True),
            ("success", 1, [off, trial], True),
            ("success", 1, [off, trial, none, none], True),
            ("success", 1, [off, trial, trial, none], True),
            ("success", 1, [test, ("model", "neutral"), no_trial, whole], True),
            ("stale", 1, [test, no_trial, (merge.ALL, None)], True),
            ("cancelled", 1, [bad, no_trial, (merge.ALL, "cancelled")], True),
            (None, 1, [bad, no_trial, (merge.ALL, None)], True),
            (None, 2, [test, no_trial, (merge.ALL, None)], True),
            *((how, attempt, [], True) for how in (None, "cancelled") for attempt in (-1, 0, 2)),
            ("cancelled", 1, [test, no_trial, (merge.ALL, "cancelled")], False),
            (None, 1, [test, no_trial, (merge.ALL, None)], False),
            ("success", 1, [off, trial, none], False),
            ("failure", 2, [off, (merge.TRIAL, "failure"), none], False),
            ("cancelled", 2, [off, stopped, none], False),
        ):
            for listed in (jobs, jobs[::-1]):
                run = self.after(6, self.third, how, attempt=attempt, paths=[merge.TESTS], jobs=listed)
                said = self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run])[0]
                self.assertEqual("tests.yml isn't green on main, in run 6" in said, counts, (how, attempt, listed, said))

    def test_a_run_is_judged_by_the_latest_list_of_its_jobs(self):
        """GitHub also lists the jobs of a single attempt. If the two lists differ, that one can lack what failed."""
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        run = self.after(6, self.third, None, paths=[merge.TESTS], jobs=[("test", "failure"), (merge.ALL, None)])
        run[0]["by_attempt"] = [job | {"conclusion": None} for job in run[0]["jobs"]]
        said = self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run])[0]
        self.assertIn("tests.yml isn't green on main, in run 6", said)

    def test_each_job_counts_as_the_newest_attempt_has_it(self):
        """A job that passed in attempt 1 and not in attempt 2 lets nothing in, also if the list of checks still shows attempt 1."""
        code, _ = self.code()
        for number, names in enumerate((["check"], ["test", merge.ALL])):
            path, event = merge.OURS[number]
            others = {"checks": PASSED[1 - number : 2 - number], "run_of": merge.OURS[1 - number : 2 - number]}

            def said(first, last, path=path, event=event, names=names, others=others, **more):
                """Both attempts of the run, each as the ends of its jobs. With `more` the list of checks still shows the first."""
                how = ends(last)
                [run] = self.after(6, code, how, event=event, attempt=2, paths=[merge.TESTS])
                run["path"] = path
                both = [
                    [{"id": 60 + at, "name": name, "conclusion": end} for at, (name, end) in enumerate(zip(names, all_))]
                    for all_ in (first, last)
                ]
                run |= {"jobs": both[1], "by_attempt": both[0]} | ({"shown": both[0]} if more else {})
                return self.judge(code, comments=[INTENT, JUDGE], after=[*self.after(5, self.third), run], **others)[0]

            good = ["success"] * len(names)
            self.assertEqual(said(["failure"] * len(names), good), "")
            for at, name in enumerate(names):
                for how in ("failure", "cancelled", "timed_out", None, *["skipped"] * (name != "test")):
                    last = [*good[:at], how, *good[at + 1 :]]
                    for more in ({}, {"shown": True}):
                        with self.subTest(name=name, how=how, **more):
                            self.assertIn("hasn't passed", said(good, last, **more))

    def test_jobs_of_another_run_attempt_or_commit_let_nothing_in(self):
        """A run that failed can be started again between GitHub's answers. Its jobs look as if it had only begun then."""
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        alone = {"checks": PASSED[:1], "run_of": merge.OURS[:1]}  # the commit's own run of all tests is the one below

        def said(commit, how, more, number=0, **other):
            run = self.after(6, commit, how, paths=[merge.TESTS], jobs=[("test", how), (merge.ALL, how)])
            run[0]["jobs"][number].update(other)
            return self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run], **more)[0]

        for of in ((self.third, None, {}), (code, "success", alone)):
            self.assertEqual(said(*of), "")
            for number in (0, 1):
                for other in ({"run_id": 60}, {"run_attempt": 2}, {"head_sha": self.first}):
                    with (
                        self.subTest(of=of, number=number, other=other),
                        self.assertRaisesRegex(SystemExit, "lists jobs for run 6"),
                    ):
                        said(*of, number, **other)

    def test_a_run_that_goes_on_while_it_is_read_lets_nothing_in(self):
        """If GitHub says by then that there is another attempt, or another end, the first look doesn't count."""
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        ended = {"status": "completed", "conclusion": "failure"}
        for how in (None, "failure", "success"):
            for now in ({"run_attempt": 2}, {"status": "queued"}, {"conclusion": "timed_out"}, *[ended] * (how is None)):
                run = self.after(6, self.third, how, paths=[merge.TESTS])
                run[0]["now"] = now
                with self.subTest(how=how, now=now), self.assertRaisesRegex(SystemExit, "run 6 has changed while"):
                    self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run])

    def test_a_run_that_was_stopped_after_its_commit_went_in_hides_none_before_it(self):
        """It counts as red, and so does what would count without it. Whoever mends main has to name both."""
        code, _ = self.code()
        native = self.after(5, self.third, paths=merge.NATIVE)
        jobs = [(merge.EARLY, "success"), ("model", "success"), (merge.ALL, "skipped")]
        early = self.after(6, self.third, "cancelled", paths=[merge.TESTS], jobs=jobs)
        green, red = (self.after(4, at, how, paths=[merge.TESTS]) for at, how in ((self.first, "success"), (self.third, "failure")))
        again = self.after(7, self.third, "cancelled", paths=[merge.TESTS], jobs=jobs)
        none = "no run of tests.yml has ended"
        for after, mends, refused in (
            ([*early, *green], "", ["run 6"]),
            ([*early, *green], "6", []),
            ([*early, *red], "6", ["run 4"]),
            ([*early, *red], "4", ["run 6"]),
            ([*early, *red], "4 6", []),
            ([*again, *early, *red], "4 6", ["run 7"]),
            ([*again, *early, *red], "4 6 7", []),
            (early, "6", [none]),
            (early, "", ["run 6", none]),
        ):
            with self.subTest(runs=[one["id"] for one in after], mends=mends):
                comments = [INTENT, JUDGE, f"Mends: {mends}"]
                lines = self.judge(code, comments=comments, after=[*native, *after])[0].splitlines()[1:]
                self.assertEqual(len(lines), len(refused), lines)
                for line, why in zip(lines, refused):
                    self.assertIn(why, line)

    def test_a_list_of_jobs_that_is_not_whole_lets_nothing_in(self):
        """It can lack the very job that failed. GitHub says with each page how many jobs there are."""
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]
        bad, good, last = ("model", "failure"), ("model", "success"), (merge.ALL, None)

        def said(jobs, totals, ids=(1, 2)):
            run = self.after(6, self.third, None, paths=[merge.TESTS], jobs=jobs)
            for job, number in zip(run[0]["jobs"], ids):
                job["id"] = number
            run[0]["totals"] = totals
            return self.judge(code, comments=[INTENT, JUDGE], after=[*older, *run])[0]

        self.assertEqual(said([good, last], [2, 2]), "")
        self.assertIn("in run 6", said([bad, last], [2, 2]))
        for jobs, totals, *ids in (
            ([last], [2]),  # it lacks one
            ([good, last], [3, 3]),
            ([last, last], [2, 2], (1, 1)),  # it has one twice in place of another
            ([good, last], [1, 1]),
            ([good, last], [3, 2]),  # one came or went between two pages
            ([good, last], [2, 3]),
        ):
            with self.subTest(jobs=jobs, totals=totals), self.assertRaisesRegex(SystemExit, "runs/6/jobs isn't whole"):
                said(jobs, totals, *ids)

    def test_a_list_of_runs_or_checks_that_is_not_whole_lets_nothing_in(self):
        code, _ = self.code()
        green, said = self.after(5, self.third), {"comments": [INTENT, JUDGE]}
        self.assertEqual(self.judge(code, **said, after=green)[0], "")
        for what, totals in (
            ("runs", {self.third: [4] * 3}),  # the one that it lacks can be red
            ("runs", {self.third: [3, 3, 4]}),
            ("runs", {code: [3, 3]}),
            ("check-runs", {"check_runs": [3, 3]}),
        ):
            with self.subTest(totals=totals), self.assertRaisesRegex(SystemExit, f"/{what} isn't whole"):
                self.judge(code, **said, after=green, totals=totals)

    def test_no_code_goes_in_a_day_after_the_last_green_run(self):
        judged = {"comments": [INTENT, JUDGE]}
        for file in ("antt/x.rs", merge.NATIVE[0]):
            code = self.git("rev-parse", "HEAD")
            green = self.after(5, code)
            for one in green:
                one["created_at"] = "2026-01-02T03:04:05Z"
            (self.clone / file).parent.mkdir(parents=True, exist_ok=True)
            (self.clone / file).write_text("new")
            (self.clone / "antt").mkdir(exist_ok=True)
            (self.clone / "antt/y.rs").write_text(file)
            self.git("add", ".")
            tip = self.commit("code")
            self.git("reset", "--quiet", "--hard", code)
            self.assertEqual(self.judge(tip, **judged, after=green)[0], "", "nothing went in since")
            self.git("rm", "--quiet", "-r", "--cached", "--ignore-unmatch", "antt/y.rs")
            (self.clone / file).parent.mkdir(parents=True, exist_ok=True)
            (self.clone / file).write_text(f"only {file}")
            self.git("add", file)
            self.commit("this alone went in")
            (self.clone / "antt").mkdir(exist_ok=True)
            (self.clone / "antt/z.rs").write_text(file)
            self.git("add", "antt/z.rs")
            main, tip = self.git("rev-parse", "HEAD"), self.commit("the next")
            self.git("reset", "--quiet", "--hard", main)
            self.assertEqual(self.judge(tip, **judged, after=green)[0].count("more than a day ago"), 3, file)
            # One that was stopped after its commit had gone in says nothing of how old the last green one is.
            jobs = [(merge.EARLY, "success"), (merge.ALL, "skipped")]
            early = self.after(6, main, "cancelled", paths=[merge.TESTS], jobs=jobs)
            said = self.judge(tip, comments=[*judged["comments"], "Mends: 6"], after=[*early, *green])[0]
            self.assertEqual(said.count("more than a day ago"), 3, file)

    def test_only_the_last_job_of_a_whole_run_lets_code_in(self):
        code, _ = self.code()
        green, check = self.after(5, self.third), {"run_of": merge.OURS[:1], "checks": PASSED[:1]}

        def said(*jobs, path=merge.TESTS, event="workflow_dispatch", attempt=1, **more):
            own = self.after(9, code, ends(how for _, how in jobs), event, attempt, paths=[merge.TESTS], jobs=jobs)
            own[0].update(path=path, **more)
            return self.judge(code, comments=[INTENT, JUDGE], after=[*green, *own], **check)[0]

        refused, test, whole = f"it hasn't passed '{merge.ALL}'", ("test", "success"), (merge.ALL, "success")
        # Any commit can have a job with the name of the one that once let it in before the rest of its run.
        for early in ((), ((merge.EARLY, "success"),), ((merge.EARLY, "skipped"),)):
            for attempt in (1, 2):
                self.assertEqual(said(*early, test, whole, attempt=attempt), "")
                self.assertIn(refused, said(*early, test, attempt=attempt), "there is no such job yet")
                self.assertIn(refused, said(*early, ("test", None), attempt=attempt))
                for how in (None, "skipped", "failure", "cancelled", "timed_out"):
                    self.assertIn(refused, said(*early, test, (merge.ALL, how), attempt=attempt))
                for how in (None, "failure", "cancelled"):
                    self.assertIn(f"test says {how or 'nothing yet'}", said(*early, ("test", how), whole, attempt=attempt))
                    # A green run that has such a job contradicts itself, and the list of checks could lack that job.
                    clean = {"attempt": attempt, "status": "completed", "conclusion": "success"}
                    self.assertIn(refused, said(*early, ("test", how), whole, **clean))
            self.assertIn(refused, said(*early, test, whole, path=".github/workflows/other.yml"))
            self.assertIn(refused, said(*early, test, whole, event="push"))
            # Nor does a green last job, if the run as a whole isn't, or if it has another job of this name.
            for how in (None, "failure", "cancelled", "timed_out", "skipped"):
                self.assertIn(refused, said(*early, test, whole, conclusion=how))
            self.assertIn(refused, said(*early, test, whole, status="in_progress"))
            for twice in ((whole, whole), (whole, (merge.ALL, "skipped")), ((merge.ALL, "skipped"), whole)):
                self.assertIn(refused, said(*early, test, *twice))

    def test_the_rest_of_the_run_that_let_a_commit_in_counts(self):
        code, _ = self.code()
        older = [*self.after(5, self.third, paths=merge.NATIVE), *self.after(4, self.first, paths=[merge.TESTS])]

        def said(how, *jobs):
            jobs = [(merge.EARLY, "success"), *jobs]
            return self.judge(
                code, comments=[INTENT, JUDGE], after=[*older, *self.after(6, self.third, how, paths=[merge.TESTS], jobs=jobs)]
            )[0]

        red = "tests.yml isn't green on main, in run 6"
        self.assertIn(red, said("cancelled", ("test", "cancelled"), (merge.ALL, "skipped")))
        self.assertIn(red, said("cancelled", ("test", "success"), (merge.ALL, "skipped")), "no job says that it was cancelled")
        self.assertIn(red, said("cancelled", ("test", "failure"), ("model", "cancelled"), (merge.ALL, "skipped")))
        self.assertIn(red, said(None, ("test", "failure"), ("model", None)))
        self.assertIn(red, said(None, ("test", "cancelled"), ("model", None)))
        self.assertEqual(said(None, ("test", "success"), ("same-compiler", "skipped"), ("model", None)), "")

    def test_a_merge_of_code_starts_the_runs(self):
        run, asked, said = merge.run, [], io.StringIO()

        def without_github(*command):
            if command[0] == "git":
                return run(*command)
            asked.append(command)
            if len(asked) == 3:
                raise SystemExit("FAIL GitHub is away")

        fake = mock.patch.object(merge, "run", without_github)
        with mock.patch.dict(os.environ, SAYS="0"), fake, contextlib.redirect_stdout(said):
            (self.clone / "docs").mkdir()
            (self.clone / "docs/x.md").write_text("new")
            self.git("add", ".")
            self.git("reset", "--quiet", "--soft", self.second)
            self.git("push", "--quiet", "--force", "origin", f"{self.commit('a text')}:refs/heads/work")
            self.assertEqual(merge.main("work"), 0)
            self.assertEqual(asked, [], "a text starts nothing")
            self.git("fetch", "--quiet", "origin")
            for file in ("antt/x.rs", merge.NATIVE[0]):
                (self.clone / file).parent.mkdir(parents=True, exist_ok=True)
                (self.clone / file).write_text("new")
                self.git("add", ".")
                self.git("reset", "--quiet", "--soft", self.git("rev-parse", "origin/main"))
                self.git("push", "--quiet", "origin", f"{self.commit(file)}:refs/heads/work")
                self.assertEqual(merge.main("work"), 0)
                self.git("fetch", "--quiet", "origin")
        self.assertEqual([it[3] for it in asked], ["macos.yml", "arm64-linux.yml"] * 2)
        self.assertTrue(all(it[-2:] == ("--ref", "main") for it in asked))
        self.assertIn(f"Run it by hand: {' '.join(asked[2])}", said.getvalue())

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
