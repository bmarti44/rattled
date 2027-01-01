# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The test jobs of a branch run prove large crates that several of them need two or four times in all, and hand them on.

    shares.py allowed              in the job before them, says whether this run may
    shares.py prove PART PARTS     proves this part's share, before any test runs on the machine
    shares.py give PART PARTS      packs those steps for the other parts
    shares.py take PART PARTS      waits for what this part's tests need from the others, if that is quicker than making it
    shares.py report PART TESTED   writes steps-PART.json, with what each of the part's steps made or took
    shares.py compare FOLDER       in the last job, compares the reports of all parts

Two different parts prove each crate in shares.json from scratch, and four prove those of the library, before any test runs on
their machines. What a part makes later is compared too, but is no such copy. The others may take any copy. The last job is red
unless all copies and all that was taken have equal bytes. One of the two leaves out the files of the modules that AnTT
checked, which no other part gets and no step reads. The last job is red unless the other one has them. shares.json has the
crates that at least two parts need and whose theorem took 10 processor seconds or more, and a few smaller ones whose
contracts are expensive. The prices still count just the theorems. They are in groups that rest on much
the same contracts, since a part first checks those of every crate below its share. checked.sh finds a step only under its key,
which covers the compiler, the command, the environment and every input. A part never takes a step of its own share, and is red
if it can't make one.

The base logic and the remaining contracts through std can arrive before the share (layers.py). A part supplying a
later run may also have low compiler contracts and checked logic. The backend and compiler logic can travel with the
pair already making them, if the rules give them keys. Only a theorem can cause a wait. For all other steps
outside the table, each part works without a key, which would take reading every input once more. Most of it
several parts make. All parts have the same commit, compiler and options, so a file has to be the same in each of them. The last
job is red if it differs between two parts.

What a part made and took it knows from the receipts of its steps (receipts.py), and not from what lies there in the end.

The last job names the crates that fit by the times of its run and that the file lacks. The ray tracer's are left out. Only two
parts need those, so if two others made them for these, they'd be made as often as now.

