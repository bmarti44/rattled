"""Keeps the work going on this Mac with nobody present.

`on` adds a launch agent of the user's own, with no sudo. Every half hour it starts a session, unless
one is at work or there is something to wait for. `off` takes it away, and `status` says what it
would do now. All that a session leaves for the next one lies in `.agent`, which git ignores:

    PAUSE       while this file is there, no session starts
    waiting     what to wait for, one a line: `run ID` on GitHub, or `until 2027-01-31T08:00`
    sessions    a file for each session that used ./dev, which ./dev writes
    state.md    notes from one session to the next
"""

import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pinned

LABEL = "local.rattled.unattended"
PLIST = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"
EVERY = 30 * 60  # seconds between two looks
IDLE = 45 * 60  # a session that is silent for so long, and runs no command, isn't at work
STUCK = 12 * 60 * 60  # nor is one that is silent for so long, whatever it runs
SESSION = ["claude", "-p", "--model", "opus", "--effort", "xhigh", "--permission-mode", "auto", "--permission-prompts", "none"]
PROMPT = "Continue ROADMAP.md"


def record(folder, pid, session):
    (folder / "sessions").mkdir(exist_ok=True)
    (folder / "sessions" / str(pid)).write_text(session, encoding="utf-8")


def record_session():
    if pid := os.environ.get("CLAUDE_PID"):
        record(pinned.state(), pid, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))


def alive(pid):
    """Whether this is a session of Claude Code still, and not another program that got its number."""
    return "claude" in subprocess.run(["ps", "-o", "comm=", "-p", pid], capture_output=True, text=True).stdout


def at_work(record, logs):
    """Whether a session that runs still does something."""
    session = record.read_text(encoding="utf-8")
    written = [record.stat().st_mtime]
    if session:
        written += [
            log.stat().st_mtime for pattern in ("*/{}.jsonl", "*/{}/**/*.jsonl") for log in logs.glob(pattern.format(session))
        ]
    silent = time.time() - max(written)
    commands = subprocess.run(["pgrep", "-P", record.name, "-x", "zsh|bash|sh"], capture_output=True).returncode == 0
    return silent < (STUCK if commands else IDLE)


def finished(run):
    """Whether a run on GitHub is over. If GitHub can't be asked, it isn't."""
    asked = subprocess.run(["gh", "run", "view", run, "--json", "status"], cwd=pinned.ROOT, capture_output=True, text=True)
    return asked.returncode == 0 and json.loads(asked.stdout)["status"] == "completed"


def reason_to_wait(folder, logs):
    if (folder / "PAUSE").exists():
        return "the file .agent/PAUSE is there"
    for record in folder.glob("sessions/*"):
        if not alive(record.name):
            record.unlink()
        elif at_work(record, logs):
            return f"the session with process {record.name} is at work"
    waiting = folder / "waiting"
    for line in waiting.read_text(encoding="utf-8").splitlines() if waiting.exists() else []:
        kind, _, what = line.strip().partition(" ")
        if kind == "until":
            try:
                if datetime.fromisoformat(what.replace("Z", "+00:00")).astimezone() > datetime.now().astimezone():
                    return f"it waits until {what}"
            except ValueError:
                pass  # a line that nobody can read is no reason to stop for good
        # No run takes a day, so by then the number is wrong or GitHub has forgotten it.
        if kind == "run" and time.time() - waiting.stat().st_mtime < 24 * 60 * 60 and not finished(what):
            return f"it waits for run {what} on GitHub"
    return None


def start(folder, logs, look=60):
    """Starts one session, and returns when it ends. launchd starts no other before that, so one that hangs is ended."""
    began, session = datetime.now(), str(uuid.uuid4())
    log = folder / f"logs/{began:%Y-%m-%d-%H%M}.log"
    log.parent.mkdir(exist_ok=True)
    (folder / "waiting").unlink(missing_ok=True)
    with open(log, "w", encoding="utf-8") as output:
        command = [*SESSION, "--session-id", session, PROMPT]
        child = subprocess.Popen(command, cwd=folder.parent, stdin=subprocess.DEVNULL, stdout=output, stderr=output)
        record(folder, child.pid, session)
        while child.poll() is None:
            try:
                child.wait(look)
            except subprocess.TimeoutExpired:
                if not at_work(folder / "sessions" / str(child.pid), logs):
                    child.kill()
    if datetime.now() - began < timedelta(minutes=2):
        # A limit is reached, or something is wrong. Trying again at once would only repeat it.
        later = datetime.now() + timedelta(hours=2)
        with open(folder / "waiting", "a", encoding="utf-8") as file:
            file.write(f"until {later:%Y-%m-%dT%H:%M}\n")
    print(f"{began:%F %H:%M}: a session ended with exit status {child.returncode}. Its log is {log}", flush=True)


def launchctl(*arguments):
    return subprocess.run(["launchctl", *arguments], capture_output=True, text=True)


def main(action):
    folder, logs = pinned.state(), Path.home() / ".claude/projects"
    domain = f"gui/{os.getuid()}"
    if action == "run":
        if not reason_to_wait(folder, logs):
            start(folder, logs)
    elif action == "on":
        if sys.platform != "darwin" or not shutil.which(SESSION[0]):
            print("FAIL unattended: it needs a Mac with Claude Code")
            return 1
        output = str(folder / "logs/launchd.log")
        (folder / "logs").mkdir(exist_ok=True)
        settings = {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, str(folder.parent / "dev"), "unattended", "run"],
            "EnvironmentVariables": {"PATH": os.environ["PATH"]},
            "StartInterval": EVERY,
            "StandardOutPath": output,
            "StandardErrorPath": output,
        }
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_bytes(plistlib.dumps(settings))
        launchctl("bootout", f"{domain}/{LABEL}")
        if (added := launchctl("bootstrap", domain, str(PLIST))).returncode:
            print(f"FAIL unattended: {added.stderr.strip()}")
            return 1
        print("On. To pause it, create the file .agent/PAUSE")
    elif action == "off":
        launchctl("bootout", f"{domain}/{LABEL}")
        PLIST.unlink(missing_ok=True)
        print("Off")
    else:
        reason = reason_to_wait(folder, logs)
        on = launchctl("print", f"{domain}/{LABEL}").returncode == 0 if sys.platform == "darwin" else False
        print(f"{'On' if on else 'Off'}. Now it would {f'start nothing, since {reason}' if reason else 'start a session'}")
    return 0
