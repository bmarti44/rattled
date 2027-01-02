#!/usr/bin/env python3
"""Runs upstream's Bazel tests, or one part of them, and records a result for each.

    tests.py PART PARTS [--OPTION...] [TARGET...]    writes results-PART-of-PARTS.json
    tests.py rest FOLDER                             runs the tests that all these parts left, for lack of AVX-512
    tests.py list PARTS [--OPTION...]                writes targets-of-PARTS.json: what each part of a full run has to run
    tests.py counted FOLDER LIST                     fails unless the parts with these results ran just that, and all is good

Bazel's query finds all tests of the targets, by default //..., so none can be forgotten, not even
those marked `manual`, which `//...` skips. If no target is named, only OTHER_TARGETS and ONLY_ARM64 are
left out, since they need an option or another machine, and WEEKLY, which another workflow runs. It also
finds all else that upstream's two commands for tests build, since only a build checks the proofs of some
crates. What has no result, such as a test
whose program didn't build, has failed. Options are for Bazel: --norun_validations leaves out the proofs
that no proved program or library rests on, such as those of a program's own tests.
"""

import contextlib
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from itertools import groupby, starmap
from pathlib import Path
from urllib.parse import unquote, urlparse

import balance
import fixed_compiler
import kept_proofs
import pace
import proof_costs
import sandboxes
import variant_shards
from measure import TIMES

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
# About how long a test takes with what it needs built, by Bazel's time limit for it.
WEIGHT = {"short": 1, "moderate": 3, "long": 10, "eternal": 60}
# Give each of these a part of its own before sharing the longest test. Proving a whole compiler takes one of GitHub's
# machines about two hours and 71 GB of disk.
COMPILERS = tuple(f"//compiler/cli/{name}:{name}" for name in ("bootstrap", "rattle", "verified"))
VARIANTS = "//tests/programs:variants_test"
OTHER_MODULE = "//tests/verdict:other_module_test"
SELF_TEST = "//compiler/cli/verified/tests:compiles_itself_test"
# These two need the individual .oantt files. A copy in build/checked contains only the step's results.
NAMES = "//tests/verdict:names_test"
NEED_MODULES = {VARIANTS, NAMES}
COMMAND, FIRST_PROGRAM, PROGRAMS = (f"//tests/verdict:{name}_test" for name in ("command", "first_program", "programs"))
LONG = (VARIANTS, COMMAND, FIRST_PROGRAM, OTHER_MODULE, PROGRAMS)
# These parts share the longest test, and one of them also runs `NAMES`. They prove the library themselves, for the other parts
# too (shares.py), and take no proof from another. So beside those they only get what needs no proof of the compiler and no crate
# that others hand over. In the first division that is the folders below BESIDE. Once the speeds are known, Bazel's graph says it
# for each program (`lacking`), and whole verdict tests are among them: each builds all that it needs in a clone of its own. Those
# and the longest test reserve more memory than these machines have to give. So Bazel runs one at a time, and nothing beside it.
VARIANTS_PARTS, BESIDE = (4, 7, 9, 10), "//tests/library/"
# Building the large programs of this folder reserves more memory than GitHub's machines have, so nothing runs beside it for about
# 28 minutes. In a run that shares, its part does that while the others prove their shares (shares.py).
LONELY, LONELY_PART = "//tests/config", 11
# These don't move to a machine that is ready earlier. Part 11 builds the first before all tests. With the second a machine had 26
# to 29 GiB in memory and swap in five runs, and parts 1 to 3 have only 32 in all, since they need the disk (tests.yml).
STAY = (f"{LONELY}:large_code", "//tests/ffi/large_values:")
# What a folder of tests costs with all that only it needs, in processor seconds of run 53114260998 on an EPYC 9V74, or one of the
# tests above, and a quarter of VARIANTS. A compiler has all else that its part did. What lets nothing run beside it counts for all
# processors. A wrong number only makes a run longer. A folder that isn't in the file has cost about OTHERS.
COSTS = Path(__file__).with_name("folders.json")
OTHERS = 13
SHARING = "--define=checked=run"  # with this, parts hand each other proofs before their tests (shares.py)
# A part without one of those begins with about START of contracts and logic that other parts make too. A folder from LARGE on
# goes where there is most room. All others stay in the order of their names, since neighbors often need the same crates.
START, LARGE = 800, 400
# A few tests need a processor with these parts of AVX-512, which not all of GitHub's machines have.
AVX512 = {f"avx512{part}" for part in ("f", "bw", "cd", "dq", "vl", "vbmi", "_vbmi2", "_vnni", "_vpopcntdq")}
NOT_RUN = "BUILT (no AVX-512 to run it)"
REST = "part-rest"  # where the last job of a full run keeps the results of those that it ran itself
# For Bazel when it has everything to do on one large machine. By itself it runs as many steps as there are processors and hands
# out two thirds of the memory, to the first step that fits. So the compiler's large proofs, which others wait for, would come
# last. Together the steps take about half of the memory that they reserve: 176 of 290 GB in run 52406058695, all else included.
# The option after those has the profile name what each step wrote, since many steps of one target look alike without that. With
# TOGETHER, one step checks a test program and makes the executables of its variants too, and twins.py compares them with those
# of separate steps.
#
# With PIPELINED a Rust crate needs only the metadata of those below it. That takes some more steps, for which only such a machine
# has room. It changes the libraries, but AnTT's program came out with the same bytes.
PIPELINED = "--@rules_rust//rust/settings:pipelined_compilation=True"
TOGETHER = "--define=twins=together"
# In a large run Bazel starts every test itself. Let it make the links in the sandbox or when a local step asks for them.
# In run 52473874447 it spent 53 overlapping step minutes making links outside the sandboxes too.
ON_DEMAND = "--nobuild_runfile_links"
SHARES = Path(__file__).with_name("shares.json")  # the crates whose steps those parts hand each other
EVERYTHING = (
    PIPELINED,
    ON_DEMAND,
    "--jobs=HOST_CPUS*2",
    "--local_resources=cpu=HOST_CPUS*2",
    "--local_resources=memory=HOST_RAM*1.5",
    "--experimental_profile_include_primary_output",
    TOGETHER,
)
# These crates hold only in a compiler for ARM64, and all but the first only in one for one of its systems. The job `arm64`
# of tests.yml proves them, in each run of all tests.
OTHER_TARGETS = (
    "//targets/cpu/arm64/...",
    "//targets/aarch64-linux/answers/...",
    "//targets/aarch64-linux/backed/...",
    "//targets/aarch64-linux/kernel/...",
    "//targets/aarch64-linux/routines/...",
    "//targets/aarch64-linux/serving/...",
    "//targets/aarch64-linux/start/...",
    "//targets/aarch64-linux/join/...",
    "//targets/aarch64-linux/program/...",
    "//targets/aarch64-linux/alone/...",
    "//targets/aarch64-linux/threads/...",
    "//targets/aarch64-linux/verified/...",
    "//targets/aarch64-linux/thread_calls/...",
    "//targets/os/linux/process/...",
    "//targets/os/linux/threads/...",
    "//targets/os/linux/loads/...",
    "//targets/os/linux/loaded/...",
    "//targets/os/macos/macho/reads/...",
    "//targets/os/macos/threads/...",
    "//targets/aarch64-macos/hosted/...",
    "//targets/aarch64-macos/join/...",
    "//targets/aarch64-macos/loaded/...",
    "//targets/aarch64-macos/program/...",
    "//targets/aarch64-macos/routines/...",
    "//targets/aarch64-macos/thread_calls/...",
    "//targets/aarch64-macos/threads/...",
    "//targets/aarch64-macos/verified/...",
)
# These run only on an ARM64 machine, and Bazel refuses them on another. The workflow ARM64 Linux has them. It takes only
# tests, so anything else that needs such a machine stays in the list here, where Bazel says that it can't build it.
ONLY_ARM64 = "kind('_test rule$', attr(target_compatible_with, 'cpu:aarch64', //...))"
# This one takes eleven minutes, and `kept_test` has the most important of its cases. The workflow macOS runs it each week and
# before each release, and ARM64 Linux before each release, without its small disks if the machine allows none.
WEEKLY = ("//tests/release:kept_in_full_test",)


