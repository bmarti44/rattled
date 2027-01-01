#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Chooses what a large machine tests before a merge. The merge also waits for both independent rebuilds.

    before_a_merge.py wait    after comparing the compiler, wait for the first tests and the comparison of AnTT. Say `first=passed`
                              to the job if a merge may go on with that

It may only if the tests ran with the very AnTT that was compared. A machine that couldn't take that one compiles its own, and
nobody compares it. Then nothing here is red, and the merge waits for the whole run.

The set has each test that needs no proof, the proofs of the library and of the changed crates, and FIRST. It leaves the whole
compilers, and the crates that the job `arm64` proves, for later, and says so if one of them changed. A program that gets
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

TESTED = "Test what a merge waits for"
TAKEN = "Have Bazel take the AnTT that another job compares"  # skipped if there is none
KEPT = "Tell the job `same-compiler`"  # all three are steps of the job `test` in tests.yml
COMPARED = "Compare AnTT with the one that the tests run with"  # in macos-std, before taking the compiler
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
ALONE = "NO EARLY MERGE: the tests ran with an AnTT that their machine compiled, which nobody compared. `all tests` decides"
WORDS = "Programs ran as compiled before their proofs. The rest of the run tests the ones with a verdict"
CRATES = ("_library", "_binary")  # the names of their rules in rattle/bazel/rules.bzl
FOREIGN = ("_conditional_binary", "_hosted_binary")  # and those of programs that call foreign code
LEAST = 3500  # of all 5,136 tests, so that a mistake in finding those without a proof can't leave most of them for later
LATER = "later.json"  # the targets beside changed files that the set hasn't
# The set always proves these, as the library rests on them, and had them after 7 minutes in run 52448762800. So a test that
# needs no other proof is in it too.
SOON = {"//bazel:checked_logic", "//bazel:checked_linux_logic", "//library/core:core"}
LIBRARY = {f"//library/{name}:{name}" for name in ("access", "alloc", "core", "global", "heap", "os", "std")}


def without_proofs(graph):
    """The labels of the tests that need no proof but those of SOON, by Bazel's list of all steps."""
    labels = {target["id"]: target["label"] for target in graph["targets"]}
    actions = graph["actions"]
    makers = {output: number for number, action in enumerate(actions) for output in action.get("outputIds", [])}
    sets = {files["id"]: files for files in graph["depSetOfFiles"]}

    # What each step and each set of files leads to. A step comes after all that it needs, so none leads back to itself.
    proofs = (number for number, action in enumerate(actions) if action["mnemonic"] in PROOFS)
    known = {("step", number): True for number in proofs if labels[actions[number]["targetId"]] not in SOON}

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


def chosen(rules, elsewhere, free, files):
    """The labels of the set, and those beside changed files that it leaves for later, crates first.

    `elsewhere` has the crates that only the job `arm64` proves, `free` the tests that need no proof, and `files` what changed.
    """
    changed = packages_of(files, {label.split(":")[0] for label in {*rules, *elsewhere}})
    crates = {
        label
        for label, rule in rules.items()
        if rule["ruleClass"] in CRATES and (label in LIBRARY or label.split(":")[0] in changed)
    }
    found = (free | crates | set(FIRST)).difference(tests.COMPILERS, tests.LONG)
    # Settings and files are nothing to check, and our logic is checked with the library's crates, which are always in the set.
    left = [label for label in sorted({*rules, *elsewhere} - found) if label.split(":")[0] in changed]
    crates_left = [label for label in left if label in elsewhere or rules[label]["ruleClass"] in CRATES + FOREIGN]
    return sorted(found), crates_left + [label for label in left if label in rules and rules[label]["ruleClass"].endswith("_test")]


