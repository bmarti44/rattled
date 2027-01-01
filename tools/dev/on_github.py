"""Has GitHub test the compiler of your last commit, or compare what it does with main's, and says the result."""

import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pinned
from merge import REPOSITORY, jobs_of, pages, run

sys.path.insert(0, str(pinned.ROOT / "tools/ci"))
import fixed_compiler
import tests

# GitHub answers 5,000 questions an hour for all agents of an account together, and then none until the hour is over.
# Often 30 runs are waited for at once, and few take less than half an hour.
EVERY = 120  # seconds between two questions
PATIENCE = 35  # questions in a row that it may leave without an answer

TIMES = "--proof-times=on"  # for the page of a full run: what its proofs cost inside
BOTH_WAYS = (
    "--both-ways=0",
    "--both-ways=1",
)  # a full run whose proof steps ask AnTT both ways. It leaves out most tests (../ci/both_ways.py)
NAMED = 8  # failures that a verdict names, so that it has 40 lines at most with the log below them


def verdict(passed, whole, found, about, log, jobs=""):
    """What to say of a run: how many targets passed, which failed, and the most useful log.

    `passed` is GitHub's word on the run, `whole` says whether every part has results, `log` gets GitHub's log, and `jobs`
    names those that failed, since not all of them test Bazel's targets.
    """
    # What didn't build comes first, since tests fail because of it, and what only has no result last.
    failed = [name for name in found if not tests.is_good(found[name])]
    failed.sort(key=lambda name: (name.startswith("//"), found[name]["status"] == "NO RESULT"))
    if passed and whole and not failed:
        return [f"{tests.summary(found)}, {about}, development check"]
    first = tests.summary(found)
    if not failed:
        first = first.replace("PASS", "FAIL, though no target did, of", 1) if whole else "FAIL without the results of all targets"
    lines = [f"{first}, {about}"]
    lines += [f"  {found[name]['status']}: {name}" for name in failed[:NAMED]]
    if failed[NAMED:]:
        lines.append(f"  AND {len(failed[NAMED:])} MORE: the run's page names them, below each part")
    if jobs:
        lines.append(f"  JOBS: {jobs}")
    shown = next((name for name in failed if found[name].get("log")), "")
    if not shown:
        return lines + first_error(log())
    saved = found[shown]
    return [*lines, f"== {shown}", *(saved.get("stack") or saved["log"][:25])]


def first_error(log):
    """The first error in a log of GitHub's, which has the job, the step and the time before each line, and that job."""
    lines = [line.split("\t", 2) for line in log.splitlines() if line.count("\t") > 1]
    if not lines:
        notes = [line for line in log.partition("\nANNOTATIONS\n")[2].splitlines() if line]
        return ["== GitHub's notes on the run", *notes[:25]] if notes else []
    start = next((number for number, line in enumerate(lines) if re.search(r"\berror\b|\bTraceback\b", line[2], re.IGNORECASE)), 0)
    shown = [line for line in lines[start : start + 25] if line[0] == lines[start][0]]
    return [f"== the job {shown[0][0]}", *(line[2].partition(" ")[2] for line in shown)]


def tried(*command):
    """What the command prints, even if it fails: what is known already matters more."""
    return subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True, errors="replace").stdout


def push(branch):
    """Pushes the last commit to its branch. That may replace what was there, unless this branch never had it."""
    # A clone of one branch, as `git clone --depth 1` makes, wouldn't remember what it pushed.
    remember = "remote.origin.fetch=+refs/heads/*:refs/remotes/origin/*"
    lease = ("--force-with-lease", "--force-if-includes")
    run("git", "-c", remember, "push", "--quiet", *lease, "origin", f"HEAD:refs/heads/{branch}")


