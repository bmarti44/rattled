# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The test jobs of a branch run prove large crates that several of them need two or four times in all, and hand them on.

    shares.py allowed              in the job before them, says whether this run may
    shares.py prove PART PARTS     proves this part's share, before any test runs on the machine
    shares.py give PART PARTS      packs those steps for the other parts
    shares.py take PART PARTS      waits for what this part's tests need from the others, if that is quicker than making it
    shares.py report PART TESTED   writes steps-PART.json, with the hashes of what the part made or took
    shares.py compare FOLDER       in the last job, compares the reports of all parts

Two different parts prove each crate in shares.json from scratch, and four prove those of the library. The others may take any
copy. The last job is red unless all copies and all that was taken have equal bytes. shares.json has the crates that at least
two parts need and whose theorem took 10 processor seconds or more. They are in groups that rest on much the same contracts,
since a part first checks those of every crate below its share. checked.sh finds a step only under its key, which covers the
compiler, the command, the environment and every input. A part never takes a step of its own share, and is red if it can't
make one.

What isn't in the file, each part makes itself, without checked.sh and so without a key, which would take reading every input
once more. Most of it several parts make. All parts have the same commit, compiler and options, so a file has to be the same in
each of them. The last job is red if the same file of a proof step differs between two parts.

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
import proof_costs
import shared_library as library
import target_proofs
import tests

RATTLE = kept_proofs.RATTLE
TABLE = tests.SHARES  # the groups, with what each crate's theorem costs in processor seconds
MODE = tests.SHARING
BEFORE_PROOFS = "//tests/before_proofs:before_proofs"
GRAPH = ("--output=streamed_jsonproto", "--keep_going")
HANDING = "Hand them to the other parts"  # the step of tests.yml after which a job has nothing more to give
GIVEN, TAKEN = "build/given-steps", "build/run-steps"
KINDS = ("contracts", "typing", "theorem")
# These run tests that read the library's .oantt files, which no step hands over. So they take nothing and prove the library
# themselves. All of them hand it to the others.
ALONE = tests.VARIANTS_PARTS
LIBRARY = "//library/"
# This part builds what lets nothing run beside it while the others prove their shares. It needs no proof. Then it takes theirs.
EARLY = {tests.LONELY_PART: [f"{tests.LONELY}:large_code{name}_test" for name in ("", ".baseline", "_optimized")]}
LEAST = 10  # processor seconds of a theorem from which on a crate belongs in the table, if two parts or more need it
EVERY = 60  # seconds. All jobs of the repository together may ask GitHub 1,000 times an hour.
TIMES, TRIES = 3, 2  # how often GitHub may refuse its lists, and how often to fetch one archive
# A maker has handed over its share about USUAL after its job began: 16 to 29 minutes in runs 52993165883 and 53013757558, half
# of them within 20. One that needs longer than MOST_WAIT is taken for lost. GitHub calls a job whose machine is gone running
# for up to half an hour. No part waits longer than that either.
USUAL, MOST_WAIT = 20 * 60, 30 * 60
MOST_BYTES = 8_000_000_000  # of one part's steps
STEP = re.compile(r"((?:[\w+-][\w.+-]*/)+[\w+-][\w.+-]*)\.(contracts|typing|theorem)")
HASH = re.compile("[0-9a-f]{64}")
WRONG = (*kept_proofs.WRONG, TypeError, AttributeError, EOFError)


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
    build(part, mine(part, parts), tests.shared(), early=EARLY.get(int(part), []))


def build(name, labels, *options, early=()):
    """Leaves share-NAME.json for the report, which is red without it. A failure here doesn't keep the tests from running."""
    file = Path(f"share-{name}.json")
    file.unlink(missing_ok=True)
    # A crate that was renamed since the table was made is left to the jobs that need it.
    found = set(tests.query(" + ".join(labels), "--keep_going", check=False)) if labels else set()
    if gone := [label for label in labels if label not in found]:
        earlier.tell(f"No longer a target, so correct the table of shares: {', '.join(gone)}")
    if labels and not found:
        raise ValueError("Bazel's query named no crate of this share")  # and without a note the report is red
    labels, status = [label for label in labels if label in found], 0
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
    file.write_text(json.dumps({"labels": labels, "status": status}), encoding="utf-8")
    if status:
        earlier.tell(f"Could not prove the share of {name}. Bazel ended with {status}. This job will be red")


