"""Merges a pull request, if it keeps the rules that a pull request can't be trusted to check itself.

Someone other than its author reads the change against INTENT.md, and comments for the exact commit:

    Intent: yes, goal 2 (COMMIT)
    Judge: Astra, why it is right (COMMIT)      only if it changes what judges changes
"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

import pinned

# What decides whether a change passes. A pull request that changes it needs a judge's word.
JUDGES = re.compile(r"dev$|tools/dev/|\.github/|INTENT\.md$")


def run(*command, folder=pinned.ROOT):
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


def refusals(pull, comments, contains_main, main_has_checks):
    """Why it can't be merged, if anything."""
    commit = pull["headRefOid"]
    files = [file["path"] for file in pull["files"]]
    said = "\n".join(comments)
    named = r"\(" + commit[:9] + r"[0-9a-f]*\)"
    if pull["state"] != "OPEN" or pull["isDraft"] or pull["baseRefName"] != "main":
        yield "it isn't an open pull request into main"
    if not contains_main:
        yield "it doesn't contain the newest main. Merge main into it"
    if "INTENT.md" in files and main_has_checks:
        yield "it changes INTENT.md, which only the owner does"
    if not re.search(rf"^Intent: yes, goal \d.*{named}", said, re.MULTILINE):
        yield f"no comment says 'Intent: yes, goal N ({commit[:9]})'"
    if main_has_checks and any(map(JUDGES.match, files)) and not re.search(rf"^Judge: .*{named}", said, re.MULTILINE):
        yield f"it changes what judges changes, and no comment says 'Judge: WHO, WHY ({commit[:9]})'"
    states = {check.get("conclusion") or check.get("state") or "PENDING" for check in pull["statusCheckRollup"]}
    if not states or not states <= {"SUCCESS", "SKIPPED", "NEUTRAL"}:
        yield f"its checks on GitHub say {', '.join(sorted(states)) or 'nothing'}"


def main(number):
    fields = "headRefOid,state,isDraft,baseRefName,files,statusCheckRollup,comments"
    pull = json.loads(run("gh", "pr", "view", number, "--json", fields))
    commit = pull["headRefOid"]
    run("git", "fetch", "--quiet", "origin", "main", f"pull/{number}/head")
    contains_main = not subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", commit], cwd=pinned.ROOT).returncode
    main_has_checks = bool(run("git", "ls-tree", "origin/main", "--", "tools/dev/check.py"))
    # Only the owner's account and its agents can speak for a pull request.
    comments = [c["body"] for c in pull["comments"] if c["authorAssociation"] == "OWNER"]
    if found := list(refusals(pull, comments, contains_main, main_has_checks)):
        print(f"FAIL merge of {number}\n" + "\n".join(f"  {reason}" for reason in found))
        return 1
    if main_has_checks:
        # main's copy of the rules, on the commit that is merged. Its tests ran on GitHub, where a
        # stranger's code can do no harm.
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
    run("gh", "pr", "merge", number, "--squash", "--match-head-commit", commit, "--delete-branch")
    run("git", "fetch", "--quiet", "origin", "main")
    print(f"PASS merge of {number}, at {commit[:9]}")
    return 0
