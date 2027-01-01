"""Finds what goes wrong for agents here again and again, and whether a fix of it worked.

It reads the logs that Claude Code and Codex keep on this machine, only of work in this repository,
and only if the file `.agent/learn-here` is there. It prints what it finds. `lessons.json` gets no
text of theirs. An agent writes there:

    failure   a pattern for the output that shows it
    could     a pattern for the command after which it can happen
    fix       what was done, and its kind: tool (it can't happen any more), message (the error says
              what to do), advice (a line in a guide), or none (it is harmless)
    since     when the fix went in, as `git log --format=%cI` prints it
    test      what fails without the fix

This script adds `measured`: how many tasks have had the failure since the fix, of those that could
have. By that a lesson is `open` with no fix, `measuring` while too few tasks have tried it, `solved`,
or `back`. A solved one stays here, so it is back as soon as the failure is. Then it needs a stronger
kind of fix, with its own `since`, and advice that didn't help is deleted.
"""

import contextlib
import json
import os
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

import pinned

LESSONS = Path(__file__).with_name("lessons.json")
ENOUGH = 20  # tasks that could have failed and didn't, before a fix counts as working
OWN = re.compile(r"\blearn\b|lessons\.json")  # commands whose output shows failures that didn't happen
FAILURE = re.compile(
    # What a compiler says of a place in the code is about that code, unless it is about a bug of its own.
    r"^(?!(?!.*\b(?:bug|internal)\b).+\n *--> )"
    r"(?:FAIL .+|(?:\w+\.)*\w*(?:Error|Exception): .+|(?:error|fatal)(?:\[\w+\])?: .+|"
    r"\S*sh: .+|(?:\S*zsh|\(eval\)):\d+: .+|.+: command not found)$",
    re.MULTILINE,
)


def text(content):
    """The text of a tool's output, which is a string or a list of parts."""
    return (
        content if isinstance(content, str) else "\n".join(part.get("text", "") for part in content or [] if isinstance(part, dict))
    )


def lines(log, *words):
    """The first entry of a log, and each that has one of these words, line by line: one log can have several GB. What comes
    after the start isn't read, since another session may write faster than this reads. JSON can also write a letter as its
    number, as in `tool\\u005fuse`, so an entry with such a number comes too."""
    words = [word.encode() for word in words] + [rb"\u00"]
    begun = False
    with log.open("rb") as file:
        left = os.fstat(file.fileno()).st_size
        while left > 0 and (whole := file.readline(left)):
            left -= len(whole)
            if begun and not any(word in whole for word in words):
                continue
            # One line can have many MB, so each form of it goes as soon as the next one is there.
            whole = whole.decode(errors="replace").splitlines()[::-1]
            while whole:
                with contextlib.suppress(ValueError):  # the last line of a session that is still going on
                    yield json.loads(whole.pop())
                    begun = True


def moment(time):
    return datetime.fromisoformat(time.replace("Z", "+00:00"))


def inside(root):
    """A pattern for the folder, which `rattled-old` beside it doesn't match."""
    return re.compile(re.escape(root) + r"(?![\w.-])")


def claude(log, root, about):
    """What `about` says of each command of a task, with its output and time, if it was about this repository. A long task has
    many commands, and some have a whole file in them, so nothing else of them is kept."""
    commands = {}
    for entry in lines(log, '"tool_use"', '"tool_result"'):
        content = (entry.get("message") or {}).get("content")
        if "timestamp" not in entry:
            continue  # a copy of what was sent to the model, which repeats every message
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_use":
                command = json.dumps(part.get("input"), ensure_ascii=False)
                commands[part["id"]] = bool(inside(root).search(command)), about(command)
            elif part.get("type") == "tool_result":
                ours, command = commands.get(part.get("tool_use_id")) or (False, about(""))
                if ours or inside(root).match(entry.get("cwd") or ""):
                    yield command, text(part.get("content")), moment(entry["timestamp"])


def codex(log, root, about):
    commands, here = {}, False
    for entry in lines(log, '"session_meta"', "_call"):
        payload = entry.get("payload") or {}
        if entry.get("type") == "session_meta":
            here = inside(root).match(payload.get("cwd") or "")
        if not here:
            return
        if payload.get("type") in ("function_call", "custom_tool_call"):
            commands[payload.get("call_id")] = about(str(payload.get("arguments") or payload.get("input") or ""))
        elif payload.get("type") in ("function_call_output", "custom_tool_call_output"):
            command = commands.get(payload.get("call_id")) or about("")
            yield command, plain(text(payload.get("output"))), moment(entry["timestamp"])


def plain(output):
    """The output of the commands. Codex can print that as JSON, for one or more commands in a line."""
    return "\n".join(each for line in output.splitlines() for each in given(line))