def records():
    """Each folder that checked.sh wrote for a step, with the step's path. Two configurations can have the same step."""
    root = RATTLE / "bazel-out"
    for folder in sorted(root.glob("*/bin/**/*.record")):
        if folder.is_dir() and not any(part.endswith((".runfiles", ".cache")) for part in folder.parts):
            yield (
                str(Path(*folder.relative_to(root).parts[2:])).removesuffix(".record"),
                folder,
            )


def entry_of(step, folder):
    """The key of a step, whether this job took it, and the file with its bytes."""
    if not STEP.fullmatch(step):
        raise ValueError(f"unexpected step {step}")
    entry = kept_proofs.only(folder)
    if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", entry.name) or entry.is_symlink() or not entry.is_file():
        raise ValueError(f"unknown record {entry}")
    taken = entry.suffix == ".taken"
    source = RATTLE / TAKEN / step / f"{entry.stem}.tar" if taken else entry
    if source.is_symlink() or not source.is_file() or not source.stat().st_size or (taken and entry.stat().st_size):
        raise ValueError(f"no proof for {entry}")
    return entry.stem, taken, source


def give(part, parts):
    """Pack what this part was to prove. What it made besides is no other part's concern."""
    pack(f"Part {part}", {f"{steps_of(label)}.{kind}" for label in mine(part, parts) for kind in KINDS})


def pack(who, wanted):
    where = RATTLE / GIVEN
    where.mkdir()
    given = {}
    for step, folder in records():
        if step not in wanted:
            continue
        if kept_proofs.unfinished(folder):
            earlier.tell(f"{who} doesn't give {step}, which didn't end.")
            continue
        key, taken, source = entry_of(step, folder)
        if taken or step in given:
            raise ValueError(f"{step} wasn't made once, from scratch, in this job")
        given[step] = [key, library.digest(source), source.stat().st_size]
        (where / step).mkdir(parents=True)
        try:
            os.link(source, where / step / f"{key}.tar")
        except OSError:
            shutil.copyfile(source, where / step / f"{key}.tar")
    (where / "given.json").write_text(json.dumps(given, sort_keys=True, indent=1), encoding="utf-8")
    earlier.tell(f"{who} gives {len(given)} steps, {sum(size for *_, size in given.values()) / 1e9:.2f} GB.")
    if given:
        library.output("given", len(given))


def listed(text):
    """The steps that a part gives, each with its key, SHA-256 and size."""
    given = json.loads(text)
    if not isinstance(given, dict):
        raise ValueError("expected steps by name")
    for step, item in given.items():
        if not (
            STEP.fullmatch(step)
            and isinstance(item, list)
            and len(item) == 3
            and all(isinstance(it, str) and HASH.fullmatch(it) for it in item[:2])
            and type(item[2]) is int
            and item[2] > 0
        ):
            raise ValueError(f"invalid entry for {step}")
    return given


def unpack(path, wanted, there, folder):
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
            if step not in wanted or step in there or target.exists():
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
            except (OSError, ValueError, EOFError, zipfile.BadZipFile) as why:
                new.unlink(missing_ok=True)
                earlier.tell(f"Making {step} here, since the copy is damaged. {why}")
                continue
            new.rename(target)
            placed += 1
    return placed


def needed(part, parts):
    """The crates in the table that this part's targets need.

    A query follows both branches of a `select`. One of them has the tests of BEFORE_PROOFS, which need 51 of these crates and
    which no part asks for. So go down by hand and leave that branch out.
    """
    waiting = tests.labels_of(int(part), int(parts))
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
            folder.rename(RATTLE / TAKEN)
    got = {label for label in labels if arrived(RATTLE / TAKEN, label)}
    minutes = (time.monotonic() - began) / 60
    earlier.tell(f"Part {part} took {len(got)} of the {len(labels)} crates that it needs from others, in {minutes:.0f} minutes.")


