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

A job that found an archive reports what it made and took all the same, and so does one whose search for an archive failed. The
last job compares each file that came out of an archive with every other copy of the same step and key. It never counts as a
copy of this run. The last job also sees if one job didn't end a step that the other one, or an earlier run, had proved.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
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
MOST_WAIT = 15 * 60  # The four jobs begin together, and a half takes about as long to make as this.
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
    hashes = {step: given[step][:2] for step in offered}
    Path(f"offered-{target}-{loads}.json").write_text(json.dumps(hashes), encoding="utf-8")
    earlier.tell(f"The other job offers {len(offered)} steps. Making {len(again)} again: {', '.join(sorted(again))}")
    return shares.unpack(path, set(offered) - again, {it.step for it in shares.own_steps()}, folder)


def beside_an_archive():
    """What a job that shared nothing made, which steps it began and didn't end, and what it took from an earlier run's archive,
    if it found one. `target_proofs.compare` judges these alone. The last job needs them if the other job made, took or didn't
    end one of them. What can't be read is in `errors`, and hides nothing else."""
    made, differs, unended, before = {}, {}, {}, {}
    found, errors = receipts.read(shares.RATTLE)
    for it in receipts.unended(found):
        errors.append(receipts.said(it))
        if it.key and it.key not in unended.setdefault(it.step, []):
            unended[it.step].append(it.key)
    for it in found:
        if it.key and it.what != "began":
            errors += shares.keep(made if it.what == "made" else before, differs, it)
    errors += receipts.astray(shares.RATTLE, found, without_key=False)
    return {"made": made, "differs": differs, "unended": unended, "before": before, "errors": errors}


def report(target, loads, tested, shared=""):
    """Each job leaves a report, also one that shared nothing, so that the last job never takes a missing one for that."""
    name = f"{target}-{loads}"
    if shared:
        data, files = shares.looked_at(name, tested)
        offers = Path(f"offered-{name}.json")
        data["offered"] = json.loads(offers.read_text(encoding="utf-8")) if offers.exists() else {}
        data["before"] = {}
    else:
        data, files = {"part": name, "late": {}, "taken": {}, "offered": {}, **beside_an_archive()}, {}
        data["whole"] = tested == "success" and not data["errors"]
    data["shared"] = bool(shared)
    Path(f"loads-{name}.json").write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    counts = f"Made {len(data['made'])} steps and took {len(data['taken'])} from the other job." if shared else "Shared nothing."
    earlier.tell(f"{target}, {loads} loads. {counts}")
    if errors := data["errors"]:
        raise ValueError(f"{name}: {errors[0]}")
    # A later run takes nothing from a second attempt (shared_library.complete), and nothing from a run that isn't green.
    if shared and data["whole"] and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        said = {key: digest for part in ("made", "taken") for keys in data[part].values() for key, digest in keys.items()}
        if changed := [str(file) for key, file in files.items() if library.digest(file) != said[key]]:
            raise ValueError(f"{name}: {changed[0]} isn't what its step made or took")
        target_proofs.pack(target, loads, {f"{key}.tar": file for key, file in files.items()})


def faults(name, data, makers, late):
    """What is wrong with what this job took, and the steps that both jobs made."""
    other, offered, found = JOBS[name], data["offered"], []
    due = tenth({*offered})
    for step, keys in data["taken"].items():
        if step in due:
            found.append(f"{name} took {step}, which it had to make again")
        for key, digest in keys.items():
            if [key, digest] != offered.get(step):
                found.append(f"{name} took {step}, which wasn't offered with this key and these bytes")
            if other not in makers.get((step, key), {}).get(digest, ()) or (step, key, other) in late:
                found.append(f"{name} took {step}, which {other} has to make with this key before its tests")
    # Another key that both have says nothing about the one that was offered.
    both = {step for step, (key, _) in offered.items() if any({name, other} <= its for its in makers.get((step, key), {}).values())}
    if 10 * len(both) < len(both) + len(data["taken"]):
        found.append(
            f"{name} took {len(data['taken'])} steps and made only {len(both)} again with the same key. Correct {TABLE.name}"
        )
    return found, both