Only a branch other than main does this, on GitHub's own machines, and only in the first attempt are steps handed over. A part
that runs again proves its share and reports again, but makes all else itself. main, tags, releases and trials never share.
A step that is missing, late or damaged is made by the part that needs it, so that only costs time.
"""

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import earlier
import kept_proofs
import receipts
import shared_library as library
import target_proofs
import tests
from balance import BEFORE_PROOFS

RATTLE = kept_proofs.RATTLE
TABLE = tests.SHARES  # the groups, with what each crate's theorem costs in processor seconds
MODE = tests.SHARING
GRAPH = ("--output=streamed_jsonproto", "--keep_going")
HANDING = "Hand them to the other parts"  # the step of tests.yml after which a job has nothing more to give
GIVEN, TAKEN = "build/given-steps", "build/run-steps"
KINDS = ("contracts", "typing", "theorem")
LOGIC = "bazel/checked_logic.logic"
EARLY_LOGIC = {"bazel/checked_linux_logic.logic", "compiler/front_logic.logic"}
# In 53146121848, all five late readers of backend_logic and all four of logic already
# took steps from the corresponding pair. Use a label in the share so the pair can move.
WITH_LOGIC = {
    "//compiler/backend/codegen/baseline:x64_backend": "compiler/backend_logic.logic",
    "//compiler/backend/codegen/optimizing:o3": "compiler/logic.logic",
}
LOGICS = {LOGIC, *EARLY_LOGIC, *WITH_LOGIC.values()}
EXTRA = {LOGIC, *(f"library/{name}/{name}.contracts" for name in ("os", "access", "global"))}
LAYERS = EXTRA | {f"library/{name}/{name}.contracts" for name in ("core", "heap", "alloc", "std")}
# These run tests that read the library's .oantt files, which no step hands over. So they take nothing and prove the library
# themselves. All of them hand it to the others.
ALONE = tests.VARIANTS_PARTS
LIBRARY, COMPILER = "//library/", "//compiler/"
# This part builds what lets nothing run beside it while the others prove their shares. It needs no proof. Then it takes theirs.
EARLY = {tests.LONELY_PART: [f"{tests.LONELY}:large_code{name}_test" for name in ("", ".baseline", "_optimized")]}
LEAST = 10  # processor seconds of a theorem from which on a crate belongs in the table, if two parts or more need it
# Seconds that are enough for one archive. In run 52993165883 a part had all of them, 3 to 5 GB, in 40 to 125.
ENOUGH = 60
EVERY = 60  # seconds. All jobs of the repository together may ask GitHub 1,000 times an hour.
TIMES, TRIES = 3, 2  # how often GitHub may refuse its lists, and how often to fetch one archive
# A maker has handed over its share about USUAL after its job began: 16 to 29 minutes in runs 52993165883 and 53013757558, half
# of them within 20. One that needs longer than MOST_WAIT is taken for lost. GitHub calls a job whose machine is gone running
# for up to half an hour. No part waits longer than that either, since tests.yml ends `take` by then, whatever it is doing: it
# gets a signal a minute before.
USUAL, MOST_WAIT = 20 * 60, 30 * 60
MOST_BYTES = 8_000_000_000  # of one part's steps
STEP = re.compile(r"((?:[\w+-][\w.+-]*/)+[\w+-][\w.+-]*)\.(contracts|typing|theorem)")
HASH = receipts.HASH


def table():
    return json.loads(TABLE.read_text(encoding="utf-8"))


def costs():
    return {label: seconds for group in table() for label, seconds in group.items()}


def plan(groups, parts):
    """The crates of each part. Each job works this out for itself.

    Two parts have the same crates, so a part finds what it needs in few archives. If there are more parts than two for each
    group, some have a third. If there are fewer, some have two groups. Those of ALONE have the groups with a crate of the
    library, and each of them has all its crates.
    """
    library = {label for group in groups for label in group if label.startswith(LIBRARY)}
    beside = sorted(sorted(library.union(group)) for group in groups if library & group.keys())
    groups = [group for group in groups if not library & group.keys()]
    makers = [part for part in range(1, parts + 1) if part not in ALONE and part not in EARLY]
    count = min(len(groups), len(makers) // 2)
    load, chosen = [0.0] * count, [[] for _ in range(count)]
    for group in sorted(groups, key=lambda group: (-sum(group.values()), sorted(group))):
        least = load.index(min(load))
        chosen[least] += sorted(group)
        load[least] += sum(group.values())
    found = {part: [] for part in range(1, parts + 1)} | {part: chosen[n % count] for n, part in enumerate(makers)}
    return found | dict(zip(ALONE, beside * len(ALONE)))


def unfiled(part, parts):
    """The option that names the crates whose theorem this part makes without the files of its modules.

    Of two parts with the same crates it is the first, which has the longer tests. AnTT reads each file again as it writes it, and
    looks whether it knows all that the module read. So the other part has to have the files. So does any part whose tests read
    such files. Of a crate that isn't in the table, or that is made later, everyone has them.
    """
    part, shares = int(part), plan(table(), int(parts))
    others = [other for other, its in shares.items() if set(its) >= set(shares[part]) and other != part]
    leaves = part not in ALONE and part < max(others, default=0)
    return f"--define=unfiled={','.join(sorted(it for it in shares[part] if leaves and it.startswith(COMPILER)))}"


def steps_of(label):
    """The paths of a crate's outputs below bazel-bin, without the ending."""
    package, _, name = label.removeprefix("//").partition(":")
    return f"{package}/{name}"


def mine(part, parts):
    return plan(table(), int(parts))[int(part)]


