"""Moves main to a branch's last commit, if that commit keeps the rules that a change can't check itself.

What was tested is what goes in, commit for commit. GitHub makes no commit of its own, since those
carry the account's private address.

Someone other than its author reads the change against INTENT.md, and comments on the commit:

    Intent: yes, goal 2
    Judge: yes, Astra, REASON      only if it changes what judges changes, takes a promise back or mends a run
    Mends: RUN                     only if a run of AFTER is red on main, and this is what mends it

The last such line counts, so a later no stops it.
"""

import functools
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import check
import pinned
import promises

REPOSITORY = "bmarti44/rattled"
# Upstream's folders, some of whose tests read documentation too, and what all tests run through. Nothing in them goes
# in without all tests.
TESTED = ("rattle/", "antt/", "x86-model/", "tools/ci/", ".github/workflows/tests.yml")
# What a commit has to pass are jobs of these runs, which take the workflow's file from that commit. A check's name shows
# nothing, since any job that may write checks can give any commit one of any name.
OURS = ((".github/workflows/check.yml", "push"), (".github/workflows/tests.yml", "workflow_dispatch"))
# These run programs on Macs and on ARM64 Linux, for hours. So nobody waits for them: they start on main when a change to
# TESTED or to one of them has gone in. While the last one there is red, no change to TESTED follows but what mends it, and
# none at all if no green one began for a day.
AFTER = (".github/workflows/macos.yml", ".github/workflows/arm64-linux.yml")
DAY = timedelta(days=1)
# What decides whether a change passes: our checks, all scripts and Bazel rules, the proof checker, what programs and
# processors mean, how the compiler is built, how it asks for proofs and runs tests, what a verdict assumes, and what agents
# are told to do. The front end isn't here, though a verdict takes its word for what the source says: nearly every change of
# the compiler touches it, and its tests judge it.
JUDGES = re.compile(
    r"dev$|tools/(?!dev/lessons\.json$)|\.github/|antt/|x86-model/|.*\.(bazel(isk)?rc|bzl|sh)$"
    r"|rattle/((MODULE|REPO)\.bazel|MODULE\.bazel\.lock|\.bazel(version|ignore)|tools/bazel[^/]*|rattle-run)$"
    r"|rattle/docs/THREAT_MODEL\w*\.md$"
    r"|rattle/(bazel|bootstrap|logic|reference|targets|compiler/(antt|backend/refinement|cli|driver/src/testing|proving|test-harness))\b"
    r"|(.*/)?((AGENTS|CLAUDE)\.md$|\.(agents|claude)/)|skills/|docs/(READY|WORKING)\.md$"
)


def run(*command):
    done = subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise SystemExit(f"FAIL {' '.join(command)}\n{done.stderr.strip()}")
    return done.stdout


def pages(path, only=""):
    """GitHub's whole answer, which it gives in pages of at most 100 things."""
    return json.loads(run("gh", "api", "--paginate", "--slurp", f"{path}?per_page=100{only}"))


def passed(commit):
    """The names of the jobs that a commit has passed in our own workflows."""
    runs = [one for page in pages(f"repos/{REPOSITORY}/actions/runs", f"&head_sha={commit}") for one in page["workflow_runs"]]
    ours = [f"repos/{REPOSITORY}/actions/runs/{one['id']}/jobs" for one in runs if (one["path"], one["event"]) in OURS]
    return {job["name"] for jobs in ours for page in pages(jobs) for job in page["jobs"] if job["conclusion"] == "success"}


def last_ended(workflow, main):
    """The run of a workflow on main's newest commit that has one which ended by itself, and the last if it has more. One that
    was started again counts even while it goes or if it was cancelled then, or that would hide that it was red."""
    age = {commit: number for number, commit in enumerate(run("git", "rev-list", main).split())}
    ended = [
        one
        for page in pages(f"repos/{REPOSITORY}/actions/workflows/{Path(workflow).name}/runs")
        for one in page["workflow_runs"]
        if one["head_sha"] in age
        and one["event"] in ("workflow_dispatch", "schedule")
        and (one["run_attempt"] > 1 or one["conclusion"] not in (None, "cancelled", "skipped"))
    ]
    return min(ended, key=lambda one: (age[one["head_sha"]], -one["id"]), default=None)


