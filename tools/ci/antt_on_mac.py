#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Whether AnTT's test programs have passed on a Mac like this one with the sources of this commit. Then macos.yml doesn't run
them again on a branch.

    antt_on_mac.py key           prints a hash of what decides which tests run and what counts as passed, here
    antt_on_mac.py find PARTS    prints the run in which all parts passed with the same, and fails if there is none

The hash covers antt/, the scripts, the jobs of macos.yml that build and run the programs, and the version of GitHub's image,
which has macOS and Xcode's tools. Each part that passed leaves an empty artifact with the hash in its name. Nothing checks it
again, so `find` believes only what GitHub says: that the run is one of macos.yml itself, started by hand or by the clock,
that its commit has the same sources, and that all parts ended well. It needs GH_TOKEN and GITHUB_REPOSITORY.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import earlier

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW, BUILDS, RUNS = ".github/workflows/macos.yml", "antt-build", "antt-tests"
SCRIPTS = "rattle/targets/aarch64-macos/tests/"
READS = ("antt", f"{SCRIPTS}antt.sh", f"{SCRIPTS}shell.sh", "tools/ci/antt_on_mac.py")


def said(*command):
    return subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def sources(commit):
    """The hashes that git has of what these jobs read in a commit, and the text of the jobs."""
    lines = said("git", "ls-tree", commit, "--", *READS).splitlines()
    if len(lines) != len(READS):
        raise ValueError(f"{commit} lacks one of {', '.join(READS)}")
    jobs = said("git", "show", f"{commit}:{WORKFLOW}")
    for name in (BUILDS, RUNS):
        found = re.findall(rf"^  {name}:\n((?:    .*\n|\n)+)", jobs, re.MULTILINE)
        if len(found) != 1:
            raise ValueError(f"{commit} has no job {name} in {WORKFLOW}")
        lines.append(found[0].rstrip())
    return "\n".join(lines)


def key(commit, image):
    return hashlib.sha256(f"{image}\n{sources(commit)}".encode()).hexdigest()[:16]


def image():
    """GitHub sets these two. Its image has one version of macOS and of each of its tools."""
    return f"{os.environ['ImageOS']} {os.environ['ImageVersion']}"  # noqa: SIM112


def why_not(run, wanted, parts):
    """Why this run doesn't show that all parts passed with these sources, or None."""
    about = json.loads(earlier.get(f"runs/{run}"))
    if about["path"].partition("@")[0] != WORKFLOW or about["event"] not in ("workflow_dispatch", "schedule"):
        return f"it is no run of {WORKFLOW} that was started by hand or by the clock"
    if about["head_repository"]["id"] != about["repository"]["id"]:
        return "it belongs to another repository"
    said("git", "fetch", "--quiet", "--depth=1", "origin", about["head_sha"])
    if key(about["head_sha"], image()) != wanted:
        return "its commit has other sources"
    left = {it["name"] for it in json.loads(earlier.get(f"runs/{run}/artifacts?per_page=100"))["artifacts"]}
    if lacks := [part for part in range(1, parts + 1) if f"antt-on-mac-{wanted}-{part}" not in left]:
        return f"part {lacks[0]} didn't note that it passed on such a Mac"
    ended = {it["name"]: it["conclusion"] for it in json.loads(earlier.get(f"runs/{run}/jobs?per_page=100"))["jobs"]}
    ended = {name: how for name, how in ended.items() if name.startswith((BUILDS, RUNS))}
    if ended != dict.fromkeys([BUILDS, *(f"{RUNS} ({part})" for part in range(1, parts + 1))], "success"):
        return f"not all its parts ended well: {ended}"
    return None


def find(parts):
    wanted = key("HEAD", image())
    for artifact in earlier.artifacts(f"antt-on-mac-{wanted}-1"):
        run = artifact["workflow_run"]["id"]
        if not (why := why_not(run, wanted, parts)):
            earlier.tell(f"AnTT's test programs passed with the same sources in run {run}, so they don't run again")
            return None
        print(f"Run {run} doesn't count: {why}", flush=True)
    return "AnTT's test programs haven't passed yet with these sources on such a Mac"


if __name__ == "__main__":
    if sys.argv[1:] == ["key"]:
        print(key("HEAD", image()))
    else:
        sys.exit(find(int(sys.argv[2])) if sys.argv[1:2] == ["find"] and len(sys.argv) == 3 else __doc__)