def allowed():
    """A run that found two different files for one step leaves a notice. Until it is gone, no part takes another's steps."""
    try:
        since = library.last_disagreement()
    except (*kept_proofs.WRONG, TypeError) as why:
        earlier.tell(f"The parts share no proofs, since GitHub didn't say whether an earlier run found a disagreement. {why}")
        return
    if since:
        earlier.tell(f"The parts share no proofs, since an earlier run found a disagreement: {since}")
    else:
        library.output("sharing", "yes")


def prove(part, parts):
    # The options are those of the tests, or Bazel would analyse everything again.
    build(part, mine(part, parts), tests.shared(), unfiled(part, parts), early=EARLY.get(int(part), []))


def build(name, labels, *options, early=()):
    """Leaves share-NAME.json for the report, which is red without it. A failure here doesn't keep the tests from running."""
    file = Path(f"share-{name}.json")
    file.unlink(missing_ok=True)
    # A crate that is left out here has only one early maker. So a query that fails, or one that lacks a crate, is no answer.
    found, status = set(tests.query(" + ".join(labels))) if labels else set(), 0
    if gone := [label for label in labels if label not in found]:
        raise ValueError(f"no target any more, so correct the table of shares: {', '.join(gone)}")
    if labels or early:
        profile = Path(f"profile-share-{name}.gz").resolve()
        command = [
            "timeout",
            "--kill-after=1m",
            "60m",
            "bazelisk",
            "build",
            "--noshow_progress",
            "--keep_going",
            *options,
            MODE,
        ]
        command += [*kept_proofs.marking(RATTLE), *kept_proofs.timed()]
        command += [f"--profile={profile}", *(early or ["--output_groups=crate_theorem", *labels])]
        status = subprocess.run(command, cwd=RATTLE).returncode
    # No test has run yet. What a step makes from now on counts as late.
    early = [it for it in receipts.read(RATTLE)[0] if it.what == "made"]
    file.write_text(json.dumps({"labels": labels, "status": status, "early": early}), encoding="utf-8")
    if status:
        earlier.tell(f"Could not prove the share of {name}. Bazel ended with {status}. This job will be red")


def own_steps():
    """What this job has made or tried so far. It takes none of these from another."""
    found, errors = receipts.read(RATTLE)
    if errors:
        raise ValueError(errors[0])
    return found


def give(part, parts):
    """Pack this share, including the logic its pair made when the build supplied a key."""
    labels = mine(part, parts)
    wanted = {f"{steps_of(label)}.{kind}" for label in labels for kind in KINDS}
    pack(f"Part {part}", wanted, logic={WITH_LOGIC[label] for label in labels if label in WITH_LOGIC})


def pack(who, wanted, folder=GIVEN, *, logic=()):
    where = RATTLE / folder
    where.mkdir()
    given, found = {}, own_steps()
    wanted = wanted | {it.step for it in found if it.step in logic and it.key}
    for step in sorted({it.step for it in found if it.what == "began" and it.step in wanted}):
        earlier.tell(f"{who} doesn't give {step}, which didn't end.")
        wanted = wanted - {step}
    for it in found:
        if it.step not in wanted:
            continue
        if it.what == "taken" or not it.key or it.step in given:
            raise ValueError(f"{it.step} wasn't made once, from scratch, in this job")
        source = RATTLE / it.configuration / f"{it.step}.record" / f"{it.key}.tar"
        if source.is_symlink() or library.digest(source) != it.archive:
            raise ValueError(f"{it.step} isn't what its step made")
        given[it.step] = [it.key, it.archive, source.stat().st_size]
        (where / it.step).mkdir(parents=True)
        try:
            os.link(source, where / it.step / f"{it.key}.tar")
        except OSError:
            shutil.copyfile(source, where / it.step / f"{it.key}.tar")
    (where / "given.json").write_text(json.dumps(given, sort_keys=True, indent=1), encoding="utf-8")
    earlier.tell(f"{who} gives {len(given)} steps, {sum(size for *_, size in given.values()) / 1e9:.2f} GB.")
    if given:
        library.output("given", len(given))
    return given


