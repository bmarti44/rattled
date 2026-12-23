"""Runs Bazel tests on GitHub with the compiler of your last commit, and says what failed first."""

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pinned
from merge import run

sys.path.insert(0, str(pinned.ROOT / "tools/ci"))
import tests

# GitHub answers 5,000 questions an hour for all agents of an account together, and then none until the hour is over.
EVERY = 30  # seconds between two questions
PATIENCE = 130  # questions in a row that it may leave without an answer


def verdict(passed, whole, found, about, log):
    """What to say of a run: how many targets passed, which failed, and the most useful log.

    `passed` is GitHub's word on the run, `whole` says whether every part has results, and `log` gets GitHub's log.
    """
    # What didn't build comes first, since tests fail because of it.
    failed = sorted((name for name in found if not tests.is_good(found[name])), key=lambda name: name.startswith("//"))
    if passed and whole and not failed:
        return [f"{tests.summary(found)}, {about}, development check"]
    without = f"FAIL, though all {len(found)} targets passed" if whole else "FAIL without the results of all targets"
    lines = [f"{tests.summary(found) if failed else without}, {about}"]
    lines += [f"  {found[name]['status']}: {name}" for name in failed[:8]]
    shown = next((name for name in failed if found[name].get("log")), "")
    return lines + ([f"== {shown}", *found[shown]["log"][:25]] if shown else first_error(log()))


def first_error(log):
    """The first error in a log of GitHub's, which has the job, the step and the time before each line, and that job."""
    lines = [line.split("\t", 2) for line in log.splitlines() if line.count("\t") > 1]
    start = next((number for number, line in enumerate(lines) if re.search(r"\berror\b", line[2], re.IGNORECASE)), 0)
    shown = [line for line in lines[start : start + 25] if line[0] == lines[start][0]]
    return [f"== the job {shown[0][0]}", *(line[2].partition(" ")[2] for line in shown)] if shown else []


def gathered(folder):
    """The results of all targets, and whether every part has some. A file's name says which part it is, and of how many."""
    files = {file.stem: json.loads(file.read_text(encoding="utf-8")) for file in Path(folder).glob("*/results-*-of-*.json")}
    parts = int(max(files, default="0").rpartition("-")[2])
    whole = parts and all(files.get(f"results-{part}-of-{parts}") for part in range(1, parts + 1))
    # The last word counts: a failure before a pass, one with a log before one without, and either before no run.
    found = [each for part in files.values() for each in part.items()]
    found.sort(key=lambda each: (each[1]["status"] != tests.NOT_RUN, not tests.is_good(each[1]), bool(each[1].get("log"))))
    return dict(found), whole


def tried(*command):
    """What the command prints, even if it fails: what is known already matters more."""
    return subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True, errors="replace").stdout


def push(branch):
    """Pushes the last commit to its branch. That may replace what was there, unless this branch never had it."""
    run("git", "push", "--quiet", "--force-with-lease", "--force-if-includes", "origin", f"HEAD:refs/heads/{branch}")


def conclusion(number, commit):
    """GitHub's conclusion on a run, once it has ended. The run has to be of this commit."""
    ask, unanswered = ["gh", "run", "view", number, "--json", "status,conclusion,headSha"], 0
    while True:
        answer = subprocess.run(ask, cwd=pinned.ROOT, capture_output=True, text=True)
        if answer.returncode:
            unanswered += 1
            if unanswered == PATIENCE:
                raise SystemExit(f"FAIL test: GitHub no longer answers\n{answer.stderr.strip()}\n  Later: gh run view {number}")
        else:
            now, unanswered = json.loads(answer.stdout), 0
            if now["headSha"] != commit:
                run("gh", "run", "cancel", number)
                raise SystemExit(f"FAIL test: the branch on GitHub is at {now['headSha'][:9]}, and yours at {commit[:9]}")
            if now["status"] == "completed":
                return now["conclusion"]
        time.sleep(EVERY)


def main(*targets):
    if run("git", "status", "--porcelain"):
        print("FAIL test: GitHub wouldn't see your uncommitted changes\n  Try: git commit")
        return 1
    branch, commit = run("git", "symbolic-ref", "--short", "HEAD").strip(), run("git", "rev-parse", "HEAD").strip()
    started = time.monotonic()
    if branch != "main":  # which only ./dev merge moves
        push(branch)
    url = run("gh", "workflow", "run", "tests.yml", "--ref", branch, "--raw-field", f"targets={' '.join(targets)}").strip()
    number = url.rpartition("/")[2]
    if not number.isdigit():
        raise SystemExit("FAIL test: GitHub didn't say which run it started\n  Look: gh run list --workflow tests.yml")
    print(f"Running: {url}", flush=True)
    passed = conclusion(number, commit) == "success"
    with tempfile.TemporaryDirectory() as folder:
        download = ["gh", "run", "download", number, "--pattern", "part-*", "--dir", folder]
        if passed:
            run(*download)
        else:  # it may have no results
            tried(*download)
        found, whole = gathered(folder)
    about = f"at {commit[:9]}, in {(time.monotonic() - started) / 60:.0f} minutes"
    lines = verdict(passed, whole, found, about, lambda: tried("gh", "run", "view", number, "--log-failed"))
    print("\n".join(lines) + f"\n  Again: {' '.join(['./dev test', *targets])}\n  All of it: {url}")
    return not lines[0].startswith("PASS")
