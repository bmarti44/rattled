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

This script adds `measured`: how many tasks had the failure, of those that could have, before the
fix and after it. By that a lesson is `open` with no fix, `measuring` while too few tasks have tried
it, `solved`, or `back`. One that is back needs a stronger kind of fix, with its own `since`, and
advice that didn't help is deleted.
"""

import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pinned

LESSONS = Path(__file__).with_name("lessons.json")
ENOUGH = 5  # tasks that could have failed and didn't, before a fix counts as working
EXPECTED = 3  # and so many should have failed without it, so that luck is no likely reason
OWN = re.compile(r"\blearn\b|lessons\.json")  # commands whose output shows failures that didn't happen
FAILURE = re.compile(
    r"^(?:FAIL .+|(?:\w+\.)*\w*(?:Error|Exception): .+|(?:error|fatal)(?:\[\w+\])?: .+|\S*sh: .+|.+: command not found)$",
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
            yield commands.get(payload.get("call_id"), ""), text(payload.get("output")), moment(entry["timestamp"])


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
    """How many tasks had the failure, of those that could have, before the fix and after it."""
    failure, could = re.compile(lesson["failure"], re.MULTILINE), re.compile(lesson["could"])
    since = moment(lesson["since"]) if "since" in lesson else None
    result = {"since": lesson.get("since")}
    # Old logs get deleted, so what was counted once stays counted. All of it was before a fix that is new since then.
    counted = lesson.get("measured", {"since": result["since"], "before": [0, 0], "after": [0, 0]})
    if counted["since"] != result["since"]:
        counted = {"before": [before + after for before, after in zip(counted["before"], counted["after"])], "after": [0, 0]}
    for when in ("before", "after"):
        steps = [
            [s for s in task if could.search(s[0]) and (when == "after") == bool(since and s[2] >= since)] for task in done.values()
        ]
        counts = [sum(any(failure.search(output) for _, output, _ in task) for task in steps), sum(map(bool, steps))]
        result[when] = list(map(max, counts, counted[when]))
    result["status"] = status(lesson, result)
    return result


def status(lesson, measured):
    if lesson.get("fix", {}).get("kind") == "none":
        return "solved"
    if "since" not in lesson:
        return "open"
    (failed_before, tried_before), (failed, tried) = measured["before"], measured["after"]
    if failed:
        return "back"
    # With no failure on record from before the fix, nothing shows that there would have been one after it.
    likely = failed_before and tried * failed_before >= EXPECTED * tried_before
    return "solved" if tried >= ENOUGH and likely else "measuring"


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
            failed, tried = now["after" if now["since"] else "before"]
            print(f"{now['status']:10} {lesson['id']}: {failed} of {tried} tasks")
    if changed:
        LESSONS.write_text(json.dumps(lessons, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for number, line in new_failures(lessons, done)[:10]:
        print(f"new        {number} of {len(done)} tasks: {line}")
    failed = ["gh", "run", "list", "--status", "failure", "--branch", "main", "--limit", "5", "--json", "workflowName,url"]
    asked = subprocess.run(failed, cwd=folder.parent, capture_output=True, text=True)
    if asked.returncode:
        print(f"unknown    whether a run on main failed, since GitHub didn't say: {asked.stderr.strip()[:200]}")
    for run in json.loads(asked.stdout) if asked.returncode == 0 else []:
        print(f"failed     {run['workflowName']} on main: {run['url']}")
    print(f"PASS learn: {len(done)} tasks read, {len(lessons)} lessons{', lessons.json has changed' if changed else ''}")
    return 0