def offers(name, data, errors):
    """What the other job offered to this one: each step with its key and SHA-256."""
    its = data.get("offered")
    for step, pair in its.items() if isinstance(its, dict) else [("", ())]:
        if receipts.are_hashes(pair) and len(pair) == 2 and shares.STEP.fullmatch(step):
            yield step, *pair
        else:
            errors.append(f"unreadable report of {name}. It has no hashes for what it was offered: {step}")


def astray(data):
    """The steps that a job was offered, and that it neither took nor made with the maker's key."""
    offered = data["offered"].items() if data["whole"] else ()
    return sorted(step for step, (key, _) in offered if not any(key in data[part].get(step, ()) for part in ("taken", "made")))


def compare(folder):
    """If two files differ, `reported` leaves the notice. So look for that before saying that a report is missing."""
    makers, late, taken, reports, errors = shares.reported(folder, "loads")
    # All copies of this run are equal by now. An earlier run's file is none of them, so `faults` never counts one.
    before, known = {}, {(step, key): (digest, f"{name} took") for step, key, digest, name in taken}
    known |= {which: (digest, f"{min(names)} made") for which, its in makers.items() for digest, names in its.items()}
    for name, data in reports.items():
        for step, key, digest in offers(name, data, errors):
            other, whose = known.setdefault((step, key), (digest, f"{JOBS.get(name)} offered"))
            if other != digest:
                receipts.disagree(f"{name} was offered {step}, but {whose} another file with the same key {key}")
    for name, data in reports.items():
        for step, key, digest in shares.hashes(data, "before", f"loads-{name}.json", errors):
            before[step, key] = name
            other, whose = known.setdefault((step, key), (digest, f"{name} took from an earlier run"))
            if other != digest:
                receipts.disagree(f"{name} took {step} from an earlier run, but {whose} another file with the same key {key}")
    for name, data in reports.items():
        # The other job proved what it offered, also if its own report got lost.
        offered = {(step, key) for step, key, _ in offers(name, data, [])}
        for step, key in shares.keys_of(data, "unended", name, []):  # `reported` has said what is wrong with these
            if (step, key) in offered:
                receipts.disagree(f"{name} was offered {step} with the key {key}, but began it and didn't end it")
            if (step, key) in before:
                who = before[step, key]
                receipts.disagree(f"{name} began {step} and didn't end it, but {who} has an earlier run's proof with its key {key}")
    errors += [f"no report of {name}" for name in JOBS if name not in reports]
    took = 0
    for name, data in reports.items():
        try:
            (found, both), vain = faults(name, data, makers, late), astray(data)
        except (ValueError, KeyError, TypeError, AttributeError) as why:
            found, both, vain = [f"unreadable report of {name}. {why!r}"], (), ()
        errors += found
        if vain:
            what = f"{name} neither took these from {JOBS[name]} nor made them with the same key"
            print(f"::warning::{what}. Take their crates out of {TABLE.name}: {', '.join(vain)}")
        if not data["made"]:
            print(f"::warning::{name} made no step with a key, so nobody else looked at its proofs. Does its machine lack zstd?")
        took += len(data["taken"])
        if data["taken"]:
            earlier.tell(f"{name} took {len(data['taken'])} steps, and made {len(both)} again with equal bytes.")
    if errors:
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}. If no other job is red, run all of them again")
    if not took and all(data["shared"] for data in reports.values()):
        # As it should be if all four ran again. Otherwise only time was lost.
        print("::warning::No ARM64 job of this run took a proof from another")
    known = {step for target in TARGETS for loads in LOADS for step in steps(target, loads)}
    twice = {
        step for (step, _), copies in makers.items() if any({name, JOBS[name]} <= its for its in copies.values() for name in JOBS)
    }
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