def steps_for(rules):
    """Bazel's list of all steps for these targets, if programs run before their proofs."""
    query = Path("query").resolve()
    query.write_text(f"deps(set({' '.join(rules)}))", encoding="utf-8")
    command = ["bazelisk", "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    # The options are as in the build, or Bazel would analyse it all again.
    command += [*EARLY, tests.PIPELINED, tests.TOGETHER, tests.ON_DEMAND, f"--query_file={query}"]
    return json.loads(subprocess.run(command, cwd=tests.RATTLE, check=True, stdout=subprocess.PIPE).stdout)


def choose(rules, base):
    if gone := {*FIRST, *LIBRARY, *SOON} - rules.keys():
        raise SystemExit(f"error: {min(gone)} is no target any more\n  Correct FIRST, LIBRARY or SOON beside tests.py")
    free = without_proofs(steps_for(rules))
    if len(free) < LEAST:
        raise SystemExit(f"error: only {len(free)} tests need no proof, not {LEAST}\n  Correct without_proofs beside tests.py")
    elsewhere = tests.query(f"kind('^({'|'.join(CRATES)}) rule$', {' + '.join(tests.OTHER_TARGETS)})")
    found, later = chosen(rules, elsewhere, free, changed_since(base))
    Path(LATER).write_text(json.dumps(later), encoding="utf-8")
    print(f"Before a merge: {len(found)} of {len(rules)} targets, since {base}", flush=True)
    return found


def said(found, later):
    """What the results show, and what they leave open."""
    first, *bad = tests.report(found)
    lines = [first, WORDS, *bad]
    if any(result["status"] == tests.NOT_RUN for result in found.values()):
        lines.append("Tests that need AVX-512 were only built here, since this machine lacks it. The job `all tests` runs them")
    if later:
        lines.append("NOT CHECKED YET, though files beside them changed. The rest of the run does these:")
        lines += [f"- `{label}`" for label in later]
    return lines


def ask(*words):
    return subprocess.run(["gh", *words], check=True, stdout=subprocess.PIPE, text=True).stdout


def outcome(jobs, name, step):
    """A missing step can still run unless the job has ended. Only an explicit success will count."""
    job = next((it for it in jobs if it["name"] == name), {})
    steps = {it["name"]: it["conclusion"] for it in job.get("steps", [])}
    end = steps.get(step)
    if job.get("status") == "completed" and not end:
        end = f"{job['conclusion']} before it had results"
    return end, steps


def wait(minutes=80, every=30):
    """The results of the set, what it leaves for later and whether the tests had the AnTT that was compared, once this attempt
    has all that. Or what went wrong."""
    run = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    jobs = f"{run}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']}/jobs?per_page=100"
    waiting = "test"
    for turn in range(minutes * 60 // every):
        try:
            found = json.loads(ask("api", jobs))["jobs"]
        except subprocess.CalledProcessError:  # GitHub doesn't always answer
            found = []
        end, steps = outcome(found, "test (1)", KEPT)
        if end not in (None, "success"):
            return f"the job `test` ended with: {end}"
        checked, _ = outcome(found, "macos-std", COMPARED)
        if checked not in (None, "success"):
            return f"the comparison of AnTT in `macos-std` ended with: {checked}"
        waiting = "test" if not end else "macos-std"
        status = steps.get(TESTED)
        # A failed test already rules out a merge, even if the other machine is still in the queue.
        if end == "success" and (checked == "success" or status not in (None, "success")):
            status = status or "not finished"
            print(f"test: {status}, after {turn * every / 60:.1f} minutes here", flush=True)
            # The upload may contain only the measurements if choosing the targets failed.
            try:
                ask("run", "download", os.environ["GITHUB_RUN_ID"], "--name=first", "--dir=first")
                results, later = (json.loads(Path("first", name).read_text(encoding="utf-8")) for name in ("first.json", LATER))
            except (OSError, ValueError, subprocess.CalledProcessError):
                return f"the job `test` reported {status}, but its first results could not be read"
            if (
                not isinstance(results, dict)
                or not results
                or not all(isinstance(it, dict) and isinstance(it.get("status"), str) for it in results.values())
                or not isinstance(later, list)
                or not all(isinstance(label, str) for label in later)
            ):
                return f"the job `test` reported {status}, but its first results were incomplete"
            # The upload also runs on failure. The step can fail after it writes the results, while recording the proofs.
            if status != "success":
                results[TESTED] = {"status": f"STEP {status.upper()}"}
            return results, later, steps.get(TAKEN) == "success"
        time.sleep(every)
    return f"no result after {minutes} minutes of the job `{waiting}`"


def main():
    if isinstance(kept := wait(), str):
        return f"error: {kept}\n  Read that job's log"
    *kept, compared = kept
    lines = said(*kept)
    red = lines[0].startswith("FAIL")
    if not compared:
        lines.append(ALONE)
    elif not red and (output := os.environ.get("GITHUB_OUTPUT")):
        with open(output, "a", encoding="utf-8") as file:
            file.write("first=passed\n")
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
    return red


if __name__ == "__main__":
    sys.exit(main() if sys.argv[1:] == ["wait"] else __doc__)