def start(workflow):
    return ("gh", "workflow", "run", Path(workflow).name, "--repo", REPOSITORY, "--ref", "main")


def waits_for(workflow, last, has_new_code, now):
    """The red run that main waits for, if it is one, and why main waits. Both are None if it doesn't. `last` is from
    last_ended, and `has_new_code` says whether TESTED or AFTER changed between that run's
    commit and main."""
    name = Path(workflow).name
    if last is None:
        return None, f"no run of {name} has ended on main. Start one: {' '.join(start(workflow))}"
    red = str(last["id"])
    if last["conclusion"] != "success":
        return red, f"{name} isn't green on main, in run {red}. Only what mends that goes in, with a comment 'Mends: {red}'"
    if has_new_code and now - datetime.fromisoformat(last["created_at"].replace("Z", "+00:00")) > DAY:
        since = f"code went in since the last green {name} on main, which began more than a day ago"
        return None, f"{since}. Start one: {' '.join(start(workflow))}"
    return None, None


def content(commit, file):
    """What a reader of the file would see, so it follows links. It is empty if the file isn't there."""
    command = ["git", "cat-file", "--batch", "--follow-symlinks"]
    asked = {"input": f"{commit}:{file}\n", "capture_output": True, "text": True, "errors": "replace"}
    return subprocess.run(command, cwd=pinned.ROOT, check=True, **asked).stdout.partition("\n")[2]


@functools.cache
def cited(commit):
    """The constants of the code that contracts and specifications name."""
    # Only the matches, with no file's name, each a whole word.
    command = ["git", "grep", "-o", "-h", "-w", "-E", promises.CITES, commit, "--", "*.rt", "*.antt"]
    done = subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True)
    if done.returncode > 1:  # 1 only says that there is none
        raise SystemExit(f"FAIL git grep\n{done.stderr.strip()}")
    return {re.split("[.-]", path)[-1] for path in done.stdout.split()}


def refusals(contains_main, files, taken_back, comments, jobs, waiting, checks):
    """Why the commit can't go in, if anything. `jobs` has the names of those of ours that it has passed, `waiting` what
    waits_for said of each of AFTER, and `checks` the name and GitHub's conclusion of each check."""
    said = dict(re.findall(r"^(Intent|Judge|Mends): (.*)$", "\n".join(comments), re.MULTILINE))
    if not contains_main:
        yield "it doesn't contain the newest main. Rebase it"
    if not re.match(r"yes, goals? \d", said.get("Intent", "")):
        yield "the last word on its intent isn't 'Intent: yes, goal N', in a comment on the commit"
    judges = [*(file for file in files if JUDGES.match(file) or JUDGES.match(promises.home(file))), *taken_back]
    mended = {number for number, _ in waiting if number and number in said.get("Mends", "").split()}
    judges += [f"it mends run {number}" for number in sorted(mended)]
    if judges and not re.match(r"yes, \w[^,]*, \S", said.get("Judge", "")):
        yield "the last judge's word isn't 'Judge: yes, WHO, REASON'. It has to be, because this changes:"
        yield from (f"  {each}" for each in judges[:20])
        if judges[20:]:
            yield f"  and {len(judges) - 20} more"
    if "check" not in jobs:
        yield "it hasn't passed GitHub's check, which begins when you push the branch"
    if any(file.startswith(TESTED) for file in files) and "all tests" not in jobs:
        yield "it hasn't passed all tests on GitHub. Run ./dev test"
    yield from (why for number, why in waiting if why and number not in mended)
    # A job is skipped if it has nothing to do for a change, or if one failed that it needs.
    yield from (f"on GitHub, {name} says {how or 'nothing yet'}" for name, how in checks if how not in ("success", "skipped"))