def arrived(folder, label):
    return any((folder / f"{steps_of(label)}.theorem").glob("*.tar"))


def collect(labels, makers, folder, until):
    run, there = int(os.environ["GITHUB_RUN_ID"]), {step for step, _ in records()}
    jobs = {f"test ({other})": other for others in makers.values() for other in others}
    tried, refused, hopeless = Counter(), 0, 0
    while labels:
        try:
            # Ask who runs first. Otherwise a job could hand over its steps and end between the two answers.
            busy = running(jobs)
            items = earlier.listing(f"runs/{run}/artifacts?per_page=100", "artifacts")
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"GitHub didn't list this run's jobs and artifacts. {why}")
            refused += 1
            if refused == TIMES:
                return
            time.sleep(EVERY)
            continue
        for item in items:
            match = re.fullmatch(r"steps-(\d+)", str(item.get("name")))
            other = int(match[1]) if match else None
            wanted = {label for label in labels if other in makers[label]}
            if not wanted or tried[other] == TRIES:
                continue
            tried[other] += 1
            path = folder.with_name(f"{other}.zip")
            try:
                if item["workflow_run"]["id"] != run or not library.usable(item, "", MOST_BYTES):
                    raise ValueError("not an artifact of this run, or one of an unexpected size")
                target_proofs.download(item, path)
                unpack(path, {f"{steps_of(label)}.{kind}" for label in wanted for kind in KINDS}, there, folder)
                tried[other] = TRIES
            except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
                earlier.tell(f"Could not take the steps of part {other}. {why}")
            finally:
                path.unlink(missing_ok=True)
            labels = {label for label in labels if not arrived(folder, label)}
        # An archive may be missing from the list for a moment after its upload has ended. So look once more before leaving.
        busy = {other: age for other, age in busy.items() if tried[other] < TRIES}
        hopeless = 0 if worth_waiting(labels, makers, busy) else hopeless + 1
        if not labels or hopeless == 2 or time.monotonic() > until:
            return
        time.sleep(EVERY)


def lacking(name, made, taken):
    """What of its own share this job didn't make. Without this a second proof that fails would go unseen."""
    share = json.loads(Path(f"share-{name}.json").read_text(encoding="utf-8"))
    faults = [f"Bazel ended with {share['status']} for its share"] if share["status"] else []
    for label in share["labels"]:
        steps = [f"{steps_of(label)}.{kind}" for kind in KINDS]
        faults += [f"it took {step} of its own share" for step in steps if step in taken]
        if steps[-1] not in made:
            faults.append(f"it didn't make {steps[-1]} of its share")
    return faults


def report(part, tested):
    data, _ = looked_at(int(part), tested)
    data["others"] = {}
    try:
        others(part, data["others"])
    except WRONG as why:
        data["errors"].append(f"not every file of the crates without a key has a hash. {why!r}")
        data["whole"] = False
    Path(f"steps-{part}.json").write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    earlier.tell(
        f"Of the crates in {TABLE.name}, part {part} made {len(data['made'])} steps and took {len(data['taken'])}. "
        f"Of the others it has {len(data['others'])} files to compare."
    )
    if errors := data["errors"]:
        raise ValueError(f"part {part}: {errors[0]}")


def others(part, found):
    """Adds to `found` one hash for each file of a proof step whose crate isn't in the table. tests.py has read most of them,
    and hashed all but the compiler's name at the start, which the parts get from one job. Bazel moves a file to its place only
    when its step has ended, so one that was stopped leaves no half of a file here."""
    try:
        known = json.loads(gzip.decompress(Path(f"proofs-{part}.json.gz").read_bytes()))["outputs"]
    except WRONG as why:
        earlier.tell(f"Hashing the files of the crates without a key again. {why!r}")
        known = {}
    for path in proof_costs.without_key(RATTLE):
        name = os.path.relpath(path, RATTLE)
        its = known.get(name) or proof_costs.hash_file(path)[1:]
        found[name] = hashlib.sha256(json.dumps(list(its)).encode()).hexdigest()