def listed(text):
    """The steps that a part gives, each with its key, SHA-256 and size."""
    given = json.loads(text)
    if not isinstance(given, dict):
        raise ValueError("expected steps by name")
    for step, item in given.items():
        if not (
            (step in LOGICS or STEP.fullmatch(step))
            and isinstance(item, list)
            and len(item) == 3
            and all(isinstance(it, str) and HASH.fullmatch(it) for it in item[:2])
            and type(item[2]) is int
            and item[2] > 0
        ):
            raise ValueError(f"invalid entry for {step}")
    return given


def unpack(path, wanted, there, folder, present=()):
    """Put the wanted steps of one part into the folder. A damaged one is left out, and then made here."""
    placed = 0
    with zipfile.ZipFile(path) as archive:
        items = archive.infolist()
        given = listed(archive.read("given.json"))
        names = {"given.json"} | {f"{step}/{key}.tar" for step, (key, _, _) in given.items()}
        if len(items) != len(names) or {item.filename for item in items} != names:
            raise ValueError("the archive's files aren't those that its list names")
        for step, (key, digest, size) in given.items():
            target = folder / step / f"{key}.tar"
            if step not in wanted or step in there or target.exists() or target.relative_to(folder) in present:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            total, new = hashlib.sha256(), target.with_suffix(".new")
            try:
                with (
                    archive.open(f"{step}/{key}.tar") as source,
                    new.open("xb") as stream,
                ):

                    def write(block, total=total, stream=stream):
                        total.update(block)
                        stream.write(block)

                    target_proofs.transfer(source, write, size)
                if total.hexdigest() != digest:
                    raise ValueError("another SHA-256 than its list says")
                new.rename(target)
                placed += 1
            except (OSError, ValueError, EOFError, zipfile.BadZipFile) as why:
                earlier.tell(f"Making {step} here, since the copy is damaged. {why}")
            finally:
                new.unlink(missing_ok=True)  # also if the job's limit ends this
    return placed


def needed(part, parts):
    """The crates in the table that this part's targets need.

    A query follows both branches of a `select`, and one of them has BEFORE_PROOFS for nearly every test. That needs 51 of these
    crates, and never a proof of them. So go down by hand and leave it out, also in the part that builds it: in run 53114260998
    that one waited for 56 crates that no step of it used.
    """
    waiting = [label for label in tests.labels_of(int(part), int(parts)) if label != BEFORE_PROOFS]
    below = {}
    for line in tests.query(f"deps(set({' '.join(waiting)}))", *GRAPH, check=False):
        target = json.loads(line)  # a rule, a file that a rule makes, or one of the sources, below which there is nothing
        if rule := target.get("rule"):
            below[rule["name"]] = rule.get("ruleInput", ())
        elif made := target.get("generatedFile"):
            below[made["name"]] = [made["generatingRule"]]
    found, waiting = set(waiting), list(waiting)
    while waiting:
        new = set(below.get(waiting.pop(), ())) - found - {BEFORE_PROOFS}
        found |= new
        waiting += new
    return found & set(costs())


def running(makers, handing=HANDING):
    """Those that may still hand something over, out of makers by the names of their jobs, with the seconds since each began.

    One that waits for a machine may start hours later, so it isn't here. `handing` is the step after which a job has nothing
    more to give.
    """
    run = int(os.environ["GITHUB_RUN_ID"])
    jobs = earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs")
    going = [job for job in jobs if job["status"] == "in_progress"]
    done = {"name": handing, "status": "completed"}
    going = [job for job in going if not any(done.items() <= step.items() for step in job.get("steps", ()))]
    going = [(makers[job["name"]], job["started_at"].replace("Z", "+00:00")) for job in going if job["name"] in makers]
    return {maker: time.time() - datetime.fromisoformat(began).timestamp() for maker, began in going}


