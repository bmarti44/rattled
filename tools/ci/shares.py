# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The test jobs of a branch run prove large crates that several of them need two or four times in all, and hand them on.

    shares.py allowed              in the job before them, says whether this run may
    shares.py prove PART PARTS     proves this part's share, before any test runs on the machine
    shares.py give PART PARTS      packs those steps for the other parts
    shares.py take PART PARTS      waits for what this part's tests need from the others, if that is quicker than making it
    shares.py report PART TESTED   writes steps-PART.json, with the hashes of what the part's steps made or took
    shares.py compare FOLDER       in the last job, compares the reports of all parts

Two different parts prove each crate in shares.json from scratch, and four prove those of the library, before any test runs on
their machines. What a part makes later is compared too, but is no such copy. The others may take any copy. The last job is red
unless all copies and all that was taken have equal bytes. shares.json has the crates that at least two parts need and whose
theorem took 10 processor seconds or more. They are in groups that rest on much the same contracts, since a part first checks
those of every crate below its share. checked.sh finds a step only under its key, which covers the compiler, the command, the
environment and every input. A part never takes a step of its own share, and is red if it can't make one.

What isn't in the file, each part makes itself, without a key, which would take reading every input once more. Most of it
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
# Seconds that are enough for one archive. In run 52993165883 a part had all of them, 3 to 5 GB, in 40 to 125.
ENOUGH = 60
EVERY = 60  # seconds. All jobs of the repository together may ask GitHub 1,000 times an hour.
TIMES, TRIES = 3, 2  # how often GitHub may refuse its lists, and how often to fetch one archive
# A maker has handed over its share about USUAL after its job began: 16 to 29 minutes in runs 52993165883 and 53013757558, half
# of them within 20. One that needs longer than MOST_WAIT is taken for lost. GitHub calls a job whose machine is gone running
# for up to half an hour. No part waits longer than that either, since tests.yml ends `take` then, whatever it is doing.
USUAL, MOST_WAIT = 20 * 60, 30 * 60
MOST_BYTES = 8_000_000_000  # of one part's steps
STEP = re.compile(r"((?:[\w+-][\w.+-]*/)+[\w+-][\w.+-]*)\.(contracts|typing|theorem)")
HASH = receipts.HASH
WRONG = (*kept_proofs.WRONG, TypeError, AttributeError, EOFError)  # of a timing file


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
    early = [it.id for it in receipts.read(RATTLE)[0] if it.what == "made"]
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
    """Pack what this part was to prove. What it made besides is no other part's concern."""
    pack(f"Part {part}", {f"{steps_of(label)}.{kind}" for label in mine(part, parts) for kind in KINDS})


def pack(who, wanted):
    where = RATTLE / GIVEN
    where.mkdir()
    given, found = {}, own_steps()
    for step in sorted({it.step for it in receipts.unended(found) if it.step in wanted}):
        earlier.tell(f"{who} doesn't give {step}, which didn't end.")
        wanted = wanted - {step}
    for it in found:
        if it.what == "began" or it.step not in wanted:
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
                new.rename(target)
                placed += 1
            except (OSError, ValueError, EOFError, zipfile.BadZipFile) as why:
                earlier.tell(f"Making {step} here, since the copy is damaged. {why}")
            finally:
                new.unlink(missing_ok=True)  # also if the job's limit ends this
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
        if not labels or hopeless == 2 or not wait(until):
            return


def lacking(share, made, late, taken):
    """What of its own share this job didn't make. Without this a second proof that fails would go unseen."""
    faults = [f"Bazel ended with {share['status']} for its share"] if share["status"] else []
    for label in share["labels"]:
        steps = [f"{steps_of(label)}.{kind}" for kind in KINDS]
        faults += [f"it took {step} of its own share" for step in steps if step in taken]
        if steps[-1] not in made:
            faults.append(f"it didn't make {steps[-1]} of its share")
        elif {*made[steps[-1]]} <= {*late.get(steps[-1], ())}:
            faults.append(f"it made {steps[-1]} of its share only after its tests had begun")
    return faults