def looked_at(name, tested):
    """The report of a job, and the file of each step by its key. A partial report can still show that two copies differ, so
    there is one after a failure too. It never counts as a whole one."""
    made, taken, differs, unended, errors, files = {}, {}, {}, {}, [], {}
    try:
        for step, key in kept_proofs.unended(RATTLE):
            unended.setdefault(step, []).append(key)
            errors.append(f"{step} began with the key {key} and didn't end")
    except (OSError, ValueError) as why:
        errors.append(f"nothing says which steps began. {why!r}")
    for step, folder in records():
        if step in unended and kept_proofs.unfinished(folder):
            continue
        try:
            key, was_taken, source = entry_of(step, folder)
            digest = library.digest(source)
            # Two configurations can make the same step with the same key. If the files differ, `compare` leaves a notice.
            if (taken if was_taken else made).setdefault(step, {}).setdefault(key, digest) != digest:
                differs.setdefault(step, {})[key] = digest
                raise ValueError(f"two configurations have different files for {step} with the key {key}")
            files[key] = source
        except (OSError, ValueError) as why:
            errors.append(str(why))
    try:
        errors += lacking(name, made, taken)
    except (OSError, ValueError, KeyError, TypeError) as why:
        errors.append(f"nothing says what its share was. {why!r}")
    data = {
        "part": name,
        "whole": tested == "success" and not errors,
        "made": made,
        "taken": taken,
        "differs": differs,  # the second file, where there are two for one key
        "unended": unended,  # the keys of each step that was refused, died or was stopped
        "errors": errors,
    }
    return data, files


def disagree(why):
    Path(f"{library.STOP}.txt").write_text(why + "\n", encoding="utf-8")
    raise ValueError(f"{why}. Run all jobs again from scratch")


