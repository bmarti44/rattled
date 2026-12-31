# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The test jobs of a branch run prove the crates that several of them need twice in all, and hand each other the results.

    shares.py allowed              in the job before them, says whether this run may
    shares.py prove PART PARTS     proves this part's share, before any test runs on the machine
    shares.py give PART PARTS      packs those steps for the other parts
    shares.py take PART PARTS      waits for what this part's tests need from the others
    shares.py report PART TESTED   writes steps-PART.json, with the hash of each step that the part made or took
    shares.py compare FOLDER       in the last job, compares the reports of all parts

Two different parts prove each of these crates from scratch, and the others may take either copy. The last job is red unless
both copies and all that was taken have equal bytes. checked.sh finds a step only under its key, which covers the compiler,
the command, the environment and every input. A part never takes a step of its own share, and is red if it can't make one.

Only a branch other than main does this, on GitHub's own machines, and only in the first attempt are steps handed over. A part
that runs again proves its share and reports again, but makes all else itself. main, tags, releases and trials never share.
A step that is missing, late or damaged is made by the part that needs it, so that only costs time.
"""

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
from pathlib import Path

import earlier
import kept_proofs
import shared_library as library
import target_proofs

RATTLE = kept_proofs.RATTLE
TABLE = Path(__file__).with_name("shares.json")  # what each crate's theorem costs, in processor seconds
MODE = "--define=checked=run"
HANDING = "Hand them to the other parts"  # the step of tests.yml after which a job has nothing more to give
GIVEN, TAKEN = "build/given-steps", "build/run-steps"
KINDS = ("contracts", "typing", "theorem")
# These two run tests that read the library's .oantt files, which no step hands over. So they take nothing and have no share.
# They prove the library themselves, with the same keys, which gives the last job more copies of it to compare.
ALONE = (4, 7)
EVERY = 45  # seconds. All jobs of the repository together may ask GitHub 1,000 times an hour.
MOST_WAIT = 15 * 60
MOST_BYTES = 8_000_000_000  # of one part's steps
STEP = re.compile(r"((?:[\w+-][\w.+-]*/)+[\w+-][\w.+-]*)\.(contracts|typing|theorem)")
HASH = re.compile("[0-9a-f]{64}")


def table():
    return json.loads(TABLE.read_text(encoding="utf-8"))


def plan(costs, parts):
    """The crates of each part. Every crate has two parts, and each job works this out for itself."""
    load = {part: 0.0 for part in range(1, parts + 1) if part not in ALONE}
    chosen = {part: [] for part in range(1, parts + 1)}
    for label in sorted(costs, key=lambda label: (-costs[label], label)):
        for part in sorted(load, key=lambda part: (load[part], part))[:2]:
            chosen[part].append(label)
            load[part] += costs[label]
    return chosen


def steps_of(label):
    """The paths of a crate's outputs below bazel-bin, without the ending."""
    package, _, name = label.removeprefix("//").partition(":")
    return f"{package}/{name}"


def mine(part, parts):
    return plan(table(), int(parts))[int(part)]


def allowed():
    """A run that found two different files for one step leaves a notice. Until it is gone, each part proves everything."""
    try:
        since = library.last_disagreement()
    except (*kept_proofs.WRONG, TypeError) as why:
        since = f"unknown, since GitHub gave no list. {why}"
    if since:
        earlier.tell(f"The parts share no proofs, since an earlier run found a disagreement: {since}")
    else:
        library.output("sharing", "yes")


def prove(part, parts):
    """Leaves share-PART.json for the report, which is red without it. A failure here doesn't keep the tests from running."""
    import tests

    labels, file = mine(part, parts), Path(f"share-{part}.json")
    file.unlink(missing_ok=True)
    # A crate that was renamed since the table was made is left to the parts that need it.
    found = set(tests.query(" + ".join(labels), "--keep_going", check=False)) if labels else set()
    if gone := [label for label in labels if label not in found]:
        earlier.tell(f"No longer a target, so correct {TABLE.name}: {', '.join(gone)}")
    labels, status = [label for label in labels if label in found], 0
    if labels:
        profile = Path(f"profile-share-{part}.gz").resolve()
        command = [
            "timeout",
            "--kill-after=1m",
            "60m",
            "bazelisk",
            "build",
            "--noshow_progress",
            "--keep_going",
            MODE,
        ]
        command += ["--output_groups=crate_theorem", f"--profile={profile}", *labels]
        status = subprocess.run(command, cwd=RATTLE).returncode
    file.write_text(json.dumps({"labels": labels, "status": status}), encoding="utf-8")
    if status:
        earlier.tell(f"Part {part} could not prove its share. Bazel ended with {status}. This job will be red")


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
    [entry] = folder.iterdir()
    if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", entry.name) or entry.is_symlink() or not entry.is_file():
        raise ValueError(f"unknown record {entry}")
    taken = entry.suffix == ".taken"
    source = RATTLE / TAKEN / step / f"{entry.stem}.tar" if taken else entry
    if source.is_symlink() or not source.is_file() or not source.stat().st_size or (taken and entry.stat().st_size):
        raise ValueError(f"no proof for {entry}")
    return entry.stem, taken, source


