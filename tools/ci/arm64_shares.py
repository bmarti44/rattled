# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The two jobs that prove an ARM64 compiler, for plain and for ordered loads, each prove half of what both need.

    arm64_shares.py prove TARGET LOADS                   proves this job's half, before any test runs on the machine
    arm64_shares.py give TARGET LOADS                    packs it for the other job
    arm64_shares.py take TARGET LOADS                    waits for the other job's half
    arm64_shares.py report TARGET LOADS TESTED SHARED    writes loads-TARGET-LOADS.json, and packs the proofs for later runs
    arm64_shares.py compare FOLDER                       in the last job, compares the reports of all four

The theorem and the types of a crate are the same with both loads, if it needs neither the assembler, which knows the order of
loads, nor the compiler's own source. arm64_shares.json has these crates, with the processor seconds of both steps: the mean of
the two jobs in run 52993165883. It only says who makes what. checked.sh finds a step only under its key, as in shares.py.

One job makes such a step from scratch. The other takes it, except for a tenth of what it was offered, which it makes again.
The commit and the number of the run choose the tenth. The last job is red unless the maker's own report has the bytes that
were taken, and at least a tenth of the offered steps that a job used came out the same in both jobs, under the very key that
was offered. A job also keeps the hash of each file that it was offered, so what the maker said of it can't get lost or change.
So a wrong file outside the tenth goes unseen. If a job began a step that it was offered and didn't end it, whatever the
reason, that is a disagreement like two different files. A step that has another key here was offered in vain. The last job
names each, since the table is wrong then.

A job does this only if the parts of the run share too (shares.py), and if it found no archive of an earlier run
(target_proofs.py). Only in the first attempt are steps handed over. If the other job isn't running, is late or gives a damaged
file, this one makes the steps itself. An archive for later runs has what the job made and what it took from the other. Both are
of the same run, and only a green one can supply another.

All four report what they made and took in each run on a branch but main, also if they share nothing, as on a large machine, if
a job found an archive, if its search for one failed, or if it was started again. The last job compares every copy of the same
step and key that they made, took or were offered (receipts.py). What came out of an archive never counts as a copy of this run.
Only what is said above of makers and of the tenth is about jobs that share. ../../rattle/docs/THREAT_MODEL.md has a table of
which comparison runs when.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter
from pathlib import Path

import earlier
import kept_proofs
import receipts
import shared_library as library
import shares
import target_proofs

TABLE = Path(__file__).with_name("arm64_shares.json")
TARGETS, LOADS = ("aarch64-linux", "aarch64-macos"), ("plain", "ordered")
OTHER = dict(zip(LOADS, reversed(LOADS)))
JOBS = {f"{target}-{loads}": f"{target}-{OTHER[loads]}" for target in TARGETS for loads in LOADS}  # each with its other one
KINDS = ("typing", "theorem")  # each job makes all contracts, since everything else waits for them
# The four jobs begin together, and a half takes about as long to make as this. tests.yml ends `take` by then, whatever it is
# doing: it gets a signal a minute before.
MOST_WAIT = 15 * 60
HANDING = "Hand it to the job with the other loads"  # the step of tests.yml after which a job has nothing more to give


def table():
    return json.loads(TABLE.read_text(encoding="utf-8"))


def plan(target):
    """The crates of each job, in two halves that take about as long. Each job works this out for itself."""
    system = target.removeprefix("aarch64-")
    costs = {label: seconds[system] for label, seconds in table().items() if system in seconds}
    load, chosen = dict.fromkeys(LOADS, 0), {loads: [] for loads in LOADS}
    for label in sorted(costs, key=lambda label: (-costs[label], label)):
        least = min(LOADS, key=load.get)
        chosen[least].append(label)
        load[least] += costs[label]
    return chosen


def steps(target, loads):
    return {f"{shares.steps_of(label)}.{kind}" for label in plan(target)[loads] for kind in KINDS}


def prove(target, loads):
    shares.build(f"{target}-{loads}", plan(target)[loads], f"--define=target={target}", f"--define=loads={loads}")


def give(target, loads):
    shares.pack(f"{target} with {loads} loads", steps(target, loads))


def tenth(offered):
    """What a job makes again of the steps that it could take."""
    return target_proofs.sampled(offered, os.environ["GITHUB_SHA"], int(os.environ["GITHUB_RUN_NUMBER"]))