def reported(folder, prefix):
    """What the reports in PREFIX-NAME.json say: who made each file of a step and key, all that was taken, each readable report
    and what is wrong. If two files of a step and key differ, or one job proved what another began and didn't end, this leaves
    the notice and ends."""
    makers, taken, unended, errors, reports = {}, [], [], [], {}
    for file in sorted(Path(folder).glob(f"{prefix}-*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            part = data["part"]
            if str(part) != file.stem.removeprefix(f"{prefix}-"):
                raise ValueError("another part's report")
            for name in ("made", "taken", "differs"):
                for step, keys in data[name].items():
                    for key, digest in keys.items():
                        if not (STEP.fullmatch(step) and HASH.fullmatch(key) and HASH.fullmatch(digest)):
                            raise ValueError(f"invalid hashes for {step}")
                        if name == "taken":
                            taken.append((step, key, digest, part))
                        else:
                            makers.setdefault((step, key), {}).setdefault(digest, set()).add(part)
            for step, keys in data["unended"].items():
                for key in keys:
                    if not (STEP.fullmatch(step) and HASH.fullmatch(key)):
                        raise ValueError(f"invalid key for {step}")
                    unended.append((step, key, part))
            reports[part] = data
            if data["whole"] is not True:
                errors.append(f"part {part} has no whole report")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as why:
            errors.append(f"{file.name}: {why!r}")

    for (step, key), digests in sorted(makers.items()):
        if len(digests) > 1:
            disagree(f"parts {sorted(set().union(*digests.values()))} made different files for {step} with the key {key}")
    handed = {}
    for step, key, digest, part in taken:
        if handed.setdefault((step, key), digest) != digest:  # which shows even if no maker left a report
            disagree(f"part {part} took another {step} than a part before it, with the key {key}")
        copies = makers.get((step, key), {})
        if copies and digest not in copies:
            disagree(f"part {part} took another {step} than was made, with the key {key}")
    for step, key, part in unended:
        if (step, key) in makers or (step, key) in handed:
            disagree(f"part {part} began {step} and didn't end it, but it was proved with the same key {key}")
    return makers, taken, reports, errors


def unlike(reports):
    """Compares what several parts made without a key. Gives the files that two parts or more have, and what is wrong."""
    first, twice, errors = {}, set(), []
    for part, data in reports.items():
        its = data.get("others")
        if not isinstance(its, dict) or not all(
            proof_costs.PROOF.fullmatch(path) and isinstance(digest, str) and HASH.fullmatch(digest) for path, digest in its.items()
        ):
            errors.append(f"part {part} has no whole list of the files without a key")
            continue
        for path, digest in its.items():
            other, known = first.setdefault(path, (part, digest))
            if known != digest:
                disagree(f"parts {other} and {part} made different files for {path}")
            if other != part:
                twice.add(path)
    return twice, errors


def compare(folder):
    """Look at every report before saying that one is missing, since only a difference leaves the notice."""
    makers, taken, reports, errors = reported(folder, "steps")
    twice, unread = unlike(reports)
    errors += unread
    known = {f"{steps_of(label)}.{kind}" for label in costs() for kind in KINDS}
    errors += [f"part {part} took {step}, whose crate isn't in {TABLE.name}" for step, _, _, part in taken if step not in known]
    for step, key, digest, part in taken:
        copies = makers.get((step, key), {})
        if len(copies.get(digest, ())) < 2:
            errors.append(f"part {part} took {step}, which two parts have to make with this key, not {len(copies.get(digest, ()))}")
    if errors:
        # The key has the compressor's hash too. Two images of the machine can differ in that, and then only this job is red.
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}. If no other job is red, run all of them again")
    [results] = Path(folder).glob("results-1-of-*.json")
    count = int(results.stem.rpartition("-")[2])
    if set(reports) != set(range(1, count + 1)):
        raise ValueError(f"reports of parts {sorted(reports)}, not of 1 to {count}")
    if not twice:  # several parts always make the logic's and the library's small crates
        raise ValueError(f"no two parts have a file in common of the crates that aren't in {TABLE.name}, so nothing compared those")
    earlier.tell(f"{len(twice)} files of proof steps without a key were made by two parts or more, with equal bytes.")
    if not taken:
        # As it should be if every part ran again. Otherwise the parts have proved their shares for nothing.
        print("::warning::No part of this run took a proof from another, so sharing only cost time")
    steps = {(step, key) for step, key, _, _ in taken}
    earlier.tell(f"{len(steps)} steps were taken {len(taken)} times. Two parts or more made each from scratch, with equal bytes.")
    if found := fitting(folder):
        crates = [f"{crate} ({', '.join(f'{seconds:.0f} s in part {part}' for part, seconds in its)})" for crate, its in found]
        why = f"Two parts or more needed at least {LEAST} s for the theorem of these, but {TABLE.name} lacks them"
        earlier.tell(f"{why}: {'; '.join(crates)}")


def fitting(folder):
    """The crates that fit the table and aren't in it, with the processor seconds of each part's theorem, the costliest first.
    proof_costs.py looked at the processes every 2 seconds. This only says where to look, so a file that is missing is no fault."""
    listed, found = {steps_of(label) for label in costs()}, {}
    for file in sorted(Path(folder).glob("proofs-*.json.gz")):
        try:
            part = int(file.name.removeprefix("proofs-").removesuffix(".json.gz"))
            steps = json.loads(gzip.decompress(file.read_bytes()))["steps"]
            for step, seconds in steps.items():
                crate = re.fullmatch(r"bazel-out/[^/]+/bin/(.+)\.theorem", step)
                if crate and crate[1] not in listed and seconds >= LEAST:
                    found.setdefault(crate[1], []).append((part, seconds))
        except WRONG as why:
            earlier.tell(f"{file.name} doesn't say what its part's steps cost. {why!r}")
    several = [(crate, sorted(its)) for crate, its in found.items() if len(its) > 1]
    return sorted(several, key=lambda each: (-sum(seconds for _, seconds in each[1]), each[0]))


def main(action, *args):
    if action in ("allowed", "report", "compare"):
        return {"allowed": allowed, "report": report, "compare": compare}[action](*args)
    try:
        {"prove": prove, "give": give, "take": take}[action](*args)
    except (*kept_proofs.WRONG, TypeError, RuntimeError, AssertionError) as why:
        earlier.tell(f"Going on without `{action}`, so this part makes more itself. {why!r}")


if __name__ == "__main__":
    main(*sys.argv[1:])