def report(part, tested):
    data, _ = looked_at(int(part), tested, without_key=True)
    Path(f"steps-{part}.json").write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    earlier.tell(
        f"Of the crates in {TABLE.name}, part {part} made {len(data['made'])} steps and took {len(data['taken'])}. "
        f"In all its steps made {len(data['files'])} files to compare."
    )
    if errors := data["errors"]:
        raise ValueError(f"part {part}: {errors[0]}")


def keep(kind, differs, it):
    """Two configurations can make the same step with the same key. If the files differ, `compare` leaves a notice."""
    if kind.setdefault(it.step, {}).setdefault(it.key, it.archive) != it.archive:
        differs.setdefault(it.step, {})[it.key] = it.archive
        return [f"two configurations have different files for {it.step} with the key {it.key}"]
    return []


def looked_at(name, tested, without_key=False):
    """The report of a job from its receipts, and the file of each step by its key. A partial report can still show that two
    copies differ, so there is one after a failure too. It never counts as a whole one. `without_key` is for a job whose every
    command of Bazel had the receipts on, and whose files the other jobs make too."""
    made, taken, differs, unended, late, files, early = {}, {}, {}, {}, {}, {}, set()
    found, errors = receipts.read(RATTLE)
    try:
        share = json.loads(Path(f"share-{name}.json").read_text(encoding="utf-8"))
        early = {*share["early"]}
    except (OSError, ValueError, KeyError, TypeError) as why:
        errors.append(f"nothing says what its share was. {why!r}")
        share = None
    left = receipts.unended(found)
    for it in left:
        if it.key:
            unended.setdefault(it.step, [])
            unended[it.step] += [it.key] if it.key not in unended[it.step] else []
        errors.append(receipts.said(it))
    for it in found:
        if it.what == "began" or not it.key:
            continue
        if not STEP.fullmatch(it.step):
            errors.append(f"unexpected step {it.step}")
            continue
        errors += keep(taken if it.what == "taken" else made, differs, it)
        record = RATTLE / it.configuration / f"{it.step}.record" / f"{it.key}.tar"
        files[it.key] = RATTLE / TAKEN / it.step / f"{it.key}.tar" if it.what == "taken" else record
    # If one configuration made it early and another late, it was made early.
    in_time = {(it.step, it.key) for it in found if it.what == "made" and it.id in early}
    for step, keys in made.items():
        if behind := [key for key in keys if (step, key) not in in_time]:
            late[step] = behind
    try:
        errors += lacking(share, made, late, taken) if share else []
    except (KeyError, TypeError) as why:
        errors.append(f"nothing says what its share was. {why!r}")
    errors += receipts.astray(RATTLE, found, without_key)
    data = {
        "part": name,
        "whole": tested == "success" and not errors,
        "made": made,
        "late": late,  # the keys of what it made only after its tests had begun
        "taken": taken,
        "differs": differs,  # the second file, where there are two for one key
        "unended": unended,  # the keys of each step that was refused, died or was stopped
        "errors": errors,
    }
    if without_key:
        data["files"] = receipts.files_of(found)
        data["open"] = sorted({f"{it.configuration}/{it.step}" for it in left})
    return data, files


def hashes(data, name, file, errors):
    """The step, key and SHA-256 of each entry that can be read. Another one that can't hides none of them."""
    its = data.get(name)
    if not isinstance(its, dict):
        errors.append(f"{file}: no list `{name}`")
        return
    for step, keys in its.items():
        for key, digest in keys.items() if isinstance(keys, dict) else [("", "")]:
            if STEP.fullmatch(step) and HASH.fullmatch(key) and isinstance(digest, str) and HASH.fullmatch(digest):
                yield step, key, digest
            else:
                errors.append(f"{file}: invalid hashes for {step} in `{name}`")


def keys_of(data, name, file, errors):
    """The same of a list that has only keys."""
    its = data.get(name)
    if not isinstance(its, dict):
        errors.append(f"{file}: no list `{name}`")
        return
    for step, keys in its.items():
        for key in keys if isinstance(keys, list) else [""]:
            if STEP.fullmatch(step) and isinstance(key, str) and HASH.fullmatch(key):
                yield step, key
            else:
                errors.append(f"{file}: invalid key for {step} in `{name}`")