def take(target, loads, most=MOST_WAIT):
    """Wait for the other job's half, but never for long. All that arrives appears to Bazel at once."""
    began = time.monotonic()
    with tempfile.TemporaryDirectory(dir=shares.RATTLE / "build") as work:
        folder = Path(work, "steps")
        folder.mkdir()
        try:
            placed = arrive(target, loads, folder, began + most)
        finally:
            # Also if the job's own limit ends this. A step gets its name only after its SHA-256 was checked.
            folder.rename(shares.RATTLE / shares.TAKEN)
    earlier.tell(f"Took {placed} steps from the job with {OTHER[loads]} loads, in {(time.monotonic() - began) / 60:.0f} minutes.")


def arrive(target, loads, folder, until):
    other, run = OTHER[loads], int(os.environ["GITHUB_RUN_ID"])
    tries, refused, hopeless = 0, 0, 0
    while shares.left(until):
        try:
            # Ask first whether it runs. Otherwise it could hand over its steps and end between the two answers.
            busy = shares.running({f"arm64 ({target}, {other} loads)": other}, HANDING)
            items = earlier.listing(f"runs/{run}/artifacts?per_page=100", "artifacts")
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"GitHub didn't list this run's jobs and artifacts. {why}")
            refused += 1
            if refused == shares.TIMES or not shares.wait(until):
                return 0
            continue
        found = [item for item in items if item.get("name") == f"given-{target}-{other}"]
        if found:
            if not (seconds := shares.left(until)):
                return 0
            tries += 1
            path = folder.with_name("given.zip")
            try:
                [item] = found
                if item["workflow_run"]["id"] != run or not library.usable(item, "", shares.MOST_BYTES):
                    raise ValueError("not an artifact of this run, or one of an unexpected size")
                target_proofs.download(item, path, seconds)
                return choose(path, target, loads, folder)
            except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
                earlier.tell(f"Could not take the other job's steps. {why}")
            finally:
                path.unlink(missing_ok=True)
            if tries == shares.TRIES:
                return 0
        # An archive may be missing from the list for a moment after its upload has ended. So look once more before leaving.
        hopeless = 0 if busy or found else hopeless + 1
        if hopeless == 2 or not shares.wait(until):
            return 0
    return 0


def choose(path, target, loads, folder):
    """Leave a tenth out of what the other job gives. The report has all that was offered, with the other job's hashes. So the
    last job knows which tenth, and has what the other job said even if that one's report is lost or comes from another try."""
    with zipfile.ZipFile(path) as archive:
        given = shares.listed(archive.read("given.json"))
    offered = sorted(steps(target, OTHER[loads]) & set(given))
    again = tenth(offered)
    hashes = [[step, *given[step][:2]] for step in offered]
    # The job's own limit can end this at any time. Half a list would spoil a report of steps that it then makes all itself.
    new = Path(f"offered-{target}-{loads}.new")
    new.write_text(json.dumps(hashes), encoding="utf-8")
    new.replace(new.with_suffix(".json"))
    earlier.tell(f"The other job offers {len(offered)} steps. Making {len(again)} again: {', '.join(sorted(again))}")
    return shares.unpack(path, set(offered) - again, {it.step for it in shares.own_steps()}, folder)


def report(target, loads, tested, shared=""):
    """Each job leaves a report, also one that shared nothing, so that the last job never takes a missing one for that."""
    name, offered = f"{target}-{loads}", []
    if shared:
        steps, errors = shares.looked_at(name)
        try:
            offers = Path(f"offered-{name}.json")
            offered = [*json.loads(offers.read_text(encoding="utf-8"))] if offers.exists() else []
        except (OSError, ValueError, TypeError) as why:
            errors.append(f"nothing says what it was offered. {why!r}")
    else:
        steps, errors = receipts.read(shares.RATTLE)
        errors += receipts.faults(shares.RATTLE, steps)
    receipts.report(f"loads-{name}.json", name, tested, steps, errors, offered, bool(shared))
    ended = [it for it in steps if it.key and it.what != "began"]
    count = Counter(it.what for it in ended)
    counts = f"Made {count['made']} steps and took {count['taken']} from the other job." if shared else "Shared nothing."
    earlier.tell(f"{target}, {loads} loads. {counts}")
    if errors:
        raise ValueError(f"{name}: {errors[0]}")
    # A later run takes nothing from a second attempt (shared_library.complete), and nothing from a run that isn't green.
    if shared and tested == "success" and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        files = {}
        for it in ended:
            folder = f"{shares.TAKEN}/{it.step}" if it.what == "taken" else it.place(f"{it.step}.record")
            files[f"{it.key}.tar"] = (shares.RATTLE / folder / f"{it.key}.tar", it.archive)
        target_proofs.pack(target, loads, files)