def give(part, parts):
    """Pack what this part was to prove. What it made besides is no other part's concern."""
    where = RATTLE / GIVEN
    where.mkdir()
    wanted = {f"{steps_of(label)}.{kind}" for label in mine(part, parts) for kind in KINDS}
    given = {}
    for step, folder in records():
        if step not in wanted:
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
    earlier.tell(f"Part {part} gives {len(given)} steps, {sum(size for *_, size in given.values()) / 1e9:.2f} GB.")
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
    """The crates in the table that this part's targets need."""
    import tests

    labels, there = tests.labels_of(int(part), int(parts)), set(table())
    text = f"set({' '.join(labels)})"
    return there & set(tests.query(f"deps({text})", "--keep_going", check=False))


def running():
    """The parts that may still hand something over. One that waits for a machine may start hours later, so it isn't here."""
    run = int(os.environ["GITHUB_RUN_ID"])
    jobs = earlier.listing(f"runs/{run}/attempts/1/jobs?per_page=100", "jobs")
    going = [job for job in jobs if job["status"] == "in_progress"]
    done = {"name": HANDING, "status": "completed"}
    going = [job for job in going if not any(done.items() <= step.items() for step in job.get("steps", ()))]
    found = (re.fullmatch(r"test \((\d+)\)", job["name"]) for job in going)
    return {int(match[1]) for match in found if match}


def take(part, parts, most=MOST_WAIT):
    """Wait for the other parts' steps, but never for long. All that arrives appears to Bazel at once."""
    part, began, run = int(part), time.monotonic(), int(os.environ["GITHUB_RUN_ID"])
    if part in ALONE:
        return
    shares = plan(table(), int(parts))
    labels = needed(part, parts) - set(shares[part])
    there = {step for step, _ in records()}
    makers = {label: {other for other, its in shares.items() if label in its} for label in labels}
    asked = {other for its in makers.values() for other in its}
    earlier.tell(f"Part {part} needs {len(labels)} crates that other parts prove, and can ask {len(asked)} of them.")
    placed, tried = 0, set()
    with tempfile.TemporaryDirectory(dir=RATTLE / "build") as work:
        folder = Path(work, "steps")
        folder.mkdir()
        while labels:
            try:
                # Ask who runs first. Otherwise a job could hand over its steps and end between the two answers.
                busy = running()
                items = earlier.listing(f"runs/{run}/artifacts?per_page=100", "artifacts")
            except (*kept_proofs.WRONG, TypeError) as why:
                earlier.tell(f"GitHub didn't list this run's jobs and artifacts. {why}")
                busy, items = asked, []
            for item in items:
                match = re.fullmatch(r"steps-(\d+)", str(item.get("name")))
                other = int(match[1]) if match else None
                if other in tried or not any(other in makers[label] for label in labels):
                    continue
                tried.add(other)
                path = Path(work, f"{other}.zip")
                try:
                    if item["workflow_run"]["id"] != run or not library.usable(item, "", MOST_BYTES):
                        raise ValueError("not an artifact of this run, or one of an unexpected size")
                    target_proofs.download(item, path)
                    wanted = {f"{steps_of(label)}.{kind}" for label in labels if other in makers[label] for kind in KINDS}
                    placed += unpack(path, wanted, there, folder)
                except (
                    *kept_proofs.WRONG,
                    TypeError,
                    RuntimeError,
                    EOFError,
                    subprocess.TimeoutExpired,
                ) as why:
                    earlier.tell(f"Could not take the steps of part {other}. {why}")
                finally:
                    path.unlink(missing_ok=True)
                labels = {label for label in labels if not any((folder / f"{steps_of(label)}.theorem").glob("*.tar"))}
            hope = {label for label in labels if makers[label] & busy - tried}
            if not hope or time.monotonic() - began > most:
                break
            time.sleep(EVERY)
        folder.rename(RATTLE / TAKEN)
    late = f" Making {len(labels)} crates here that didn't come." if labels else ""
    earlier.tell(f"Took {placed} steps after {time.monotonic() - began:.0f} seconds.{late}")