def reported(folder, prefix):
    """What the reports in PREFIX-NAME.json say: who made each file of a step and key, which of that came late, all that was
    taken, each report and what is wrong. If two files of a step and key differ, or one job proved what another began and didn't
    end, this leaves the notice and ends. What can't be read comes after that."""
    makers, late, taken, unended, errors, reports = {}, set(), [], [], [], {}
    for file in sorted(Path(folder).glob(f"{prefix}-*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            part = data["part"]
            if str(part) != file.stem.removeprefix(f"{prefix}-"):
                raise ValueError("another part's report")
        except (OSError, ValueError, KeyError, TypeError) as why:
            errors.append(f"{file.name}: {why!r}")
            continue
        for name in ("made", "differs"):
            for step, key, digest in hashes(data, name, file.name, errors):
                makers.setdefault((step, key), {}).setdefault(digest, set()).add(part)
        taken += [(*its, part) for its in hashes(data, "taken", file.name, errors)]
        unended += [(*its, part) for its in keys_of(data, "unended", file.name, errors)]
        late |= {(*its, part) for its in keys_of(data, "late", file.name, errors)}
        reports[part] = data
        if data.get("whole") is not True:
            errors.append(f"part {part} has no whole report")

    for (step, key), digests in sorted(makers.items()):
        if len(digests) > 1:
            receipts.disagree(f"parts {sorted(set().union(*digests.values()))} made different files for {step} with the key {key}")
    handed = {}
    for step, key, digest, part in taken:
        if handed.setdefault((step, key), digest) != digest:  # which shows even if no maker left a report
            receipts.disagree(f"part {part} took another {step} than a part before it, with the key {key}")
        copies = makers.get((step, key), {})
        if copies and digest not in copies:
            receipts.disagree(f"part {part} took another {step} than was made, with the key {key}")
    for step, key, part in unended:
        if (step, key) in makers or (step, key) in handed:
            receipts.disagree(f"part {part} began {step} and didn't end it, but it was proved with the same key {key}")
    return makers, late, taken, reports, errors


def compare(folder):
    """Look at every report before saying that one is missing, since only a difference leaves the notice."""
    makers, late, taken, reports, errors = reported(folder, "steps")
    twice, unread = receipts.compare_files(reports)
    errors += unread
    known = {f"{steps_of(label)}.{kind}" for label in costs() for kind in KINDS}
    errors += [f"part {part} took {step}, whose crate isn't in {TABLE.name}" for step, _, _, part in taken if step not in known]
    for step, key, digest, part in taken:
        early = {maker for maker in makers.get((step, key), {}).get(digest, ()) if (step, key, maker) not in late}
        if len(early) < 2:
            why = f"two parts have to make with this key before their tests, not {len(early)}"
            errors.append(f"part {part} took {step}, which {why}")
    if errors:
        # The key has the compressor's hash too. Two images of the machine can differ in that, and then only this job is red.
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}. If no other job is red, run all of them again")
    [results] = Path(folder).glob("results-1-of-*.json")
    count = int(results.stem.rpartition("-")[2])
    if set(reports) != set(range(1, count + 1)):
        raise ValueError(f"reports of parts {sorted(reports)}, not of 1 to {count}")
    if not twice:  # several parts always make the logic's and the library's small crates
        raise ValueError("no two parts made the same file, so nothing was compared")
    earlier.tell(f"{len(twice)} files of proof steps were made by two parts or more, with equal bytes.")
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
                if crate and crate[1] not in listed and seconds >= LEAST:  # a part can make it in two configurations
                    its = found.setdefault(crate[1], {})
                    its[part] = its.get(part, 0) + seconds
        except WRONG as why:
            earlier.tell(f"{file.name} doesn't say what its part's steps cost. {why!r}")
    several = [(crate, sorted(its.items())) for crate, its in found.items() if len(its) > 1]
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