def conclusion(number, commit):
    """GitHub's conclusion on a run, once it has ended. The run has to be of this commit."""
    ask, unanswered = ["gh", "run", "view", number, "--json", "status,conclusion,headSha"], 0
    while True:
        answer = subprocess.run(ask, cwd=pinned.ROOT, capture_output=True, text=True)
        if answer.returncode:
            unanswered += 1
            if unanswered == PATIENCE:
                raise SystemExit(f"FAIL: GitHub no longer answers\n{answer.stderr.strip()}\n  Later: gh run view {number}")
        else:
            now, unanswered = json.loads(answer.stdout), 0
            if now["headSha"] != commit:
                run("gh", "run", "cancel", number)
                raise SystemExit(f"FAIL: the branch on GitHub is at {now['headSha'][:9]}, and yours at {commit[:9]}")
            if now["status"] == "completed":
                return now["conclusion"]
        time.sleep(EVERY)


def started(workflow, *fields):
    """Has GitHub run the workflow on the last commit. Returns whether it passed, its number, its address, and what ran."""
    if run("git", "status", "--porcelain"):
        raise SystemExit("FAIL: GitHub wouldn't see your uncommitted changes\n  Try: git commit")
    branch, commit = run("git", "symbolic-ref", "--short", "HEAD").strip(), run("git", "rev-parse", "HEAD").strip()
    began = time.monotonic()
    if branch != "main":  # which only ./dev merge moves
        push(branch)
    url = run("gh", "workflow", "run", workflow, "--ref", branch, *(f"--raw-field={field}" for field in fields)).strip()
    number = url.rpartition("/")[2]
    if not number.isdigit():
        raise SystemExit(f"FAIL: GitHub didn't say which run it started\n  Look: gh run list --workflow {workflow}")
    print(f"Running: {url}", flush=True)
    passed = conclusion(number, commit) == "success"
    return passed, number, url, f"at {commit[:9]}, in {(time.monotonic() - began) / 60:.0f} minutes"


def failed_jobs(number):
    """The jobs of a run that didn't pass, each with GitHub's word on it, as `antt (2) failure, test (3) cancelled`."""
    bad = '.jobs[] | select(.conclusion | IN("success", "skipped") | not) | "\\(.name) \\(.conclusion)"'
    return (
        tried("gh", "run", "view", number, "--json", "jobs", "--jq", f'[{bad}] | join(", ")').strip() or "GitHub doesn't say which"
    )


def failure(number):
    """GitHub's own log of the steps that failed. Of a machine that was lost it has none, only a note on its page."""
    return tried("gh", "run", "view", number, "--log-failed") or tried("gh", "run", "view", number)


def by_the_last_job(number):
    """The archive of what the last job of a run tested itself, or None if it kept nothing or nobody can say which is its own."""
    listed = pages(f"repos/{REPOSITORY}/actions/runs/{number}/artifacts")
    own = tests.own_rest(jobs_of({"id": number}), [it for page in listed for it in page["artifacts"]])
    return zipfile.ZipFile(io.BytesIO(downloaded(own["id"]))) if own else None