def faults(name, data, makers):
    """What is wrong with what this job took from the other one, and the steps that both made, out of those that it was offered."""
    other, offered = JOBS[name], {step: its for step, *its in data["offered"]}
    due, taken = tenth({*offered}), [it for it in data["steps"] if it.what == "taken"]
    # A step that wasn't offered comes first, since without it another tenth is due.
    strange = [it.step for it in taken if [it.key, it.archive] != offered.get(it.step)]
    errors = [f"{name} took {step}, which wasn't offered with this key and these bytes" for step in strange]
    errors += [f"{name} took {it.step}, which it had to make again" for it in taken if it.step in due]
    unmade = [it.step for it in taken if not makers.get((it.step, it.key), {}).get(other)]
    errors += [f"{name} took {step}, which {other} has to make with this key before its tests" for step in unmade]
    # Another key that both have says nothing about the one that was offered.
    both = {step for step, (key, _) in offered.items() if {name, other} <= makers.get((step, key), {}).keys()}
    steps = {it.step for it in taken}
    if 10 * len(both) < len(both) + len(steps):
        errors.append(f"{name} took {len(steps)} steps and made only {len(both)} again with the same key. Correct {TABLE.name}")
    if steps:
        earlier.tell(f"{name} took {len(steps)} steps, and made {len(both)} again with equal bytes.")
    keys = {(it.step, it.key) for it in data["steps"] if it.what != "began"}
    vain = sorted(step for step, (key, _) in offered.items() if (step, key) not in keys) if data["whole"] else ()
    if vain:
        what = f"{name} neither took these from {other} nor made them with the same key"
        print(f"::warning::{what}. Take their crates out of {TABLE.name}: {', '.join(vain)}")
    return errors


def compare(folder):
    """If two files differ, this leaves the notice. So look for that before saying that a report is missing."""
    reports, errors = receipts.reports(folder, "loads")
    receipts.compare(reports, by_path=False)  # the two jobs of a system differ in an option
    errors += [f"no report of {name}" if name in JOBS else f"{name} is no job" for name in sorted(JOBS.keys() ^ reports.keys())]
    makers = {}  # of each step and key, and whether each made it before its tests
    for name, data in reports.items():
        for it in data["steps"]:
            if it.what == "made" and it.key:
                its = makers.setdefault((it.step, it.key), {})
                its[name] = its.get(name, False) or it.early
        if not any(name in its for its in makers.values()):
            print(f"::warning::{name} made no step with a key, so nobody else looked at its proofs. Does its machine lack zstd?")
    for name, data in reports.items():
        # What a job took from an earlier run's archive has rules of its own (target_proofs.py).
        errors += faults(name, data, makers) if data["shared"] and name in JOBS else []
    if errors:
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}. If no other job is red, run all of them again")
    shared = [any(it.what == "taken" for it in data["steps"]) for data in reports.values() if data["shared"]]
    if len(shared) == len(JOBS) and not any(shared):
        # As it should be if all four ran again. Otherwise only time was lost.
        print("::warning::No ARM64 job of this run took a proof from another")
    known = {step for target in TARGETS for loads in LOADS for step in steps(target, loads)}
    twice = {step for (step, _), its in makers.items() if any({name, JOBS[name]} <= its.keys() for name in JOBS)}
    if new := sorted(step for step in twice - known if step.endswith(KINDS)):
        earlier.tell(f"Both jobs of a system made these with one key, so add their crates to {TABLE.name}: {', '.join(new)}")


def main(action, *args):
    if action in ("report", "compare"):
        return {"report": report, "compare": compare}[action](*args)
    try:
        {"prove": prove, "give": give, "take": take}[action](*args)
    except (*kept_proofs.WRONG, TypeError, RuntimeError, AssertionError) as why:
        earlier.tell(f"Going on without `{action}`, so this job makes more itself. {why!r}")


if __name__ == "__main__":
    main(*sys.argv[1:])