def worth_waiting(labels, makers, busy):
    """Whether some of these crates should be here before this part could have proved them itself.

    Its processors are idle meanwhile. In run 53013757558 three parts waited 13 to 16 minutes for one crate that takes less than
    a minute. A maker that is late may hand over any moment, until it is taken for lost.
    """
    seconds, saved, due = costs(), 0, {}
    for label in labels:
        if ages := [busy[maker] for maker in makers[label] if busy.get(maker, MOST_WAIT) < MOST_WAIT]:
            due[label] = max(USUAL - max(ages), EVERY)
    for label in sorted(due, key=due.get):  # by then this one is here too, with all before it
        saved += seconds[label] / os.cpu_count()
        if due[label] <= saved:
            return True
    return False


def take(part, parts, most=MOST_WAIT):
    """Wait for the other parts' steps while that is quicker than making them. All that arrives appears to Bazel at once."""
    part, parts, began = int(part), int(parts), time.monotonic()
    if part in ALONE:
        return
    shares = plan(table(), parts)
    labels = needed(part, parts) - set(shares[part])
    makers = {label: {other for other, its in shares.items() if label in its} for label in labels}
    with tempfile.TemporaryDirectory(dir=RATTLE / "build") as work:
        folder = Path(work, "steps")
        folder.mkdir()
        try:
            collect(labels, makers, folder, began + most)
        finally:
            # Also if the job's own limit ends this. A step gets its name only after its SHA-256 was checked.
            install(folder)
    got = {label for label in labels if arrived(RATTLE / TAKEN, label)}
    minutes = (time.monotonic() - began) / 60
    earlier.tell(f"Part {part} took {len(got)} of the {len(labels)} crates that it needs from others, in {minutes:.0f} minutes.")


def install(folder):
    """Keep the inputs of actions that ran with the early contracts. Never replace a file Bazel has seen."""
    dest = RATTLE / TAKEN
    if not dest.exists():
        folder.rename(dest)
        return
    for file in folder.rglob("*.tar"):
        target = dest / file.relative_to(folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.link(file, target)


def left(until, pause=0):
    """The seconds for a download that begins after this pause, or 0 if they may not be enough. Making the steps is better then."""
    seconds = until - time.monotonic() - pause
    return seconds if seconds >= ENOUGH else 0


def wait(until):
    """Until it is time to look again. Says whether there is any use in that."""
    if not left(until, EVERY):
        return False
    time.sleep(EVERY)
    return True


def arrived(folder, label):
    return any((folder / f"{steps_of(label)}.theorem").glob("*.tar"))


def collect(labels, makers, folder, until):
    run, there = int(os.environ["GITHUB_RUN_ID"]), {it.step for it in own_steps()}
    # A contract offered early needn't have run yet. Keep the exact file Bazel saw.
    # A different key from this run can still arrive alongside it.
    present = {file.relative_to(RATTLE / TAKEN) for file in (RATTLE / TAKEN).rglob("*.tar")}
    jobs = {f"test ({other})": other for others in makers.values() for other in others}
    tried, refused, hopeless = Counter(), 0, 0
    while labels and left(until):
        try:
            # Ask who runs first. Otherwise a job could hand over its steps and end between the two answers.
            busy = running(jobs)
            items = earlier.listing(f"runs/{run}/artifacts?per_page=100", "artifacts")
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"GitHub didn't list this run's jobs and artifacts. {why}")
            refused += 1
            if refused == TIMES or not wait(until):
                return
            continue
        for item in items:
            match = re.fullmatch(r"steps-(\d+)", str(item.get("name")))
            other = int(match[1]) if match else None
            wanted = {label for label in labels if other in makers[label]}
            if not wanted or tried[other] == TRIES:
                continue
            if not (seconds := left(until)):
                return
            tried[other] += 1
            path = folder.with_name(f"{other}.zip")
            try:
                if item["workflow_run"]["id"] != run or not library.usable(item, "", MOST_BYTES):
                    raise ValueError("not an artifact of this run, or one of an unexpected size")
                target_proofs.download(item, path, seconds)
                steps = {f"{steps_of(label)}.{kind}" for label in wanted for kind in KINDS}
                unpack(path, steps | set(WITH_LOGIC.values()), there, folder, present)
                tried[other] = TRIES
            except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
                earlier.tell(f"Could not take the steps of part {other}. {why}")
            finally:
                path.unlink(missing_ok=True)
            labels = {label for label in labels if not arrived(folder, label)}
        # An archive may be missing from the list for a moment after its upload has ended. So look once more before leaving.
        busy = {other: age for other, age in busy.items() if tried[other] < TRIES}
        hopeless = 0 if worth_waiting(labels, makers, busy) else hopeless + 1
        if not labels or hopeless == 2 or not wait(until):
            return


