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
TESTED = (
    *("rattle/", "antt/", "x86-model/", "tools/ci/", ".github/workflows/antt.yml", ".github/workflows/tests.yml"),
    *(".cargo/", "Cargo.toml"),  # Cargo would read them for AnTT too. There are none
)
# What a commit has to pass are jobs of these runs, which take the workflow's file from that commit. A check's name shows
# nothing, since any job that may write checks can give any commit one of any name.
TESTS = ".github/workflows/tests.yml"
OURS = ((".github/workflows/check.yml", "push"), (TESTS, "workflow_dispatch"))
ALL = "all tests"  # the last job of TESTS. It is green only if each other one is
TRIAL = "trial"  # the job of TESTS for a few named tests. It skips ALL then, and a full run skips this one
EARLY = "before a merge"  # in runs from before January 2027. It let a commit into main while the rest of its run went on
# These two run programs on Macs and on ARM64 Linux, for hours. So nobody waits for them: they start on main when a change to
# TESTED or to one of them has gone in. While the last run of AFTER there is red, no change to TESTED follows but what mends
# it, and none at all if no green one began for a day.
NATIVE = (".github/workflows/macos.yml", ".github/workflows/arm64-linux.yml")
AFTER = (TESTS, *NATIVE)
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
    r"|(.*/)?((AGENTS|CLAUDE)\.md$|\.(agents|claude)/)|skills/|docs/(LANDING_RIGHT|READY|WORKING)\.md$"
)


def run(*command):
    done = subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise SystemExit(f"FAIL {' '.join(command)}\n{done.stderr.strip()}")
    return done.stdout


def pages(path, only=""):
    """GitHub's whole answer, which it gives in pages of at most 100 things."""
    return json.loads(run("gh", "api", "--paginate", "--slurp", f"{path}?per_page=100{only}"))


def listing(path, field, only=""):
    """All of such a list. It stops if there aren't as many as GitHub says, since the missing one can be the one that failed."""
    listed = pages(path, only)
    found = [it for page in listed for it in page[field]]
    if {page["total_count"] for page in listed} != {len(found)} or len({it["id"] for it in found}) != len(found):
        raise SystemExit(f"FAIL GitHub's list {path} isn't whole\n  Try again")
    return found


def jobs_of(one):
    """The jobs of a run, as its last attempt has them. It stops if they aren't those of the run, attempt and commit that `one`
    tells of, or if the run has gone on since `one`."""
    path = f"repos/{REPOSITORY}/actions/runs/{one['id']}"
    jobs = listing(f"{path}/jobs", "jobs")
    own = (one["id"], one["run_attempt"], one["head_sha"])
    if any((job["run_id"], job["run_attempt"], job["head_sha"]) != own for job in jobs):
        raise SystemExit(f"FAIL GitHub lists jobs for run {one['id']} that are of another run, attempt or commit\n  Try again")
    now = json.loads(run("gh", "api", path))
    if any(now[it] != one[it] for it in ("run_attempt", "status", "conclusion")):
        raise SystemExit(f"FAIL run {one['id']} has changed while this read it\n  Try again")
    return jobs


@functools.cache
def runs_of(commit):
    return listing(f"repos/{REPOSITORY}/actions/runs", "workflow_runs", f"&head_sha={commit}")


def is_green(one, jobs):
    """Whether a run of TESTS has passed its commit. It has ended and is green, and so are its last job, the only one of its name,
    and each other one that wasn't skipped."""
    last = [job["conclusion"] for job in jobs if job["name"] == ALL]
    green = (one["path"], one["status"], one["conclusion"], last) == (TESTS, "completed", "success", ["success"])
    return green and {job["conclusion"] for job in jobs} <= {"success", "skipped"}


def passed(commit, full=None):
    """The names of the jobs that a commit has passed in our own workflows. ALL is one of them only if its run is_green."""
    names = set()
    for one in runs_of(commit):
        if (one["path"], one["event"]) in OURS:
            jobs = jobs_of(one)
            names |= {job["name"] for job in jobs if job["conclusion"] == "success"} - {ALL}
            if is_green(one, jobs):
                names.add(ALL)
                if full is not None:
                    full.append(one)
    return names


def says_of_main(one, jobs):
    """How a run of TESTS counts for main, as "success" or "failure", or None if it says nothing. That takes clear evidence of a
    run of a few named tests, or a first attempt that still goes or was cancelled, and no job of it that failed. It is
    "cancelled" if such a run had let its commit in early: main waited for the rest of it."""
    ran = [job["name"] for job in jobs if job["conclusion"] != "skipped"]
    skipped = [job["name"] for job in jobs if job["conclusion"] == "skipped"]
    if is_green(one, jobs):
        return "success"
    if ran == [TRIAL] and TRIAL not in skipped and skipped.count(ALL) == 1:
        return None  # in any attempt, since GitHub keeps what a run was asked for
    done = {job["name"] for job in jobs if job["conclusion"] == "success"}
    off = set() if EARLY in done else {"cancelled"}
    stopped = ALL not in done and (one["status"] != "completed" or one["conclusion"] == "cancelled")
    harmless = {job["conclusion"] for job in jobs} <= {None, "success", "skipped", *off}
    if not stopped or not harmless or one["run_attempt"] != 1:
        return "failure"
    return None if off or one["status"] != "completed" else "cancelled"