def query(expression, *options, check=True):
    # In a file, since Linux takes at most 128 KiB in one argument, and the labels below //tests alone are 315.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as file:
        file.write(expression)
        file.flush()
        command = ["bazelisk", "query", "--noshow_progress", *options, f"--query_file={file.name}"]
        return subprocess.run(command, cwd=RATTLE, check=check, stdout=subprocess.PIPE, text=True).stdout.splitlines()


def all_targets(targets):
    """Bazel's rule for each target, by its label."""
    named = f"set({' '.join(target for target in targets if not target.endswith(('...', ':all', ':*', ':all-targets')))})"
    # Like Bazel, this passes over a manual target unless it is named. A group has nothing of its own to build.
    skipped = f"attr(tags, '\\bmanual\\b', $wanted) + kind('^(filegroup|alias) ', $wanted) except {named}"
    chosen = f"tests($wanted) + (kind(' rule$', $wanted) except ({skipped}) except kind('^test_suite ', $wanted))"
    # It would be too long for a command with a list of hundreds of targets in each place.
    wanted = f"set({' '.join(targets)})" if targets else "//..."
    chosen = f"let wanted = {wanted} in {chosen}"
    if not targets:
        chosen += " + labels(srcs, //compiler:verdicts)"  # upstream's second command, and some are in nothing else
        # At the very end, since a test_suite may name some of these, and `tests` takes all that one names.
        chosen = f"({chosen}) except ({' + '.join([*OTHER_TARGETS, ONLY_ARM64, *WEEKLY])})"
    rules = [json.loads(line)["rule"] for line in query(chosen, "--output=streamed_jsonproto")]
    return {rule["name"]: rule for rule in sorted(rules, key=lambda rule: rule["name"])}


def value(rule, name):
    found = next((attribute for attribute in rule["attribute"] if attribute["name"] == name), {})
    return found.get("stringValue") or found.get("stringListValue", [])


def hoped(rule, processor):
    """A target's status if all goes well on a processor with these features. It is PASSED for a test that can run."""
    if not rule["ruleClass"].endswith("_test"):  # as Bazel wants the name of each kind of test to end
        return "BUILT"
    return NOT_RUN if "needs_processor" in value(rule, "tags") and not processor >= AVX512 else "PASSED"


def users(labels):
    """The labels that need each whole compiler. Bazel proves it for each of them, even for a test that only runs it."""
    return {compiler: labels & set(query(f"rdeps(//..., {compiler})")) for compiler in COMPILERS}


def compilers_below(labels):
    """The whole compilers that these need, by one query of only what lies below them."""
    return query(f"set({' '.join(COMPILERS)}) intersect deps(set({' '.join(labels)}))")


def through():
    """What a test can use and a full run doesn't name, such as a group of files, an alias or a program marked `manual`."""
    used = "kind('^(filegroup|alias) ', //...) + attr(tags, '\\bmanual\\b', kind(' rule$', //...))"
    return (json.loads(line)["rule"] for line in query(used, "--output=streamed_jsonproto"))


