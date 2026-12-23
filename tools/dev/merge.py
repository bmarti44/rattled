"""Moves main to a branch's last commit, if that commit keeps the rules that a change can't check itself.

What was tested is what goes in, commit for commit. GitHub makes no commit of its own, since those
carry the account's private address.

Someone other than its author reads the change against INTENT.md, and comments on the commit:

    Intent: yes, goal 2
    Judge: yes, Astra, REASON      only if it changes what judges changes

The last such line counts, so a later no stops it.
"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

import pinned

REPOSITORY = "bmarti44/rattled"
# What decides whether a change passes. A change to it needs a judge's word.
JUDGES = re.compile(r"dev$|tools/(?!dev/lessons\.json$)|\.github/")


def run(*command):
    done = subprocess.run(command, cwd=pinned.ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"FAIL {' '.join(command)}\n{done.stderr.strip()}")
    return done.stdout


def refusals(contains_main, files, comments, checks):
    """Why the commit can't go in, if anything. `checks` has the name and GitHub's conclusion of each check."""
    said = dict(re.findall(r"^(Intent|Judge): (.*)$", "\n".join(comments), re.MULTILINE))
    if not contains_main:
        yield "it doesn't contain the newest main. Rebase it"
    if "INTENT.md" in files:
        yield "it changes INTENT.md, which only the owner does"
    if not re.match(r"yes, goal \d", said.get("Intent", "")):
        yield "the last word on its intent isn't 'Intent: yes, goal N', in a comment on the commit"
    if any(map(JUDGES.match, files)) and not re.match(r"yes, \w", said.get("Judge", "")):
        yield "it changes what judges changes, and the last judge's word on it isn't 'Judge: yes, WHO, REASON'"
    if "check" not in [name for name, _ in checks]:
        yield "GitHub hasn't checked it. Push the branch"
    for name, conclusion in checks:
        # Another job may have nothing to do for a change.
        if conclusion != "success" and (name == "check" or conclusion != "skipped"):
            yield f"on GitHub, {name} says {conclusion or 'nothing yet'}"


def move_main(branch, commit):
    """Moves main to the commit and deletes the branch. If the branch has moved on, it does neither, or that work would be lost."""
    lease = f"--force-with-lease=refs/heads/{branch}:{commit}"
    run("git", "push", "--quiet", "--atomic", lease, "origin", f"{commit}:refs/heads/main", f":refs/heads/{branch}")


def main(branch):
    run("git", "fetch", "--quiet", "origin", "main", branch)
    commit = run("git", "rev-parse", f"origin/{branch}").strip()
    contains_main = not subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", commit], cwd=pinned.ROOT).returncode
    files = run("git", "diff", "-z", "--name-only", "--no-renames", f"origin/main...{commit}").split("\0")
    about = f"repos/{REPOSITORY}/commits/{commit}"
    # Only the owner's account and its agents can speak for a change.
    comments = [
        c["body"] for c in json.loads(run("gh", "api", f"{about}/comments?per_page=100")) if c["author_association"] == "OWNER"
    ]
    # As pairs, since jobs of two workflows can share a name.
    checks = [(c["name"], c["conclusion"]) for c in json.loads(run("gh", "api", f"{about}/check-runs?per_page=100"))["check_runs"]]
    if found := list(refusals(contains_main, files, comments, checks)):
        print(f"FAIL merge of {branch}, at {commit[:9]}\n" + "\n".join(f"  {reason}" for reason in found))
        return 1
    # main's copy of the rules. Its tests ran on GitHub, where a stranger's code can do no harm.
    with tempfile.TemporaryDirectory() as scratch:
        judge, judged = Path(scratch) / "main", Path(scratch) / "change"
        try:
            run("git", "worktree", "add", "--detach", str(judge), "origin/main")
            run("git", "worktree", "add", "--detach", str(judged), commit)
            if subprocess.run(["python3", "-B", str(judge / "tools/dev/check.py"), str(judged), "--rules"]).returncode:
                return 1
        finally:
            for folder in (judge, judged):
                subprocess.run(["git", "worktree", "remove", "--force", str(folder)], cwd=pinned.ROOT, capture_output=True)
    move_main(branch, commit)
    print(f"PASS merge of {branch}, at {commit[:9]}")
    return 0