def last_ended(workflow, main):
    """What decides for main, at the end of a list: the run of a workflow on its newest commit that has one which ended by itself,
    and the last if it has more, or None. One that was started again counts even while it goes or if it was cancelled then, or
    that would hide that it was red. Before it come those that were stopped after they had let their commit in. Each is red too,
    but says nothing of what was red before. How a run counts is in `counts`, and the rest is as GitHub says it."""
    early = []
    for commit in run("git", "rev-list", "--max-count=300", main).split():
        for one in sorted(runs_of(commit), key=lambda one: -one["id"]):
            if one["path"] == workflow and one["event"] in ("workflow_dispatch", "schedule"):
                # The full Linux run follows its commit into main. The native runs have to run on main itself.
                if workflow in NATIVE and (
                    one.get("head_branch") != "main" or (one.get("head_repository") or {}).get("full_name") != REPOSITORY
                ):
                    continue
                how = one["conclusion"]
                if workflow == TESTS:
                    how = says_of_main(one, jobs_of(one)) or "skipped"
                    early += [one | {"counts": "failure"}] * (how == "cancelled")
                if how != "skipped" and (one["run_attempt"] > 1 or how not in (None, "cancelled")):
                    return [*early, one | {"counts": how}]
    return [*early, None]


def start(workflow):
    return ("gh", "workflow", "run", Path(workflow).name, "--repo", REPOSITORY, "--ref", "main")


def waits_for(workflow, last, has_new_code, now):
    """The red run that main waits for, if it is one, and why main waits. Both are None if it doesn't. `last` is one of
    those from last_ended, and `has_new_code` says whether TESTED or AFTER changed between that run's commit and main."""
    name = Path(workflow).name
    if last is None:
        return None, f"no run of {name} has ended on main. Start one: {' '.join(start(workflow))}"
    red = str(last["id"])
    if last["counts"] != "success":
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
    if any(file.startswith(TESTED) for file in files) and ALL not in jobs:
        yield f"it hasn't passed '{ALL}' on GitHub. Run ./dev test"
    yield from (why for number, why in waiting if why and number not in mended)
    # A job is skipped if it has nothing to do for a change, or if one failed that it needs.
    yield from (f"on GitHub, {name} says {how or 'nothing yet'}" for name, how in checks if how not in ("success", "skipped"))


def move_main(branch, commit, judged_by):
    """Moves main to the commit and deletes the branch. It does neither if one of them has moved on since: that work would be
    lost, or main would take back what nobody saw."""
    leases = [f"--force-with-lease=refs/heads/{name}:{at}" for name, at in (("main", judged_by), (branch, commit))]
    run("git", "push", "--quiet", "--atomic", *leases, "origin", f"{commit}:refs/heads/main", f":refs/heads/{branch}")


def check_origins(commit, full):
    """The last job attests zero hits explicitly. Missing evidence of a hit run is a refusal."""
    chosen = max(full, key=lambda one: one["id"])
    jobs = jobs_of(chosen)
    if chosen["head_sha"] != commit or not is_green(chosen, jobs):
        raise SystemExit("FAIL the full run changed during review")
    [last] = [job for job in jobs if job["name"] == ALL]

    def outcomes(name):
        return [it["conclusion"] for it in last.get("steps", []) if it["name"] == name]

    audit = outcomes("Verify every origin, compare answers and count fresh and taken calls")
    if audit == ["skipped"] and '  USE_ANSWERS: ""' in content(commit, TESTS).splitlines():
        return
    if audit != ["success"]:
        raise SystemExit("FAIL no final account of the AnTT answers")
    if outcomes("No individual AnTT answers taken") == ["success"]:
        return
    if chosen["run_attempt"] != 1:
        raise SystemExit("FAIL a repeated run took AnTT answers")
    run("python3", "-B", "tools/ci/answer_runs.py", "merge", commit, str(chosen["id"]), REPOSITORY)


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
    checks = [(c["name"], c["conclusion"]) for c in listing(f"{about}/check-runs", "check_runs")]
    waiting = []
    for workflow in AFTER if any(file.startswith(TESTED) for file in files) else ():
        for last in last_ended(workflow, main):
            has_new_code = last and run("git", "diff", "--name-only", last["head_sha"], main, "--", *TESTED, *AFTER)
            waiting.append(waits_for(workflow, last, has_new_code, datetime.now(timezone.utc)))
    full = []
    jobs = passed(commit, full)
    found = list(refusals(contains_main, sorted(files), list(dict.fromkeys(taken_back)), comments, jobs, waiting, checks))
    if found:
        print(f"FAIL merge at {commit[:9]}\n" + "\n".join(f"  {reason}" for reason in found))
        return False
    if check.main(root=change, tests=False, since=main):
        return False
    if any(file.startswith(TESTED) for file in files):
        check_origins(commit, full)
    return True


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
        for workflow in NATIVE:
            try:
                run(*start(workflow))
                print(f"Started {Path(workflow).name} on main. The next change waits if it is red")
            except SystemExit as failed:
                print(f"{failed}\nmain has moved, but this didn't start. Run it by hand: {' '.join(start(workflow))}")
    return 0


if __name__ == "__main__":
    sys.exit(not judge(*sys.argv[1:]))