def groups(labels, needed, parts, sharing):
    """The labels of each part of a full run, where `needed` has those that need each whole compiler.

    If the parts don't share proofs, one that proves a whole compiler gets nothing else. In run 52768169404 part 2 filled 73 GB
    that way, and in run 52930074350, with more folders, all 82 GB of its machine.
    """
    if parts == 1:
        return [sorted(labels)]
    # Rerunning the compiler turns off proof sharing. Use the first attempt's layout even then.
    if os.environ.get("RESTORED_DIVISION"):
        sharing = True
    fixed = [*needed.values(), set(), {COMMAND}, {FIRST_PROGRAM}, {OTHER_MODULE, NAMES}, {PROGRAMS}, set(), set()]
    fixed.append({label for label in labels if label.split(":")[0] == LONELY})  # LONELY_PART
    if parts <= len(fixed):
        raise SystemExit(f"error: {parts} parts are too few, since {len(fixed)} go to what takes a machine of its own")
    found = [sorted(its.difference(*fixed[number:])) for number, its in enumerate(fixed, 1)]
    found += [[] for _ in range(parts - len(fixed))]
    costs = json.loads(COSTS.read_text(encoding="utf-8"))
    load = {
        part: START + sum(costs.get(label, 0) for label in its)
        for part, its in enumerate(found, 1)
        if sharing or part > len(needed)
    }
    for part in VARIANTS_PARTS:
        load[part] += costs.get(VARIANTS, 0)
    load[LONELY_PART] = START if sharing else costs.get(LONELY, OTHERS)
    rest = sorted(set(labels).difference({VARIANTS}, *fixed))
    folders = {name: list(its) for name, its in groupby(rest, key=lambda label: label.split(":")[0])}
    prices = {name: costs.get(name, OTHERS) for name in folders}
    places = distribute(prices, load.copy(), dict.fromkeys(load, 1))
    times = pace.times(parts) if sharing else {}
    if parts == 17 and isinstance(labels, dict) and all(labels.values()):
        initial = finish(found, places, folders)
        if len(times.keys() - set(VARIANTS_PARTS)) >= 2 and any(balance.machine(value)[0] for value in times.values()):
            pinned = {label for label in labels if label.startswith(STAY)}.union(NEED_MODULES, *needed.values())
            return balance.divide(labels, initial, times, pinned, through(), VARIANTS_PARTS, lacking(labels))
        return initial
    times = {p: rate for p, value in times.items() if (rate := balance.machine(value)[0])}
    active = times.keys() - set(VARIANTS_PARTS)
    if len(active) >= 2:
        # Without Bazel's graph, keep the four library jobs exactly as they are. They take nothing from the other parts. Move
        # only ordinary folders, after each machine has proved its share. The whole compilers, long tests and large build stay put.
        # Most folders that need proofs of the compiler are below //compiler and //tools. Fill the whole compilers'
        # machines first, then the parts without a long test or build. That keeps these proofs on fewer machines.
        order = sorted(prices, key=lambda name: not name.startswith(("//compiler/", "//tools/")))
        moving = {name: prices[name] for name in order if places[name] in active}
        # On a 9V74 a share took about 3,200 processor seconds in run 53146121848, including START. Building the
        # large programs took about nine minutes longer with all four processors reserved.
        machines = sorted(load, key=lambda p: len(needed) < p <= LONELY_PART)
        work = {p: load[p] - START + 3200 for p in machines if p in active}
        if LONELY_PART in work:
            work[LONELY_PART] += 2150
        proposed = distribute(moving, work, times)
        # Allow four seconds per job to report and read the speeds, on four processors per machine.
        saved = sum(price * (times[places[name]] - times[proposed[name]]) for name, price in moving.items()) / 100
        if saved > 4 * 4 * (parts + 1):
            places.update(proposed)
    return finish(found, places, folders)


def lacking(labels):
    """The crates that VARIANTS_PARTS would prove for a single test, as nobody hands them any: the compiler's and others'."""
    shared = {label for group in json.loads(SHARES.read_text(encoding="utf-8")) for label in group}
    return {label for label in labels if label.startswith("//compiler")} | {it for it in shared if not it.startswith("//library/")}


def finish(found, places, folders):
    for name, part in places.items():
        found[part - 1] += folders[name]
    for part in VARIANTS_PARTS:
        found[part - 1].append(VARIANTS)
    return found


def distribute(prices, load, times):
    """Place whole folders. A machine takes times[part] units of time per unit of work."""
    places = {}

    def takes(part, name):
        return part not in VARIANTS_PARTS or name.startswith(BESIDE)

    def add(part, name):
        places[name] = part
        load[part] += prices[name]

    def end(part):
        return load[part] * times[part]

    for name in sorted(prices, key=lambda name: (-prices[name], name)):
        if prices[name] >= LARGE:
            choices = (p for p in load if takes(p, name))
            add(min(choices, key=lambda p: ((load[p] + prices[name]) * times[p], p)), name)
    small = [name for name in prices if prices[name] < LARGE]
    # The parts that finish first can take the most. If folders could be divided they would finish together at
    # the total work divided by their combined speed. Adding a part that finishes later than that only raises the time.
    total, speed, level = sum(prices[name] for name in small), 0, float("inf")
    for part in sorted(load, key=end):
        total += load[part]
        speed += 1 / times[part]
        level = min(level, total / speed)
    room = [part for part in load if end(part) <= level]
    beside, room = ([part for part in room if (part in VARIANTS_PARTS) is wanted] for wanted in (True, False))
    room = room or [min((part for part in load if part not in VARIANTS_PARTS), key=end)]
    for name in small:
        while beside and end(beside[0]) >= level:
            beside.pop(0)
        while len(room) > 1 and end(room[0]) >= level:
            room.pop(0)
        add(beside[0] if beside and takes(beside[0], name) else room[0], name)
    return places


