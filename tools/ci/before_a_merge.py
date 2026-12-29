#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Chooses what the run of all tests does first, on a large machine. A merge waits only for that.

    before_a_merge.py wait    in the job `before a merge`: waits for the results of that set, and says whether all are good

The set has each test that needs no proof, the proofs of the changed crates and of the library, and FIRST. A program that gets
a verdict runs here before that is there: //tests/before_proofs compiles it, and its file can differ from the verdict's. The
rest of the run does all targets as if there had been no set, and tests the proved programs. So the set leaves nothing out.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import tests

KEPT = "Tell the job before-a-merge"  # a step of the job `test` in tests.yml
EARLY = ("--define=programs=early", "--norun_validations", "--output_groups=own_proofs")
# The steps that check a proof, as rattle/bazel/proofs.bzl names them.
PROOFS = {f"Rattle{step}" for step in ("Contracts", "Logic", "Theorem", "Typing", "Verdict")}
# Of the compiler's proofs, these were red most often.
FIRST = (
    "//compiler/backend/runtime/theory:runtime_theory_test",
    "//compiler/backend/runtime:runtime_test",
    "//compiler/backend/build/plain:plain_build_test",
    "//compiler/backend/runtime/routines:runtime_routines_test",
    "//compiler/backend/codegen:codegen_test",
    "//compiler/backend/codegen/common/linking:x64_linking_test",
)
WORDS = "Programs ran as compiled before their proofs. The rest of the run tests the ones with a verdict"
LEAST = 3500  # of all 5,136 tests, so that a mistake in finding those without a proof can't leave most of them for later
LIBRARY = {f"//library/{name}:{name}" for name in ("access", "alloc", "core", "global", "heap", "os", "std")}


def without_proofs(graph):
    """The labels of the tests that run without any step that checks a proof, by Bazel's list of all steps."""
    labels = {target["id"]: target["label"] for target in graph["targets"]}
    actions = graph["actions"]
    makers = {output: number for number, action in enumerate(actions) for output in action.get("outputIds", [])}
    sets = {files["id"]: files for files in graph["depSetOfFiles"]}

    # What each step and each set of files leads to. A step comes after all that it needs, so none leads back to itself.
    known = {("step", number): True for number, action in enumerate(actions) if action["mnemonic"] in PROOFS}

    def below(node):
        kind, number = node
        if kind == "step":
            return [("set", files) for files in actions[number].get("inputDepSetIds", [])]
        files = sets[number]
        steps = [("step", makers[file]) for file in files.get("directArtifactIds", []) if file in makers]
        return steps + [("set", more) for more in files.get("transitiveDepSetIds", [])]

    def needs_proof(start):
        waiting = [start]
        while waiting:
            node = waiting[-1]
            if node not in known:
                nodes = below(node)
                if left := [it for it in nodes if it not in known]:
                    waiting += left
                    continue
                known[node] = any(known[it] for it in nodes)
            waiting.pop()
        return known[start]

    free, proved = set(), set()
    for number, action in enumerate(actions):
        if action["mnemonic"] == "TestRunner":
            (proved if needs_proof(("step", number)) else free).add(labels[action["targetId"]])
    return free - proved  # a test may have several such steps


def changed_since(base):
    command = ["git", "diff", "--name-only", "-z", f"{base}...HEAD"]
    return subprocess.run(command, cwd=tests.RATTLE.parent, check=True, stdout=subprocess.PIPE, text=True).stdout.split("\0")[:-1]


def packages_of(files, packages):
    """The nearest of these packages, like //library/std, above each file."""
    found = set()
    for file in files:
        folder = Path(file).parent
        while folder.parts[:1] == ("rattle",):
            package = "//" + "/".join(folder.parts[1:])
            if package in packages:
                found.add(package)
                break
            folder = folder.parent
    return found


def chosen(rules, free, files):
    """The labels of the set, given those of the tests that need no proof, and the changed files."""
    changed = packages_of(files, {label.split(":")[0] for label in rules})
    crates = {
        label
        for label, rule in rules.items()
        if rule["ruleClass"] in ("_library", "_binary") and (label in LIBRARY or label.split(":")[0] in changed)
    }
    return sorted((free | crates | set(FIRST)).difference(tests.COMPILERS, tests.LONG))


def steps_for(rules):
    """Bazel's list of all steps for these targets, if programs run before their proofs."""
    query = Path("query").resolve()
    query.write_text(f"deps(set({' '.join(rules)}))", encoding="utf-8")
    command = ["bazelisk", "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    command += [*EARLY, f"--query_file={query}"]
    return json.loads(subprocess.run(command, cwd=tests.RATTLE, check=True, stdout=subprocess.PIPE).stdout)


def choose(rules, base):
    if gone := {*FIRST, *LIBRARY} - rules.keys():
        raise SystemExit(f"error: {min(gone)} is no target any more\n  Correct FIRST or LIBRARY in tools/ci/before_a_merge.py")
    free = without_proofs(steps_for(rules))
    if len(free) < LEAST:
        raise SystemExit(f"error: only {len(free)} tests need no proof, not {LEAST}\n  Correct without_proofs beside tests.py")
    found = chosen(rules, free, changed_since(base))
    print(f"Before a merge: {len(found)} of {len(rules)} targets, since {base}", flush=True)
    return found


def ask(*words):
    return subprocess.run(["gh", *words], check=True, stdout=subprocess.PIPE, text=True).stdout


def wait(minutes=80, every=30):
    """The results of the set, once the job `test` of this attempt has kept them, or None if that ended without any."""
    run = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    jobs = f"{run}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']}/jobs?per_page=100"
    for _ in range(minutes * 60 // every):
        try:
            job = next((it for it in json.loads(ask("api", jobs))["jobs"] if it["name"].startswith("test (")), {"steps": []})
        except subprocess.CalledProcessError:  # GitHub doesn't always answer
            job = {"steps": []}
        kept = next((step for step in job["steps"] if step["name"] == KEPT), {"status": ""})
        if kept["status"] == "completed":
            if kept["conclusion"] != "success":
                return None
            ask("run", "download", os.environ["GITHUB_RUN_ID"], "--name=first", "--dir=first")
            return json.loads(Path("first/first.json").read_text(encoding="utf-8"))
        if job.get("status") == "completed":
            return None
        time.sleep(every)
    return None


def main():
    if not (found := wait()):
        return "error: the job `test` gave no results of what a merge waits for\n  Read its log"
    lines = tests.report(found)
    print("\n".join([lines[0], WORDS, *lines[1:]]))
    return lines[0].startswith("FAIL")


if __name__ == "__main__":
    sys.exit(main() if sys.argv[1:] == ["wait"] else __doc__)
