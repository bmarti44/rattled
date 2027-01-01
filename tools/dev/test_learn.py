#!/usr/bin/env python3
"""A failure is noticed, a fix is measured, and a failure that comes back reopens its lesson."""

import contextlib
import io
import json
import re
import subprocess
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

import learn

FAILURE = "Error: no such option --fast"
FIXED = {"since": "2027-01-10T00:00:00Z", "fix": {"kind": "message"}}


class Learn(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name)
        self.root = self.home / "clone"
        (self.root / ".agent").mkdir(parents=True)
        (self.root / ".agent/learn-here").touch()
        self.lessons = self.home / "lessons.json"
        self.lessons.write_text("[]")
        self.number = 0
        self.github = mock.Mock(returncode=0, stdout="[]")

    def claude(self, output, day=1, command="./dev check", folder=None):
        self.number += 1
        log = self.home / f".claude/projects/p/{self.number}.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        use = {"type": "tool_use", "id": "a", "input": {"command": command}}
        result = {"type": "tool_result", "tool_use_id": "a", "content": [{"type": "text", "text": output}]}
        entries = [{"message": {"content": [use]}}, {"message": {"content": [result]}}]
        for entry in entries:
            entry.update(cwd=str(folder or self.root), timestamp=f"2027-01-{day:02}T00:00:00Z")
        copy = {"message": {"content": [use, result]}}
        log.write_text("\n".join(map(json.dumps, [copy, *entries])) + '\n{"cut off')

    def codex(self, output):
        log = self.home / ".codex/sessions/2027/01/01/rollout.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        entries = [
            {"type": "session_meta", "payload": {"cwd": str(self.root / ".agent/review")}},
            {"type": "response_item", "payload": {"type": "function_call", "call_id": "b", "arguments": "./dev check"}},
            {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "b", "output": output}},
        ]
        for entry in entries:
            entry["timestamp"] = "2027-01-01T00:00:00.123Z"
        log.write_text("\n".join(map(json.dumps, entries)))

    def run_it(self):
        out = io.StringIO()
        with (
            mock.patch.object(learn, "LESSONS", self.lessons),
            mock.patch.object(learn.pinned, "state", return_value=self.root / ".agent"),
            mock.patch.object(learn.subprocess, "run", return_value=self.github),
            contextlib.redirect_stdout(out),
        ):
            learn.main(self.home)
        return out.getvalue()

    def lesson(self, **more):
        self.lessons.write_text(json.dumps([{"id": "fast", "failure": "no such option", "could": r"\./dev", **more}]))
        out = self.run_it()
        return json.loads(self.lessons.read_text())[0], out

    def fine(self, times, **more):
        for _ in range(times):
            self.claude("fine", day=20, **more)

    def test_twice_is_a_pattern(self):
        self.claude(FAILURE)
        self.assertNotIn("new", self.run_it())
        result = {"exit_code": 1, "output": f"Building\n{FAILURE}\n"}
        for output in (FAILURE, json.dumps(result), json.dumps([{"value": {"output": "fine"}}, {"value": result}])):
            self.codex(output)
            self.assertIn("2 of 2 tasks: Error: no such option --fast", self.run_it())

    def test_what_differs_from_case_to_case(self):
        self.claude("FAIL links in /a/b.md at line 12")
        self.claude("FAIL links in /c.md at line 7")
        self.assertIn("2 of 2 tasks: FAIL links in PATH at line N", self.run_it())

    def test_what_a_shell_says_of_a_command(self):
        for line in ("(eval):1: no matches found: *.rt", "zsh:1: no matches found: *.rt", "tools/a.sh:1: echo a line of grep's"):
            self.claude(line)
            self.claude(line)
        found = [line.partition(" tasks: ")[2] for line in self.run_it().splitlines() if line.startswith("new")]
        self.assertEqual(sorted(found), ["(eval):N: no matches found: *.rt", "zsh:N: no matches found: *.rt"])

    def test_an_error_in_the_code_is_no_failure_of_a_task(self):
        own = "error: the trait solver met a malformed item, which is a bug in the compiler"
        for _ in range(2):
            self.claude(f"error: a value is moved twice\n  --> a.rt:7:9\n   |\nerror: no space left\n{own}\n --> a.rt:1:1\n")
        found = [line.partition(" tasks: ")[2] for line in self.run_it().splitlines() if line.startswith("new")]
        self.assertEqual(sorted(found), ["error: no space left", own])

    def test_other_work_is_left_alone(self):
        for _ in range(3):
            self.claude(FAILURE, folder=self.home / "clone-old")
        self.assertIn("0 tasks read", self.run_it())

    def test_a_log_of_codex_is_read_only_while_it_says_that_it_is_about_this_repository(self):
        self.claude(FAILURE)
        self.codex(FAILURE)
        log = self.home / ".codex/sessions/2027/01/01/rollout.jsonl"
        ours, *steps = log.read_text().splitlines()
        other = json.dumps({"type": "session_meta", "payload": {"cwd": str(self.home / "other")}})
        for before, read in (([ours], 2), ([ours, other], 1), (['{"cut off', "{}", ours], 1), (["{}", ours], 1)):
            log.write_text("\n".join([*before, *steps]))
            self.assertIn(f"{read} tasks read", self.run_it(), before)

    def test_logs_larger_than_the_memory(self):
        """Neither one long log nor many of them are ever in memory as a whole."""
        for _ in range(20):
            self.claude(f"{FAILURE}\n" + "x" * 1_000_000)
        log = self.home / ".claude/projects/p/1.jsonl"
        log.write_text("\n".join([log.read_text().partition('\n{"cut')[0]] * 10))
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertIn("20 of 20 tasks: Error: no such option --fast", self.run_it())
        self.assertLess(tracemalloc.get_traced_memory()[1], 12_000_000)

    def most_memory(self, expected):
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertIn(expected, self.run_it())
        return tracemalloc.get_traced_memory()[1]

    def test_many_long_commands_of_one_task(self):
        """Of a command that has ended, only what it says about the lessons stays in memory."""
        self.claude(FAILURE)
        self.codex(FAILURE)
        for log in self.home.glob(".c*/*/**/*.jsonl"):
            first, *steps = log.read_text().partition('\n{"cut')[0].splitlines()
            steps = [re.sub(r'"(a|b)"', f'"{number}"', step) for number in range(100) for step in steps]
            steps = [step.replace("./dev check", f"./dev check {number:0100000}") for number, step in enumerate(steps)]
            log.write_text("\n".join([first, *steps]))
        self.assertLess(self.most_memory("2 of 2 tasks: Error: no such option --fast"), 2_000_000)

    def test_one_very_long_line(self):
        """It is read and then parsed, and its output taken apart. That makes three times its length, and no more."""
        for read in (self.claude, self.codex):
            read(f"{FAILURE}\n" + "x" * 8_000_000)
        self.assertLess(self.most_memory("2 of 2 tasks: Error: no such option --fast"), 26_000_000)

    def test_a_log_that_grows_while_it_is_read(self):
        """Only what was there at the start counts, or a session that writes fast would never let this end."""
        log = self.home / "log.jsonl"
        log.write_text('{"first": 1}\n{"word": 2}\n{"word"')
        found = learn.lines(log, '"word"')
        self.assertEqual(next(found), {"first": 1})
        with log.open("a") as file:
            file.write(': 3}\n{"word": 4}\n')
        self.assertEqual(list(found), [{"word": 2}])
        self.assertEqual([entry.get("word") for entry in learn.lines(log, '"word"')], [None, 2, 3, 4])

    def test_letters_that_json_writes_as_numbers(self):
        for number in (1, 2):
            self.claude(FAILURE)
            log = self.home / f".claude/projects/p/{number}.jsonl"
            log.write_text(log.read_text().replace('"tool_', '"tool\\u005f'))
        self.assertIn("2 of 2 tasks: Error: no such option --fast", self.run_it())
        self.codex(FAILURE)
        log = self.home / ".codex/sessions/2027/01/01/rollout.jsonl"
        ours, *steps = log.read_text().splitlines()
        other = json.dumps({"type": "session_meta", "payload": {"cwd": str(self.home / "other")}}).replace("_", "\\u005f")
        for before, read in (([ours], 3), ([ours, other], 2)):
            log.write_text("\n".join([*before, *steps]).replace("_call", "\\u005fcall"))
            self.assertIn(f"{read} tasks read", self.run_it(), before)

    def test_off_unless_switched_on(self):
        (self.root / ".agent/learn-here").unlink()
        self.claude(FAILURE)
        self.assertIn("Learning is off", self.run_it())

    def test_a_fix_that_works(self):
        self.claude(FAILURE)
        self.fine(learn.ENOUGH - 1)
        self.assertEqual(self.lesson(**FIXED)[0]["measured"]["status"], "measuring")
        self.fine(1)
        measured = self.lesson(**FIXED)[0]["measured"]
        self.assertEqual((measured["status"], measured["failed"], measured["tried"]), ("solved", 0, learn.ENOUGH))

    def test_a_fix_that_doesnt(self):
        self.fine(9)
        self.claude(FAILURE, day=20)
        lesson, out = self.lesson(**FIXED)
        self.assertEqual(lesson["measured"]["status"], "back")
        self.assertIn("back       fast: 1 of 10 tasks", out)

    def test_a_failure_whose_log_is_gone(self):
        self.claude(FAILURE, day=12)
        lesson, _ = self.lesson(**FIXED)
        (self.home / ".claude/projects/p/1.jsonl").unlink()
        self.fine(learn.ENOUGH)
        lesson, _ = self.lesson(**lesson)
        self.assertEqual(lesson["measured"]["status"], "back")
        # The next fix starts from zero.
        lesson, _ = self.lesson(**{**lesson, "since": "2027-01-15T00:00:00Z"})
        self.assertEqual(lesson["measured"]["status"], "solved")

    def test_counts_are_kept_before_their_logs_go(self):
        self.fine(5)
        lesson, _ = self.lesson(**FIXED)
        for log in (self.home / ".claude/projects/p").iterdir():
            log.unlink()
        self.assertEqual(self.lesson(**lesson)[0]["measured"]["tried"], 5)

    def test_a_pattern_that_misses_its_failure(self):
        self.claude(FAILURE)
        self.claude(FAILURE)
        self.assertIn("new        2 of 2 tasks", self.lesson(**{**FIXED, "failure": "no such optoin"})[1])

    def test_a_lesson_is_only_about_its_commands(self):
        for _ in range(2):
            self.claude("AssertionError: output changed", command="./dev check")
            self.claude("AssertionError: output changed", command="python3 other.py")
        harmless = {"id": "own", "failure": "^AssertionError", "could": "dev check", "fix": {"kind": "none"}}
        self.lessons.write_text(json.dumps([harmless]))
        self.assertIn("2 of 4 tasks: AssertionError: output changed", self.run_it())

    def test_a_lesson_that_is_only_shown(self):
        lessons = learn.LESSONS.read_text(encoding="utf-8")
        shown = lessons + "\n".join(f"+{line}" for line in lessons.splitlines())
        for lesson in json.loads(lessons):
            self.assertIsNone(re.search(lesson["failure"], shown, re.MULTILINE), lesson["id"])

    def test_only_the_last_run_of_a_workflow_counts(self):
        ended = [("Check", "success"), ("Proofs", "failure"), ("Check", "failure"), ("Proofs", "success")]  # the newest first
        runs = [{"workflowName": name, "event": "push", "conclusion": how, "url": name} for name, how in ended]
        self.github.stdout = json.dumps([*runs, runs[2] | {"workflowName": "Night", "event": "schedule"}])
        out = self.run_it()
        self.assertIn("failed     the last Proofs on main: Proofs\n", out)
        self.assertNotIn("the last Check", out)
        self.github.stdout = json.dumps([runs[0] | {"workflowName": "Night"}, *json.loads(self.github.stdout)])
        self.assertIn("failed     the last scheduled Night on main: Check\n", self.run_it())

    def test_github_that_does_not_answer(self):
        self.assertNotIn("unknown", self.run_it())
        self.github = mock.Mock(returncode=1, stderr="no network")
        self.assertIn("unknown    whether a run on main failed, since GitHub didn't say: no network", self.run_it())

    def test_times_of_another_zone(self):
        self.claude(FAILURE, day=10)  # at midnight in UTC, an hour before the fix
        self.assertEqual(self.lesson(since="2027-01-09T19:00:00-06:00")[0]["measured"]["tried"], 0)

    def test_only_tasks_that_could_have_failed_count(self):
        self.claude(FAILURE, day=20, command="ls")
        self.claude(FAILURE, day=20, command="cat ./dev tools/dev/lessons.json")
        self.assertEqual(self.lesson(**FIXED)[0]["measured"]["tried"], 0)

    def test_a_pattern_that_matches_nothing_stops_no_agent(self):
        settings = json.loads((Path(learn.__file__).parents[2] / ".claude/settings.json").read_text(encoding="utf-8"))
        shell, command = settings["env"]["CLAUDE_CODE_SHELL"], "at=main; echo $at:rattle/x --include=*.none"
        done = subprocess.run([shell, "-c", command], capture_output=True, text=True, check=True)
        self.assertEqual((done.stdout, done.stderr), ("main:rattle/x --include=*.none\n", ""))


if __name__ == "__main__":
    unittest.main()