def group_of(labels, needed, part, parts, sharing):
    if not 1 <= part <= parts:
        raise SystemExit(f"error: part {part} is outside 1 to {parts}")
    return groups(labels, needed, parts, sharing)[part - 1]


def part_of(weights, alone, part, parts):
    """The labels of one part. Each set in `alone` is one, and the rest is shared out over the parts after those.

    Folders stay together. The ordinary full run has `groups` instead.
    """
    if not 1 <= part <= parts:
        raise SystemExit(f"error: part {part} is outside 1 to {parts}")
    shared = parts - len(alone)
    if shared < 1:
        raise SystemExit(f"error: {parts} parts are too few, since {len(alone)} go to what takes a machine of its own")
    if part <= len(alone):
        return sorted(alone[part - 1].difference(*alone[part:]))
    index = part - len(alone) - 1
    rest = sorted(weights.keys() - set().union(*alone))
    total, before, chosen = sum(weights[label] for label in rest), 0, []
    for _, folder in groupby(rest, key=lambda label: label.split(":")[0]):
        labels = list(folder)
        if before * shared // total == index:
            chosen += labels
        before += sum(weights[label] for label in labels)
    return chosen


def labels_of(part, parts):
    """What this part of a full run builds and tests if the parts share proofs."""
    rules = all_targets([])
    return group_of(rules, users(rules.keys()), part, parts, sharing=True)


def variants_of(part):
    """This part's share of the longest test, which took 98 minutes in run 52768169404. Only variants.sh reads VARIANTS."""
    return f"{VARIANTS_PARTS.index(part) + 1}/{len(VARIANTS_PARTS)}" if part in VARIANTS_PARTS else ""


def results(events, targets, ended):
    """The status of each target, from Bazel's file of events, and each build that failed.

    `targets` has the status that each should have, and `ended` is Bazel's exit code.
    """
    found = {label: {"status": "NO RESULT"} for label in targets}
    if ended:
        found["bazelisk test"] = {"status": f"EXIT CODE {ended}"}
    of_itself = {}
    for event in all_events(events):
        if summary := event.get("testSummary"):
            seconds = round(int(summary.get("totalRunDurationMillis", 0)) / 1000, 1)
            # Another module's label can have a second form here.
            found.setdefault(event["id"]["testSummary"]["label"], {}).update(status=summary["overallStatus"], seconds=seconds)
        elif event.get("completed", {}).get("success"):
            label = event["id"]["targetCompleted"]["label"]
            if targets.get(label, "PASSED") != "PASSED":  # a test isn't done when it is built
                found[label]["status"] = targets[label]
        elif (result := event.get("testResult")) and result["status"] != "PASSED":
            for output in result.get("testActionOutput", []):
                if output["name"] == "test.log":
                    which = event["id"]["testResult"]
                    each = found.setdefault(which["label"], {"status": "NO RESULT"})
                    # Several shards or runs of a test may be red, and each has a log. Bazel calls it shard 1 and run 1 if it has no
                    # more, so a heading has only what is above that.
                    before = each.get("log", [])
                    number = ", ".join(f"{name} {which[name]}" for name in ("shard", "run") if which.get(name, 1) > 1)
                    head = [f"== {number or 'the first shard or run'}"] if before or number else []
                    lines = lines_of(output)
                    if before and (first := each.get("stack")) and not first[0].startswith("== "):
                        each["stack"] = ["== the first shard or run", *stack_report(first, 24, 5)]
                    stack = stack_report(lines, 160, 40, keep_later=True)
                    if stack and "stack" not in each:
                        # Show the first overflow. Keep every failure in the combined log.
                        each["stack"] = head + stack_report(stack, 25 - len(head), 5)
                    each["log"] = before + head + (stack if len(stack) > 40 else lines[-40:])
        elif result and event["id"]["testResult"]["label"] == SELF_TEST:
            of_itself = result
        elif (action := event.get("action")) and not action.get("success"):
            label = event["id"]["actionCompleted"].get("label", "")
            lines = [line for line in lines_of(action.get("stderr")) if not TIMES.search(line)]
            found[f"the build of {label}"] = {"status": "FAILED", "log": lines[:40]}
    keep_steps(found, of_itself)
    return found


def own_results(events, targets, ended, options=()):
    """The same for this repository's own targets, as Bazel ran them with these options.

    Its word for variants_test isn't enough (variant_shards.py). In another project (projects.py) that label is some other test.
    Each target's result also keeps what was hoped for, so that whoever reads it later can tell a test from a build.
    """
    found = results(events, targets, ended)
    for label, word in targets.items():
        found[label]["hoped"] = word
    if VARIANTS not in targets:
        return found
    shards = variant_shards.ran(variant_logs(events))
    if shards:
        found[VARIANTS]["shards"] = shards
    if is_good(VARIANTS, found[VARIANTS]):
        every = [it for it in all_events(events) if it.get("id", {}).get("testSummary", {}).get("label") == VARIANTS]
        runs, of = (int(every[-1]["testSummary"].get(name, 0)) if every else 0 for name in ("runCount", "shardCount"))
        silent = [] if runs else ["Bazel doesn't say how many runs there were"]
        if wrong := silent or variant_shards.wrong_with(shards, runs, of, variant_shards.asked_for(options)):
            found[VARIANTS].update(status="INCOMPLETE", log=wrong)
    return found