def lacking(share, steps):
    """What of its own share this job didn't make. Without this a second proof that fails would go unseen."""
    errors = [f"Bazel ended with {share['status']} for its share"] if share["status"] else []
    for label in share["labels"]:
        own = [it for it in steps if it.key and it.step in {f"{steps_of(label)}.{kind}" for kind in KINDS}]
        errors += [f"it took {it.step} of its own share" for it in own if it.what == "taken"]
        theorem = f"{steps_of(label)}.theorem"
        made = [it.early for it in own if it.what == "made" and it.step == theorem]
        if not made:
            errors.append(f"it didn't make {theorem} of its share")
        elif not any(made):
            errors.append(f"it made {theorem} of its share only after its tests had begun")
    return errors


def looked_at(name):
    """The steps of a job that had a share, each with whether it came before the tests, and what is wrong."""
    steps, errors = receipts.read(RATTLE)
    errors += receipts.faults(RATTLE, steps)  # first, since a step that didn't end is why others are missing
    try:
        share = json.loads(Path(f"share-{name}.json").read_text(encoding="utf-8"))
        found = [[*it] for it in steps]
        errors += [f"the receipt of {it[3]} isn't what it was before the tests" for it in share["early"] if it not in found]
        steps = [it._replace(early=row in share["early"]) for it, row in zip(steps, found, strict=True)]
        errors += lacking(share, steps)
    except (OSError, ValueError, LookupError, TypeError) as why:
        errors.append(f"nothing says what its share was. {why!r}")
    return steps, errors + [
        f"unexpected step {it.step}" for it in steps if it.key and it.step not in LOGICS and not STEP.fullmatch(it.step)
    ]


def report(part, tested):
    steps, errors = looked_at(part)
    receipts.report(f"steps-{part}.json", int(part), tested, steps, errors, shared=True)
    count = Counter(it.what for it in steps if it.key)
    earlier.tell(
        f"Of the crates in {TABLE.name}, part {part} made {count['made']} steps and took {count['taken']}. "
        f"In all its steps made {sum(len(it.outputs) for it in steps if it.what == 'made')} files to compare."
    )
    if errors:
        raise ValueError(f"part {part}: {errors[0]}")