def move_main(branch, commit, judged_by):
    """Moves main to the commit and deletes the branch. It does neither if one of them has moved on since: that work would be
    lost, or main would take back what nobody saw."""
    leases = [f"--force-with-lease=refs/heads/{name}:{at}" for name, at in (("main", judged_by), (branch, commit))]
    run("git", "push", "--quiet", "--atomic", *leases, "origin", f"{commit}:refs/heads/main", f":refs/heads/{branch}")


def judge(commit, change):
    """Whether a commit may go in, which is checked out at `change`. It says why if not. This runs in a checkout of main, and
    compares only with that, since another fetch can move origin/main at any time."""
    main = run("git", "rev-parse", "HEAD").strip()
    contains_main = not subprocess.run(["git", "merge-base", "--is-ancestor", main, commit], cwd=pinned.ROOT).returncode
    files, taken_back = set(), []
    # Each commit goes in, so each is compared with its parent, even if a later one takes back what it does.
    for line in run("git", "rev-list", "--reverse", "--parents", f"{main}..{commit}").splitlines():
        after, *parents = line.split()
        for before in parents:
            named = functools.partial(cited, before)
            changed = run("git", "diff", "-z", "--name-status", "--no-renames", before, after).split("\0")
            for how, file in zip(changed[::2], changed[1::2]):
                files.add(file)
                if how != "A":
                    taken_back += promises.taken_back(file, content(before, file), content(after, file), named)
    about = f"repos/{REPOSITORY}/commits/{commit}"
    # Only the owner's account and its agents can speak for a change.
    comments = [c["body"] for page in pages(f"{about}/comments") for c in page if c["author_association"] == "OWNER"]
    # As pairs, since jobs of two workflows can share a name.
    checks = [(c["name"], c["conclusion"]) for page in pages(f"{about}/check-runs") for c in page["check_runs"]]
    waiting = []
    for workflow in AFTER if any(file.startswith(TESTED) for file in files) else ():
        last = last_ended(workflow, main)
        has_new_code = last and run("git", "diff", "--name-only", last["head_sha"], main, "--", *TESTED, *AFTER)
        waiting.append(waits_for(workflow, last, has_new_code, datetime.now(timezone.utc)))
    about_it = (sorted(files), list(dict.fromkeys(taken_back)), comments, passed(commit), waiting, checks)
    found = list(refusals(contains_main, *about_it))
    if found:
        print(f"FAIL merge at {commit[:9]}\n" + "\n".join(f"  {reason}" for reason in found))
    return not found and check.main(root=change, tests=False, since=main) == 0


def main(branch):
    run("git", "fetch", "--quiet", "origin", "main", branch)
    judged_by, commit = (run("git", "rev-parse", f"origin/{name}").strip() for name in ("main", branch))
    # main's copy of this file and of the rules decides, so neither the change nor an old checkout has a say. The
    # change's tests ran on GitHub, where a stranger's code can do no harm.
    with tempfile.TemporaryDirectory() as scratch:
        rules, change = Path(scratch) / "main", Path(scratch) / "change"
        try:
            run("git", "worktree", "add", "--detach", str(rules), judged_by)
            run("git", "worktree", "add", "--detach", str(change), commit)
            if subprocess.run(["python3", "-B", str(rules / "tools/dev/merge.py"), commit, str(change)]).returncode:
                return 1
        finally:
            for folder in (rules, change):
                subprocess.run(["git", "worktree", "remove", "--force", str(folder)], cwd=pinned.ROOT, capture_output=True)
    move_main(branch, commit, judged_by)
    print(f"PASS merge of {branch}, at {commit[:9]}")
    if run("git", "diff", "--name-only", judged_by, commit, "--", *TESTED, *AFTER):
        # One that runs there goes on, and GitHub lets only the last of those that wait begin, which does for all before it.
        for workflow in AFTER:
            try:
                run(*start(workflow))
                print(f"Started {Path(workflow).name} on main. The next change waits if it is red")
            except SystemExit as failed:
                print(f"{failed}\nmain has moved, but this didn't start. Run it by hand: {' '.join(start(workflow))}")
    return 0


if __name__ == "__main__":
    sys.exit(not judge(*sys.argv[1:]))