def stack_report(lines, limit, tail, *, keep_later=False):
    """Keep the outer frames and the reason for the last stack failure, even on a long path."""
    note = "note: the deepest stack, with the bytes from each call down:"
    end = None
    for start in range(len(lines) - 1, -1, -1):
        if lines[start].startswith("error: the deepest stack is over "):
            end = start + 1
        elif lines[start] == note and end is not None:
            # Another failure after the stack belongs in the saved log. The short
            # preview always ends with the reason the stack was too large.
            # Leave at least the usual tail, then use the space a short stack leaves.
            room = max(40, limit - (end - start))
            later = lines[max(end, len(lines) - room) :] if keep_later else []
            limit -= len(later)
            if end - start <= limit:
                return lines[start:end] + later
            return [*lines[start : start + limit - tail - 1], "...", *lines[end - tail : end], *later]
    return []


def all_events(file):
    with file.open("rb") as lines:
        for line in lines:
            try:
                yield json.loads(line)
            except ValueError:  # Bazel was killed while it wrote this line
                return


def keep_steps(found, result):
    """The compiler's test of itself prints what each of its steps took. Bazel shows that only when the test is red."""
    if found.get(SELF_TEST, {}).get("status") != "PASSED":
        return
    if result.get("cachedLocally") or result.get("executionInfo", {}).get("cachedRemotely"):
        print(f"{SELF_TEST} passed before and didn't run again, so there is nothing new on what its steps take")
        return
    log = next((it for it in result.get("testActionOutput", []) if it["name"] == "test.log"), None)
    try:
        lines = lines_of(log)[-60:]
    except OSError:
        lines = []
    if lines:
        found[SELF_TEST]["steps"] = lines
        print("\n".join([f"{SELF_TEST}:", *lines]))
    else:
        print(f"::warning::Can't read the log of {SELF_TEST}, which passed, so what its steps took isn't kept")


def lines_of(output):
    file = Path(unquote(urlparse((output or {}).get("uri", "")).path))
    return file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else []


def variant_logs(events):
    """Each shard has its own test.log. Take only logs named by this invocation, also for an unsharded test.

    Each comes with the run, the shard and the attempt that Bazel says it is of. An attempt without a log has no lines.
    """
    for event in all_events(events):
        which = event.get("id", {}).get("testResult", {})
        if which.get("label") == VARIANTS:
            outputs = event.get("testResult", {}).get("testActionOutput", [])
            lines = [line for output in outputs if output["name"] == "test.log" for line in lines_of(output)]
            yield tuple(which.get(name, 1) for name in ("run", "shard", "attempt")), lines


def can_need(label):
    """The words that this target can need. VARIANTS is a test for every machine, whoever says something else."""
    return ("PASSED",) if label == VARIANTS else ("PASSED", "BUILT", NOT_RUN)


def is_good(label, result):
    """Whether a target has exactly the word that it needs. Older results don't say which that is."""
    needed = result.get("hoped", result["status"])
    return needed in can_need(label) and (result["status"] == needed or (needed == NOT_RUN and result["status"] == "PASSED"))


def check_needs(needed, file):
    """Ends with an error if this file says that a target needs a word that it can't need, before anyone uses what it says.

    A reader that goes by another word for the same target, or makes one result of four shares, would lose the wrong one.
    """
    for label, word in needed.items():
        if word not in can_need(label):
            raise SystemExit(f"error: {file} says that {label} needs {word!r}, and not one of {', '.join(can_need(label))}")


def results_in(file):
    """What a part left. Whoever holds results against what they need takes them from here."""
    found = json.loads(Path(file).read_text(encoding="utf-8"), object_pairs_hook=unique)
    check_needs({label: result["hoped"] for label, result in found.items() if "hoped" in result}, file)
    return found


def summary(found):
    counts = Counter(result["status"] for label, result in found.items() if label.startswith("//"))
    word = "PASS" if counts and all(starmap(is_good, found.items())) else "FAIL"
    return f"{word} {sum(counts.values())} targets: " + ", ".join(f"{number} {status}" for status, number in counts.most_common())


def report(found):
    bad = [label for label in sorted(found) if not is_good(label, found[label])]
    lost = [label for label in bad if found[label]["status"] == "NO RESULT"]
    status = found.get("bazelisk test", {}).get("status", "").removeprefix("EXIT CODE ")
    # With 1 something wasn't built, and with 3 a test failed. Any other says that Bazel didn't get to the end.
    if lost and status and (status not in ("1", "3") or len(lost) == sum(label.startswith("//") for label in found)):
        words = f"Bazel ended with exit status {status} and left {len(lost)} targets without a result. The log has its last words"
        return [summary(found), words] + [f"- {found[label]['status']}: `{label}`" for label in bad if label not in {*lost}]
    return [summary(found)] + [f"- {found[label]['status']}: `{label}`" for label in bad]


def all_variants(shares):
    """Report the target once. Keep all logs, and put a concrete failure before a missing result."""
    ordered = sorted(shares, key=lambda share: (share["status"] == "PASSED", share["status"] == "NO RESULT", share["variants"]))
    result = {"status": ordered[0]["status"], "shares": {share["variants"]: share for share in ordered}}
    if all("seconds" in share for share in ordered):
        result["seconds"] = round(sum(share["seconds"] for share in ordered), 1)
    for share in ordered:
        if share["status"] == "PASSED":
            continue
        header = f"== variants {share['variants']} ({share['status']})"
        if share.get("log"):
            result.setdefault("log", []).extend([header, *share["log"]])
        if share.get("stack") and "stack" not in result:
            # The header counts toward the 25 lines of preview. Keep the cause at the end.
            stack = share["stack"]
            if len(stack) > 24:
                stack = [*stack[:18], "...", *stack[-5:]]
            result["stack"] = [header, *stack]
    return result