def lacking(part, made, taken):
    """What of its own share this part didn't make. Without this a second proof that fails would go unseen."""
    share = json.loads(Path(f"share-{part}.json").read_text(encoding="utf-8"))
    faults = [f"Bazel ended with {share['status']} for its share"] if share["status"] else []
    for label in share["labels"]:
        steps = [f"{steps_of(label)}.{kind}" for kind in KINDS]
        faults += [f"it took {step} of its own share" for step in steps if step in taken]
        if steps[-1] not in made:
            faults.append(f"it didn't make {steps[-1]} of its share")
    return faults


def report(part, tested):
    """Also after a failure, since a partial report can still show that two copies differ. It never counts as a whole one."""
    made, taken, errors = {}, {}, []
    for step, folder in records():
        try:
            key, was_taken, source = entry_of(step, folder)
            (taken if was_taken else made).setdefault(step, {})[key] = library.digest(source)
        except (OSError, ValueError) as why:
            errors.append(str(why))
    try:
        errors += lacking(part, made, taken)
    except (OSError, ValueError, KeyError, TypeError) as why:
        errors.append(f"nothing says what its share was. {why!r}")
    data = {
        "part": int(part),
        "whole": tested == "success" and not errors,
        "made": made,
        "taken": taken,
        "errors": errors,
    }
    Path(f"steps-{part}.json").write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    earlier.tell(f"Part {part} made {len(made)} steps and took {len(taken)}.")
    if errors:
        raise ValueError(f"part {part}: {errors[0]}")


def compare(folder):
    """Look at every report before saying that one is missing, since only a difference leaves the notice."""
    folder = Path(folder)
    makers, taken, errors, reports = {}, [], [], {}
    for file in sorted(folder.glob("steps-*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            part = int(file.stem.removeprefix("steps-"))
            if data["part"] != part:
                raise ValueError("another part's report")
            for name in ("made", "taken"):
                for step, keys in data[name].items():
                    for key, digest in keys.items():
                        if not (STEP.fullmatch(step) and HASH.fullmatch(key) and HASH.fullmatch(digest)):
                            raise ValueError(f"invalid hashes for {step}")
                        if name == "made":
                            makers.setdefault((step, key), {}).setdefault(digest, set()).add(part)
                        else:
                            taken.append((step, key, digest, part))
            reports[part] = data["whole"]
            if data["whole"] is not True:
                errors.append(f"part {part} has no whole report")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as why:
            errors.append(f"{file.name}: {why!r}")

    def disagree(why):
        Path(f"{library.STOP}.txt").write_text(why + "\n", encoding="utf-8")
        raise ValueError(f"{why}. Run all jobs again from scratch")

    for (step, key), digests in sorted(makers.items()):
        if len(digests) > 1:
            disagree(f"parts {sorted(set().union(*digests.values()))} made different files for {step} with the key {key}")
    for step, key, digest, part in taken:
        copies = makers.get((step, key), {})
        if copies and digest not in copies:
            disagree(f"part {part} took another {step} than was made, with the key {key}")
        if len(copies.get(digest, ())) < 2:
            errors.append(f"part {part} took {step}, which two parts have to make, not {len(copies.get(digest, ()))}")
    if errors:
        raise ValueError(f"{len(errors)} faults in the reports. {errors[0]}")
    [results] = folder.glob("results-1-of-*.json")
    count = int(results.stem.rpartition("-")[2])
    if set(reports) != set(range(1, count + 1)):
        raise ValueError(f"reports of parts {sorted(reports)}, not of 1 to {count}")
    steps = {(step, key) for step, key, _, _ in taken}
    earlier.tell(f"{len(steps)} steps were taken {len(taken)} times. Two parts or more made each from scratch, with equal bytes.")


def main(action, *args):
    if action in ("allowed", "report", "compare"):
        return {"allowed": allowed, "report": report, "compare": compare}[action](*args)
    try:
        {"prove": prove, "give": give, "take": take}[action](*args)
    except (*kept_proofs.WRONG, TypeError, RuntimeError, AssertionError) as why:
        earlier.tell(f"Going on without `{action}`, so this part makes more itself. {why!r}")


if __name__ == "__main__":
    main(*sys.argv[1:])