def compare(folder):
    """Look at every report before saying that one is missing, since only a difference leaves the notice."""
    reports, errors = receipts.reports(folder, "steps")
    offered = {}
    if fresh := os.environ.get("FRESH_LAYERS"):
        try:
            offered = listed(fresh)
        except ValueError as why:
            errors.append(f"couldn't read the list of early steps. {why}")
        if offered.keys() != LAYERS:
            errors.append("the compiler didn't give the complete set of early steps")
    # Compare even an archive that every download missed. It cannot count towards the two independent makers.
    extra = {"shared": True, "steps": [], "offered": [(s, k, d) for s, (k, d, _) in offered.items()]}
    twice = receipts.compare(reports | {0: extra} if offered else reports)
    makers, taken = {}, [(part, it) for part, data in reports.items() for it in data["steps"] if it.what == "taken"]
    for part, data in reports.items():
        for it in data["steps"]:
            if it.what == "made" and it.early:
                makers.setdefault((it.step, it.key), set()).add(part)
    known = EXTRA | LOGICS | {f"{steps_of(label)}.{kind}" for label in costs() for kind in KINDS}
    for step, (key, _, _) in offered.items():
        if len(makers.get((step, key), ())) < 2:
            errors.append(f"two parts must also make {step} from the compiler job before their tests")
    for part, it in taken:
        if it.step not in known:
            errors.append(f"part {part} took {it.step}, whose crate isn't in {TABLE.name}")
        if (count := len(makers.get((it.step, it.key), ()))) < 2:
            why = f"two parts have to make with this key before their tests, not {count}"
            errors.append(f"part {part} took {it.step}, which {why}")
    if errors:
        # The key has the compressor's hash too. Two images of the machine can differ in that, and then only this job is red.
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}. If no other job is red, run all of them again")
    [results] = Path(folder).glob("results-1-of-*.json")
    count = int(results.stem.rpartition("-")[2])
    if set(reports) != set(range(1, count + 1)):
        raise ValueError(f"reports of parts {sorted(reports)}, not of 1 to {count}")
    if all(key for _, key in twice):  # several parts always make the logic's and the library's small crates, which have none
        raise ValueError("no two parts made the same file without a key, so none of those was compared")
    earlier.tell(f"{len(twice)} files of proof steps were made by two parts or more, with equal bytes.")
    if not taken:
        # As it should be if every part ran again. Otherwise the parts have proved their shares for nothing.
        print("::warning::No part of this run took a proof from another, so sharing only cost time")
    steps = {(it.step, it.key) for _, it in taken}
    earlier.tell(f"{len(steps)} steps were taken {len(taken)} times. Two parts or more made each from scratch, with equal bytes.")
    try:
        hint(folder)
    except Exception as why:  # whatever is wrong with the times, it says nothing of the proofs
        earlier.tell(f"Nobody can say which crates the table lacks. {why!r}")


def hint(folder):
    """Name the crates that fit the table and aren't in it, with the processor seconds of each part's theorem, the costliest first.
    proof_costs.py looked at the processes every 2 seconds. This only says where to look, so a file that is missing is no fault."""
    listed, found = {steps_of(label) for label in costs()}, {}
    for file in sorted(Path(folder).glob("proofs-*.json.gz")):
        try:
            part = int(file.name.removeprefix("proofs-").removesuffix(".json.gz"))
            steps = json.loads(gzip.decompress(file.read_bytes()))["steps"]
            for step, seconds in steps.items():
                crate = re.fullmatch(r"bazel-out/[^/]+/bin/(.+)\.theorem", step)
                if crate and crate[1] not in listed and LEAST <= seconds < 10**6:  # a part can make it in two configurations
                    its = found.setdefault(crate[1], {})
                    its[part] = its.get(part, 0) + seconds
        except (*kept_proofs.WRONG, TypeError, AttributeError, EOFError) as why:
            earlier.tell(f"{file.name} doesn't say what its part's steps cost. {why!r}")
    several = [(crate, sorted(its.items())) for crate, its in found.items() if len(its) > 1]
    several.sort(key=lambda each: (-sum(seconds for _, seconds in each[1]), each[0]))
    if crates := [f"{crate} ({', '.join(f'{seconds:.0f} s in part {part}' for part, seconds in its)})" for crate, its in several]:
        why = f"Two parts or more needed at least {LEAST} s for the theorem of these, but {TABLE.name} lacks them"
        earlier.tell(f"{why}: {'; '.join(crates)}")


def main(action, *args):
    if action in ("allowed", "report", "compare"):
        return {"allowed": allowed, "report": report, "compare": compare}[action](*args)
    try:
        {"prove": prove, "give": give, "take": take}[action](*args)
    except (*kept_proofs.WRONG, TypeError, RuntimeError, AssertionError) as why:
        earlier.tell(f"Going on without `{action}`, so this part makes more itself. {why!r}")


if __name__ == "__main__":
    main(*sys.argv[1:])