def lost_shards(shares):
    """What is wrong with the shards of each share that passed. Any other is red by its own word, and may lack some.

    Results from before shards were counted name none. `counted`, in the run itself, takes no such results.
    """
    has_any = any("shards" in share for share in shares)
    return variant_shards.wrong_together([share for share in shares if is_good(VARIANTS, share)]) if has_any else []


def gathered(folder):
    """The results of all targets, and whether every part has some. A file's name says which part it is, and of how many."""
    paths = sorted(Path(folder).rglob("results-*-of-*.json"))
    files = {file.stem: results_in(file) for file in paths}
    parts = max((int(name.rpartition("-")[2]) for name in files), default=0)
    whole = parts and all(files.get(f"results-{part}-of-{parts}") for part in range(1, parts + 1))
    # The last word counts. Prefer a concrete failure to a missing result, and either to a pass.
    found = [each for part in files.values() for each in part.items()]
    found.sort(
        key=lambda each: (
            each[1]["status"] != NOT_RUN,
            not is_good(*each),
            each[1]["status"] != "NO RESULT",
            bool(each[1].get("log")),
        )
    )
    results = dict(found)
    # Earlier runs and a single large machine have one result for the whole test.
    shares = [part[VARIANTS] for part in files.values() if VARIANTS in part]
    if len(shares) > 1 or any("variants" in share for share in shares):
        if Counter(share.get("variants") for share in shares) != dict.fromkeys(map(variants_of, VARIANTS_PARTS), 1):
            return results, False
        results[VARIANTS] = all_variants(shares)
    return results, whole and not lost_shards(shares)


def planned(parts, *options):
    """One job lists this, and runs none of it. It asks Bazel for the targets and their kinds, and works out the parts itself."""
    rules, parts = all_targets([]), int(parts)
    found = groups(rules, users(rules.keys()) if parts > 1 else {}, parts, SHARING in options)
    targets = {label: hoped(rules[label], set()) for label in sorted(rules)}
    Path(f"targets-of-{parts}.json").write_text(json.dumps({"targets": targets, "parts": found}, indent=0), encoding="utf-8")
    print(f"{len(targets)} targets, and {sum(map(len, found))} results to come from {parts} parts")


def unique(pairs):
    """For JSON whose names say what was made or has to be there. Python would take the last of two with one name."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("repeated name in a list or results")
    return values


def counted(folder, listed):
    """Whether each part has the right word for every target that the list gives it, and a result of no other. A part's own list may
    be wrong, or take a test for something to build, and its results only say that it kept to that. Nor do they say how many parts
    there are. `rest` runs what had to wait for AVX-512."""
    plan = json.loads(Path(listed).read_text(encoding="utf-8"), object_pairs_hook=unique)
    parts = dict(enumerate(plan["parts"], 1))
    targets = plan["targets"]
    check_needs(targets, listed)
    planned_for = {label: [] for label in targets}
    for part, label in ((part, label) for part, its in parts.items() for label in its):
        planned_for.setdefault(label, []).append(part)
    wrong = [] if targets else ["the list is empty"]
    for label, its in sorted(planned_for.items()):
        if label not in targets:
            wrong.append(f"{label} is planned for {its}, and is no target of this commit")
        elif not its or its != (list(VARIANTS_PARTS) if label == VARIANTS and len(parts) > 1 else its[:1]):
            wrong.append(f"{label} is planned for {its}")
    paths = sorted(Path(folder).rglob("results-*.json"))
    names = [f"results-{part}-of-{len(parts)}.json" for part in parts]
    if sorted(path.name for path in paths) != sorted(names):
        wrong.append(f"{len(names)} parts were to leave results, and these did: {', '.join(path.name for path in paths)}")
    found = {path.name: results_in(path) for path in paths}
    for (part, its), name in zip(parts.items(), names):
        # Beside its targets a part has words for what went wrong in a build, and those are never good.
        ran = {
            label: result
            for label, result in found.get(name, {}).items()
            if (label.startswith("//") or is_good(label, result)) and result["status"] != "NO RESULT"
        }
        wrong += [f"{label} has no result from part {part}" for label in its if label not in ran]
        for label in sorted(ran.keys() & targets.keys()):
            if not is_good(label, ran[label] | {"hoped": targets[label]}):
                wrong.append(f"{label} is {ran[label]['status']} in part {part} instead of {targets[label]}")
        for label in sorted(ran.keys() - its):
            wrong.append(f"{label} has a result from part {part}, and is planned for {planned_for.get(label, [])}")
        if VARIANTS in ran and len(parts) > 1 and ran[VARIANTS].get("variants") != variants_of(part):
            wrong.append(f"{VARIANTS} ran in part {part} as share {ran[VARIANTS].get('variants')}")
    # A share that is red or not there is named above. It lacks programs, but says nothing of the shards of the others.
    passed = [its[VARIANTS] for its in found.values() if VARIANTS in its and is_good(VARIANTS, its[VARIANTS])]
    names = variant_shards.programs() if len(passed) == (len(VARIANTS_PARTS) if len(parts) > 1 else 1) else ()
    wrong += [f"{VARIANTS}, {it}" for it in variant_shards.wrong_together(passed, names)]
    if not wrong:
        print(f"PASS {len(planned_for)} targets, and {sum(map(len, parts.values()))} results from {len(parts)} parts as listed")
        return 0
    print("\n".join([f"FAIL {len(wrong)} things aren't as listed:", *(f"- {it}" for it in wrong[:60])]))
    return f"error: and {len(wrong) - 60} more" if wrong[60:] else 1


def rest(folder):
    """Runs the tests that the parts of a run left for lack of AVX-512. Nobody else does, so each of them has to pass here."""
    found, whole = gathered(folder)
    left = [label for label, result in found.items() if result["status"] == NOT_RUN]
    if not whole:
        return "error: not every part has results"
    if bad := [label for label in sorted(found) if not is_good(label, found[label])]:
        return f"error: the parts have no good result of {', '.join(bad)}"
    if not left:
        return 0
    file = Path("results-rest-of-1.json")
    file.unlink(missing_ok=True)
    if wrong := main("rest", 1, *left):
        return wrong
    # That is good if all targets are that Bazel named when it was asked for these. It could name fewer, or one as no test.
    ran = {label: it["status"] for label, it in json.loads(file.read_text(encoding="utf-8")).items() if label.startswith("//")}
    if lost := [label for label in sorted(left) if ran.get(label) != "PASSED"]:
        return f"error: these were put off for lack of AVX-512, and didn't pass here either: {', '.join(lost)}"
    if more := sorted(ran.keys() - set(left)):
        return f"error: these ran, and nobody put them off: {', '.join(more)}"
    return 0


def own_rest(jobs, uploads):
    """Of a run's uploads, the results of `rest` that its last job made itself, or None. What an earlier attempt of that job kept
    stays if a later one had nothing to run, or if it lost its own. That says nothing of this run's other results. Take it by
    its id, since a name can have two."""
    last = [job for job in jobs if job["name"] == "all tests"]
    kept = sorted((it.get("created_at") or "", number) for number, it in enumerate(uploads) if it["name"] == REST)
    if len(last) != 1 or not kept or (kept[1:] and kept[-2][0] == kept[-1][0]):  # nobody can say which of the two it is
        return None
    (made, number), since, until = kept[-1], last[0].get("started_at"), last[0].get("completed_at")
    return uploads[number] if since and until and since <= made <= until else None


def features():
    """What this machine's processor can do, and other words."""
    return set(Path("/proc/cpuinfo").read_text(encoding="utf-8").split())