def downloaded(artifact):
    done = subprocess.run(["gh", "api", f"repos/{REPOSITORY}/actions/artifacts/{artifact}/zip"], capture_output=True)
    if done.returncode:
        raise SystemExit(f"FAIL: GitHub doesn't give artifact {artifact}\n{done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def is_there(target):
    """Whether its package exists. Otherwise GitHub would say so only after it has built the compiler."""
    package, _, _ = target.removeprefix("//").partition(":")
    whole = package.endswith("...")
    folder = pinned.ROOT / "rattle" / package.removesuffix("...")
    return any(folder.rglob("BUILD.bazel")) if whole else (folder / "BUILD.bazel").is_file()


def find(*targets):
    """Ends with an error if a target's package doesn't exist."""
    for target in targets:
        if not is_there(target):
            name = target.partition(":")[0].removesuffix("/...").rpartition("/")[2]
            raise SystemExit(f"FAIL: rattle/ has no package for {target}\n  Look: git ls-files '*/{name}/*BUILD.bazel'")


def test(*words):
    if any(word.startswith("--checked-by=") and word != "--checked-by=main" for word in words):
        raise SystemExit("FAIL: only --checked-by=main can ask for a published compiler")
    ours = [word for word in words if word.startswith("--machine=") or word in ("--checked-by=main", TIMES, *BOTH_WAYS)]
    for_bazel = [word for word in words if word not in ours]
    for option in (TIMES, *BOTH_WAYS):
        if option in ours and len(words) > 1:
            named = f"--define={option.removeprefix('--').replace('-', '_')}"
            raise SystemExit(f"FAIL: {option} is for a full run on GitHub's machines\n  For named targets: {named}")
    if words and words[0] in BOTH_WAYS and not run("git", "symbolic-ref", "--short", "HEAD").startswith("trial/"):
        # On another branch its commit could get into main, which would then have a red run of all tests.
        begin = 'git switch -c trial/both-ways && git commit --allow-empty -m "Ask AnTT both ways"'
        raise SystemExit(f"FAIL: such a run needs a commit of its own on a branch trial/..., which never merges\n  Try: {begin}")
    if "--checked-by=main" in ours and not for_bazel:
        raise SystemExit("FAIL: main's compiler checks only the targets that you name")
    if for_bazel and all(word.startswith("-") for word in for_bazel):
        raise SystemExit("FAIL: a run with an option for Bazel is only for the targets that you name")
    find(*(word for word in words if not word.startswith("-")))
    fields = [name.replace("-", "_") + mark + value for name, mark, value in (it.removeprefix("--").partition("=") for it in ours)]
    passed, number, url, about = started("tests.yml", f"targets={' '.join(for_bazel)}", *fields)
    about += "".join(f", with {word}" for word in words if word.startswith("-"))
    with tempfile.TemporaryDirectory() as folder:
        download = ["gh", "run", "download", number, "--pattern", "part-[0-9]*", "--dir", folder]
        if passed:
            run(*download)
        else:  # it may have no results
            tried(*download)
        found, whole = tests.gathered(folder)
        if any(result["status"] == tests.NOT_RUN for result in found.values()) and (kept := by_the_last_job(number)):
            kept.extractall(Path(folder, tests.REST))
            found, whole = tests.gathered(folder)
        # The last job of a green run has run what the parts left for lack of AVX-512. If its results are gone, none is known.
        for result in found.values() if passed else ():
            if result["status"] == tests.NOT_RUN:
                result["status"] = "NO RESULT"
        files = Path(folder).rglob(fixed_compiler.REPORT)
        checked_by = [line for file in files for line in file.read_text(encoding="utf-8").splitlines()]
    jobs = "" if passed else failed_jobs(number)
    lines = verdict(passed, whole, found, about, lambda: failure(number), jobs)
    if "--checked-by=main" in ours and not checked_by:
        lines[0] = lines[0].replace("PASS", "FAIL", 1)
        checked_by = ["  The run doesn't say which compiler checked what, so this shows nothing"]
    lines += [f"  Again: {' '.join(['./dev test', *words])}", f"  All of it: {url}", *checked_by]
    print("\n".join(lines))
    return not lines[0].startswith("PASS")


def diff(target="//library/std"):
    """Says what the last commit's compiler makes of the target that main's doesn't. A difference is no failure."""
    find(target)
    passed, number, url, about = started("diff.yml", f"target={target}")
    if not passed:
        lines = [f"FAIL diff, {about}", *first_error(failure(number))]
        print("\n".join(lines) + f"\n  Again: ./dev diff {target}\n  All of it: {url}")
        return 1
    folder = pinned.state() / f"diff-{pinned.ROOT.name}"
    shutil.rmtree(folder, ignore_errors=True)
    run("gh", "run", "download", number, "--name", "difference", "--dir", str(folder))
    print((folder / "summary.txt").read_text(encoding="utf-8") + f"  All of it, {about}: {folder}")
    return 0