def given(line):
    if "{" not in line:
        return [line]
    found = []
    with contextlib.suppress(ValueError):
        json.loads(line, object_hook=lambda it: found.append(it.get("output")))
    return [output for output in found if isinstance(output, str)] or [line]


def tasks(home, root, lessons):
    """What each session and each sub-agent met, by the name of its log: the numbers of the lessons that it could have failed,
    of those that it did fail, and its failures that no lesson is about. Nothing else of a step is kept: the logs have many GB."""
    known = [
        (re.compile(it["could"]), re.compile(it["failure"], re.MULTILINE), moment(it["since"]) if it.get("since") else None)
        for it in lessons
    ]

    def about(command):
        """Whether it can show a failure that didn't happen, and the numbers of the lessons that it could fail."""
        return bool(OWN.search(command)), tuple(number for number, (could, *_) in enumerate(known) if could.search(command))

    def met(steps):
        """That of one task, or nothing if it had no step. It holds only one output at a time, and none once it has ended."""
        tried, failed, new, number_of_steps = set(), set(), set(), 0
        for (own, could), output, time in steps:
            if own:
                continue
            number_of_steps += 1
            able = [number for number in could if not known[number][2] or time >= known[number][2]]
            tried.update(able)
            failed.update(number for number in able if number not in failed and known[number][1].search(output))
            new.update(kind(it) for it in FAILURE.findall(output) if not any(known[number][1].search(it) for number in could))
        return (tried, failed, new) if number_of_steps else None

    found = {}
    for reader, pattern in ((claude, ".claude/projects/**/*.jsonl"), (codex, ".codex/sessions/**/*.jsonl")):
        for log in home.glob(pattern):
            if one := met(reader(log, root, about)):
                found[log.stem] = one
    return found


def kind(line):
    """A failure's line with what differs from case to case taken out."""
    line = re.sub(r"(?:/[\w.@-]+)+/?", "PATH", line)
    line = re.sub(r"\b[0-9a-f]{7,}\b|\d+", "N", line)
    return re.sub(r"\"[^\"]*\"|'[^']*'|`[^`]*`", "'…'", line)[:120]


def measure(number, lesson, done):
    """How many tasks have had the failure, of those that could have, since the fix if there is one."""
    since = lesson.get("since")
    tried, failed = (sum(number in task[which] for task in done.values()) for which in (0, 1))
    # Old logs get deleted, so what was counted once stays counted.
    before = lesson.get("measured", {})
    if before.get("since") == since:
        failed, tried = max(failed, before.get("failed", 0)), max(tried, before.get("tried", 0))
    return {"since": since, "failed": failed, "tried": tried, "status": status(lesson, failed, tried)}


def status(lesson, failed, tried):
    if lesson.get("fix", {}).get("kind") == "none":
        return "solved"
    if "since" not in lesson:
        return "open"
    if failed:
        return "back"
    return "solved" if tried >= ENOUGH else "measuring"


def new_failures(done):
    """Failures of two tasks or more that no lesson is about, the most common first."""
    met = Counter(line for *_, new in done.values() for line in new)
    return sorted(((number, line) for line, number in met.items() if number > 1), reverse=True)


def main(home=None):
    folder = pinned.state()
    if not (folder / "learn-here").exists():
        print("Learning is off here. To let it read this account's agent logs, create the file .agent/learn-here")
        return 0
    lessons = json.loads(LESSONS.read_text(encoding="utf-8"))
    done = tasks(home or Path.home(), str(folder.parent), lessons)
    changed = False
    for number, lesson in enumerate(lessons):
        now = measure(number, lesson, done)
        changed = changed or now != lesson.get("measured")
        lesson["measured"] = now
        if now["status"] != "solved":
            print(f"{now['status']:10} {lesson['id']}: {now['failed']} of {now['tried']} tasks")
    if changed:
        LESSONS.write_text(json.dumps(lessons, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for number, line in new_failures(done)[:10]:
        print(f"new        {number} of {len(done)} tasks: {line}")
    runs = ["gh", "run", "list", "--branch", "main", "--status", "completed", "--limit", "100"]
    asked = subprocess.run(
        [*runs, "--json", "workflowName,event,conclusion,url"], cwd=folder.parent, capture_output=True, text=True
    )
    if asked.returncode:
        print(f"unknown    whether a run on main failed, since GitHub didn't say: {asked.stderr.strip()[:200]}")
    last = {}
    for run in json.loads(asked.stdout) if asked.returncode == 0 else []:
        # The newest comes first. One by hand may do less than a scheduled one, so it says nothing about that.
        last.setdefault(f"{'scheduled ' * (run['event'] == 'schedule')}{run['workflowName']}", run)
    for name, run in last.items():
        if run["conclusion"] == "failure":
            print(f"failed     the last {name} on main: {run['url']}")
    print(f"PASS learn: {len(done)} tasks read, {len(lessons)} lessons{', lessons.json has changed' if changed else ''}")
    return 0