def get_gdb():
    """Installs gdb, which GitHub's image lacks. Few tests need it, so only their machine asks Ubuntu for it."""
    for command in ("update", "install --yes gdb"):
        waits = ("-o", "Acquire::Retries=3", "-o", "DPkg::Lock::Timeout=300")
        if subprocess.run(["sudo", "apt-get", *waits, *command.split()]).returncode:
            raise SystemExit("error: Ubuntu gave us no gdb, which the tests that are tagged needs_gdb run\n  Try again")


def shared():
    """With SHARING, only these crates' steps go through checked.sh. The rule doesn't read the file itself, as an edit of anything
    that it reads gives the compiler another key."""
    groups = json.loads(SHARES.read_text(encoding="utf-8"))
    return f"--define=shared={','.join(sorted(label for group in groups for label in group))}"


def main(part, parts, *words):
    options, named = ([word for word in words if word.startswith("--") is wanted] for wanted in (True, False))
    if not named and any(word.split("=", 2)[:2] == ["--test_env", "VARIANTS"] for word in options):
        return "error: the parts of a full run set VARIANTS themselves"
    if any(word.startswith("--define=unfiled=") for word in options):
        return "error: only the parts of a full run leave out module files, since another part makes them (shares.py)"
    if os.environ.get("CHECKED_BY") and not named:
        return "error: main's compiler checks only the targets that you name"
    # `take` leaves no record of which proofs came from another run. The author's report needs that record.
    mode = next((word for word in reversed(options) if word.startswith("--define=checked=")), None)
    compiler_modes = ("--define=checked=compiler", "--define=checked=compiler+share")
    if mode in compiler_modes and (named or part == "rest" or parts in (1, "1")):
        return "error: earlier compiler theorems need a numbered part of a full run"
    if os.environ.get("CHECKED_BY") and mode == "--define=checked=take":
        return "error: --checked-by=main needs a record of reused proofs. Use --define=checked=keep or --define=checked=off"
    if os.environ.get("CHECKED_BY") and any(word.partition("=")[0] == "--output_groups" for word in options):
        return "error: --checked-by=main needs the default output groups. Try without --output_groups"
    if os.environ.get("CHECKED_BY"):
        for option in options:
            flag = option.partition("=")[0]
            if flag.endswith(("//bazel:rattle", "//bazel:antt")):
                return f"error: --checked-by=main selects the compiler and AnTT. Try without {flag}"
            if flag in ("--symlink_prefix", "--experimental_convenience_symlinks", "--convenience_symlinks"):
                return f"error: --checked-by=main reads bazel-bin. Try without {flag}"
    rules, processor = all_targets(named), features()
    if os.environ.get("CHECKED_BY"):
        left_out = [label for label, rule in rules.items() if rule["ruleClass"] not in fixed_compiler.KINDS]
        Path(fixed_compiler.LEFT_OUT).write_text("\n".join(left_out), encoding="utf-8")
        rules = {label: rule for label, rule in rules.items() if label not in left_out}
        if not rules:
            return "error: none of these targets checks a proof or runs a crate's own code\n  Try without --checked-by=main"
        Path(fixed_compiler.NAMED).write_text(
            json.dumps({label: rule["ruleClass"] for label, rule in rules.items()}), encoding="utf-8"
        )
    if named and len(compilers_below(rules)) > 1:  # Each is made from its theorem, so no option helps.
        return "error: one machine has no room to prove several whole compilers\n  Try: name less, or no target at all"
    if not named and (gone := {*COMPILERS, *LONG, *NEED_MODULES} - rules.keys()):
        return f"error: {min(gone)} is no target any more\n  Correct COMPILERS, LONG or NEED_MODULES in tools/ci/tests.py"
    is_whole = not named and parts in (1, "1")
    needed = {} if named or is_whole else users(rules.keys())  # these queries go over all targets
    chosen = rules if named else group_of(rules, needed, int(part), int(parts), mode == SHARING)
    variants = "" if named or is_whole else variants_of(int(part))
    if variants:
        options.append(f"--test_env=VARIANTS={variants}")
    targets = {label: hoped(rules[label], processor) for label in chosen}
    if named and NOT_RUN in targets.values():
        lacks = f"error: this machine has no AVX-512, which {next(it for it in targets if targets[it] == NOT_RUN)} needs"
        return f"{lacks}\n  Try another: gh run rerun {os.environ['GITHUB_RUN_ID']} --failed"
    if any("needs_gdb" in value(rules[label], "tags") for label in targets):
        get_gdb()
    names, events = Path("targets").resolve(), Path("events.json").resolve()
    names.write_text("\n".join(targets), encoding="utf-8")
    events.write_bytes(b"")  # Bazel may be killed before it writes any, and an earlier one may have left some
    verb = "test" if "PASSED" in targets.values() else "build"  # since `bazel test` fails if it finds no test to run
    command = ["bazelisk", verb, "--noshow_progress", f"--target_pattern_file={names}", f"--build_event_json_file={events}"]
    command.append(f"--profile={Path(f'profile-{part}.gz').resolve()}")  # where the time went, for chrome://tracing
    command.append("--experimental_record_metrics_for_all_mnemonics")  # or events.json has only 20 kinds of steps
    if NOT_RUN in targets.values():
        command.append("--test_tag_filters=-needs_processor")
    has_proofs = named and part != "rest" and (RATTLE / "build/checked").exists()  # as kept_proofs.py makes it
    if not NEED_MODULES.isdisjoint(targets):
        has_proofs = False
        if (RATTLE / "build/run-steps").exists():
            return "error: a part whose tests need .oantt files took steps from another\n  Correct ALONE in tools/ci/shares.py"
        if mode in (
            "--define=checked=keep",
            "--define=checked=take",
            "--define=checked=share",
            "--define=checked=targets",
            *compiler_modes,
        ):
            print("Checking the library here for a test that needs its .oantt files")
            options = [option for option in options if not option.startswith("--define=checked=")]
            mode = f"--define=checked={'off' if named else 'note'}"  # the parts are compared with each other
            options.append(mode)
    if has_proofs and not mode and not os.environ.get("CHECKED_BY"):
        command.append("--define=checked=keep")
    memory = None
    if is_whole:
        memory = sandboxes.for_machine()
        command += EVERYTHING
        if memory:
            command += memory.options
    elif mode == SHARING and not named:
        from shares import unfiled  # which imports this file

        command += [shared(), unfiled(part, parts)]  # as in shares.py
    if mode in [f"--define=checked={kind}" for kind in kept_proofs.COMPARED]:
        command += kept_proofs.marking(RATTLE)
    options += kept_proofs.timed()
    command += options
    if os.environ.get("CHECKED_BY"):
        # A Bazel config can select another compiler or take proofs without saying which it took.
        command.append("--symlink_prefix=bazel-")  # fixed_compiler.py reads bazel-bin
        command.append(mode or ("--define=checked=keep" if has_proofs else "--define=checked=off"))
        command.append("--//bazel:antt=@antt_src//:antt")
        command.append("--//bazel:rattle=//:bootstrapped")
    # GitHub ends the job after 350 minutes. This leaves time to record what has no result by then.
    try:
        watch = proof_costs.Watch(RATTLE) if part != "rest" else None
    except (OSError, RuntimeError) as error:
        print(f"Can't start timing the compiler: {error!r}")
        watch = None
    # The job may take 350 minutes. A sharing one can be at it for 100 when this begins.
    limit = "225m" if mode == SHARING else "320m"
    ended = subprocess.run(["timeout", "--kill-after=2m", limit, *command], cwd=RATTLE).returncode
    found = own_results(events, targets, ended, options)
    if variants:
        found[VARIANTS]["variants"] = variants
        # Only costs.py needs the time of each program. Of a shard's attempts it gets the last, which is the one that counts.
        logs = {which[:2]: lines for which, lines in sorted(variant_logs(events), key=lambda it: it[0])}
        with contextlib.suppress(OSError):
            Path(f"variants-{part}.log").write_text("".join(f"{line}\n" for it in logs.values() for line in it), encoding="utf-8")
    Path(f"results-{part}-of-{parts}.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    lines = report(found)
    lines[0] += "".join(f", with {option}" for option in options)
    if memory:
        lines[1:1] = memory.said(ended, events)
    print("\n".join(lines[:60]))
    if lines[60:]:
        print(f"AND {len(lines[60:])} MORE: the run's page names them")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
    if watch:  # last, so that not even a hang there can cost a result
        watch.record(all_events(events), Path(f"proofs-{part}.json.gz").resolve(), with_files=not named)
    return lines[0].startswith("FAIL")


if __name__ == "__main__":
    other = {"rest": rest, "list": planned, "counted": counted}.get(sys.argv[1] if sys.argv[2:] else "")
    sys.exit(__doc__ if len(sys.argv) < 3 else other(*sys.argv[2:]) if other else main(*sys.argv[1:]))
