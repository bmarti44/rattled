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
import re
import subprocess
from collections import defaultdict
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


def lines(log):
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            continue  # the last line of a session that is still going on


def moment(time):
    return datetime.fromisoformat(time.replace("Z", "+00:00"))


def inside(root):
    """A pattern for the folder, which `rattled-old` beside it doesn't match."""
    return re.compile(re.escape(root) + r"(?![\w.-])")


def claude(log, root):
    """Each command of a task with its output and time, if it was about this repository."""
    commands = {}
    for entry in lines(log):
        content = (entry.get("message") or {}).get("content")
        if "timestamp" not in entry:
            continue  # a copy of what was sent to the model, which repeats every message
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_use":
                commands[part["id"]] = json.dumps(part.get("input"), ensure_ascii=False)
            elif part.get("type") == "tool_result":
                command = commands.get(part.get("tool_use_id"), "")
                if inside(root).search(command) or inside(root).match(entry.get("cwd") or ""):
                    yield command, text(part.get("content")), moment(entry["timestamp"])


def codex(log, root):
    commands, here = {}, False
    for entry in lines(log):
        payload = entry.get("payload") or {}
        if entry.get("type") == "session_meta":
            here = inside(root).match(payload.get("cwd") or "")
        if not here:
            return
        if payload.get("type") in ("function_call", "custom_tool_call"):
            commands[payload.get("call_id")] = str(payload.get("arguments") or payload.get("input") or "")
        elif payload.get("type") in ("function_call_output", "custom_tool_call_output"):
            yield commands.get(payload.get("call_id"), ""), plain(text(payload.get("output"))), moment(entry["timestamp"])


def plain(output):
    """The output of the commands. Codex can print that as JSON, for one or more commands in a line."""
    return "\n".join(each for line in output.splitlines() for each in given(line))


def given(line):
    found = []
    with contextlib.suppress(ValueError):
        json.loads(line, object_hook=lambda it: found.append(it.get("output")))
    return [output for output in found if isinstance(output, str)] or [line]


def tasks(home, root):
    """What each session and each sub-agent did, by the name of its log."""
    found = {}
    for reader, pattern in ((claude, ".claude/projects/**/*.jsonl"), (codex, ".codex/sessions/**/*.jsonl")):
        for log in home.glob(pattern):
            if steps := [step for step in reader(log, root) if not OWN.search(step[0])]:
                found[log.stem] = steps
    return found


def kind(line):
    """A failure's line with what differs from case to case taken out."""
    line = re.sub(r"(?:/[\w.@-]+)+/?", "PATH", line)
    line = re.sub(r"\b[0-9a-f]{7,}\b|\d+", "N", line)
    return re.sub(r"\"[^\"]*\"|'[^']*'|`[^`]*`", "'…'", line)[:120]


def measure(lesson, done):
    """How many tasks have had the failure, of those that could have, since the fix if there is one."""
    failure, could, since = re.compile(lesson["failure"], re.MULTILINE), re.compile(lesson["could"]), lesson.get("since")
    steps = [[s for s in task if could.search(s[0]) and (not since or s[2] >= moment(since))] for task in done.values()]
    failed, tried = sum(any(failure.search(output) for _, output, _ in task) for task in steps), sum(map(bool, steps))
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


def new_failures(lessons, done):
    """Failures of two tasks or more that no lesson is about, the most common first."""
    known = [(re.compile(lesson["could"]), re.compile(lesson["failure"], re.MULTILINE)) for lesson in lessons]
    met = defaultdict(set)
    for name, task in done.items():
        for command, output, _ in task:
            for line in FAILURE.findall(output):
                if not any(could.search(command) and failure.search(line) for could, failure in known):
                    met[kind(line)].add(name)
    return sorted(((len(names), line) for line, names in met.items() if len(names) > 1), reverse=True)


def main(home=None):
    folder = pinned.state()
    if not (folder / "learn-here").exists():
        print("Learning is off here. To let it read this account's agent logs, create the file .agent/learn-here")
        return 0
    done = tasks(home or Path.home(), str(folder.parent))
    lessons = json.loads(LESSONS.read_text(encoding="utf-8"))
    changed = False
    for lesson in lessons:
        now = measure(lesson, done)
        changed = changed or now != lesson.get("measured")
        lesson["measured"] = now
        if now["status"] != "solved":
            print(f"{now['status']:10} {lesson['id']}: {now['failed']} of {now['tried']} tasks")
    if changed:
        LESSONS.write_text(json.dumps(lessons, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for number, line in new_failures(lessons, done)[:10]:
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
