# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What became of each proof step of a job, as the step itself wrote it down, and the comparison of what several jobs say.

In Bazel's folder a file can be missing, unreadable or replaced by the time a job ends. So each step leaves a receipt in
build/begun-steps at the moment something happens (../../rattle/bazel/checked.sh), and the jobs are compared by these alone.

The name of a receipt is an id of eight characters and what happened: `began`, `made` or `taken`. One that began and was made
has the same id. If it was refused, died or was stopped, there is only the first. The lines are

    the configuration, such as bazel-out/k8-fastbuild/bin
    the step, by its first output
    its key, a hash of all that it reads and of how it runs, or `-`
    the SHA-256 of the archive that it made or took, or `-`
    `filed` if it made a folder with files of the modules that AnTT checked, `unfiled` if that says it has none, or `-`
    and for each output its SHA-256 and path: of a file that whole file's, of a folder one for all its files, or `-` if it only
    began

AnTT checks each such file once more as it writes it. So a step may be `unfiled` only if another job's with the same key is
`filed`. No key tells them apart, and these files are none of the outputs.

A step without a key has no archive. In one run it still has the same inputs in each job with the same options.

`read` and `faults` check all this once, and give one `Step` for each execution. `report` writes these down for the last job.
There `reports` reads them, and `compare` has the rules that hold for all: one key or path has the same files, and nobody proved
what another one began and didn't end. shares.py, shared_library.py and arm64_shares.py add only what they ask besides.
Each of these goes on after a fault, so that it hides no difference.
"""

import json
import os
import re
from pathlib import Path
from typing import NamedTuple

BEGUN = "build/begun-steps"
STOP = "library-disagreement"  # the notice after which later runs take nothing from others for 14 days
HASH = re.compile("[0-9a-f]{64}")
NAME = re.compile(r"\w{8}\.(began|made|taken)", re.ASCII)
CONFIGURATION = re.compile(r"bazel-out/[\w.+-]+/bin", re.ASCII)
RECORDS = (".record", ".compiler-record")
ENTRY = re.compile(r"[0-9a-f]{64}\.(tar|taken)")
# The first output of each kind of proof step, and what comes beside NAME.contracts.
STEP = re.compile(r".+\.(contracts|typing|theorem|linked-theorem|logic)")
MORE = (".below", ".layouts", ".records")
# The files among these, of a crate or its tests, and the folder of a checked logic.
PROOF = re.compile(r".+?\.(?:contracts(?:\.(?:below|layouts|records))?|typing|theorem|linked-theorem)")
LOGIC = re.compile(r".+\.logic")
# What each report has. `offered` is what its job was offered: the step, the key and the SHA-256 of each archive. `shared` says
# whether that and what it took came from this run, and not from an earlier one.
FIELDS = {"part": (int, str), "whole": bool, "steps": list, "offered": list, "shared": bool, "errors": list}


class Step(NamedTuple):
    id: str
    what: str  # `made`, `taken`, or `began` if it didn't come to an end
    configuration: str
    step: str
    key: str  # or empty
    archive: str  # or empty
    outputs: dict  # by path, or empty hashes
    early: bool = False  # whether it was made before any test ran
    modules: str = ""  # `filed`, `unfiled` or empty

    def place(self, path=""):
        return f"{self.configuration}/{path or self.step}"


def checked(it):
    """This step, if it says all that one of its kind has to say, and nothing else."""
    hashes = [it.key, it.archive, *it.outputs.values()] if isinstance(it.outputs, dict) else [None]
    kind = STEP.fullmatch(it.step) if isinstance(it.step, str) else None
    if not (
        all(isinstance(text, str) for text in (*it[:6], *hashes))
        and NAME.fullmatch(f"{it.id}.{it.what}")
        and CONFIGURATION.fullmatch(it.configuration)
        and kind
        and it.outputs.keys() == {it.step, *(it.step + more for more in MORE if kind[1] == "contracts")}
        and not any(not path or path.startswith("/") or ".." in path.split("/") for path in it.outputs)
        and all(HASH.fullmatch(digest) for digest in hashes if digest)
        and all(bool(digest) == (it.what != "began") for digest in it.outputs.values())
        and bool(it.archive) == (bool(it.key) and it.what != "began")
        and (it.key or it.what != "taken")
        and isinstance(it.early, bool)
        and it.modules in (("", "filed", "unfiled") if it.what == "made" else ("",))
        and (it.modules != "unfiled" or (it.key and kind[1] == "theorem"))
    ):
        raise ValueError("no step says this of itself")
    return it


def parse(file, *, verdict=False):
    if file.is_symlink() or not file.is_file():
        raise ValueError("no file")
    number, _, what = file.name.partition(".")
    configuration, step, *hashes, modules, rest = file.read_text(encoding="utf-8").split("\n", 5)
    *lines, end = (line.partition("  ") for line in rest.split("\n"))
    key, archive, *digests = ({"-": ""}.get(digest, digest or "none") for digest in (*hashes, *(line[0] for line in lines)))
    outputs = {line[2]: digest for line, digest in zip(lines, digests)}
    if any(end) or len(outputs) != len(lines):
        raise ValueError("it has no end, or one file twice")
    modules = {"-": ""}.get(modules, modules or "none")
    it = Step(number, what, configuration, step, key, archive, outputs, modules=modules)
    if not verdict:
        return checked(it)
    if not (
        NAME.fullmatch(file.name)
        and what in ("began", "made")
        and CONFIGURATION.fullmatch(configuration)
        and step.endswith(".verdict")
        and step in outputs
        and not (key or archive or modules)
        and all(name and not name.startswith("/") and ".." not in name.split("/") for name in outputs)
        and all((HASH.fullmatch(value) if what == "made" else not value) for value in outputs.values())
    ):
        raise ValueError("bad verdict receipt")
    return it


def read(rattle, *, verdicts=None):
    """Each step of this job, and what is wrong with its receipts."""
    found, steps, errors, folder = {}, [], [], verdicts if verdicts is not None else rattle / BEGUN
    try:
        if folder.is_symlink():
            raise OSError(f"{folder} is a link")
        for file in sorted(folder.iterdir()):
            if file.name.startswith("new."):  # the step was stopped before it had written it
                continue
            try:
                it = parse(file, verdict=verdicts is not None)
                found.setdefault(it.id, {})[it.what] = it
            except (OSError, ValueError) as why:
                errors.append(f"unreadable receipt {file.name}. {why!r}")
    except OSError as why:
        errors.append(f"nothing says which steps began. {why!r}")
    for number, its in found.items():
        if made := its.get("made"):
            if its.get("began") == made._replace(what="began", archive="", outputs=dict.fromkeys(made.outputs, ""), modules=""):
                del its["began"]
            else:
                errors.append(f"{made.step} was made, but no receipt says that {number} began it")
        if len(its) > 1:
            of = ", ".join(f"{it.step} {it.what}" for it in its.values())
            errors.append(f"the receipts {number} are of more than one step: {of}")
        steps += its.values()
    return sorted(steps, key=lambda it: (it.step, it.key, it.id)), errors


def said(it):
    """Of a step that began and didn't come to an end. Bazel's events don't say this of one that was stopped together with it."""
    return f"{it.step} began with {f'the key {it.key}' if it.key else 'no key'} and didn't end"


def faults(rattle, steps):
    """Each step that didn't end, and where Bazel's folder and the receipts don't fit: a proof or a record without a receipt, or
    a receipt whose file isn't there.

    A step writes into the folder of its own package. So links and copies of proofs in other places are none of its own. Each
    command of Bazel that makes any has the receipts on. tests.yml has one more in an ARM64 job, which only compiles.
    """
    errors, known, records, there = [said(it) for it in steps if it.what == "began"], set(), set(), set()
    began = {it.place() for it in steps if it.what == "began"}
    for it in steps:
        if it.what == "began":
            continue
        is_right = os.path.isfile if PROOF.fullmatch(it.step) else os.path.isdir
        for path in map(it.place, it.outputs):
            known.add(path)
            if os.path.islink(rattle / path) or not is_right(rattle / path):
                errors.append(f"{path} was {it.what} and is gone")
        if it.key:
            records.add((it.place(), f"{it.key}.{'taken' if it.what == 'taken' else 'tar'}"))

    def unreadable(why):
        errors.append(f"unreadable folder. {why!r}")

    def look(step, folder):
        """What is wrong with the record of this step, if anything is."""
        name = os.path.basename(folder)
        if os.path.islink(folder):
            return f"{step} has a link in the place of its record {name}"
        entries = sorted(os.listdir(folder))
        if step in began and not any(map(ENTRY.fullmatch, entries)):  # it was stopped while it packed, or before
            return None
        there.update((step, entry) for entry in entries)
        whole = [os.path.join(folder, entry) for entry in entries if (step, entry) in records]
        if len(whole) != 1 or len(entries) != 1 or os.path.islink(whole[0]) or not os.path.isfile(whole[0]):
            return f"{step} has a record that no receipt speaks of: {name}/{', '.join(entries)}"
        if bool(os.path.getsize(whole[0])) != entries[0].endswith(".tar"):
            return f"{step} has a damaged record {name}/{entries[0]}"
        return None

    for folder, folders, names in os.walk(rattle / "bazel-out", onerror=unreadable):
        here = os.path.relpath(folder, rattle)
        if here.count("/") < 2:  # above bazel-out/CONFIGURATION/bin
            folders[:] = [it for it in folders if here == "bazel-out" or it == "bin"]
            continue
        package = "/".join(here.split("/")[3:])
        own = [it for it in folders if it.endswith(RECORDS)]
        proofs = [*filter(PROOF.fullmatch, names), *filter(LOGIC.fullmatch, folders)]
        folders[:] = [it for it in folders if it not in (*own, *proofs) and not it.endswith((".cache", ".checked", ".runfiles"))]
        for name in own:
            try:
                errors += filter(None, [look(os.path.join(here, name).rpartition(".")[0], os.path.join(folder, name))])
            except OSError as why:
                unreadable(why)
        if os.path.exists(rattle / package / "BUILD.bazel"):
            paths = [os.path.join(here, it) for it in proofs if not os.path.islink(os.path.join(folder, it))]
            errors += [f"{path} has no receipt" for path in paths if path not in known]
    return errors + [f"the record {name} of {step} is gone" for step, name in sorted(records - there)]


def report(file, part, tested, steps, errors, offered=(), shared=False):
    """Also after a failure, since a partial report can still show that two files differ. It never counts as a whole one."""
    if tested == "success" and not any(it.what == "made" for it in steps):
        errors.append("no receipt says that this job made a proof")
    data = {"part": part, "whole": tested == "success" and not errors, "steps": steps, "errors": errors}
    Path(file).write_text(json.dumps(data | {"offered": [*offered], "shared": shared}), encoding="utf-8")


def reports(folder, prefix):
    """Each report in PREFIX-NAME.json, by the name of its job, and what is wrong with them."""
    found, errors = {}, []
    for file in sorted(Path(folder).glob(f"{prefix}-*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            if f"{prefix}-{data['part']}" != file.stem:
                raise ValueError("another part's report")
        except (OSError, ValueError, KeyError, TypeError) as why:
            errors.append(f"{file.name}: {why!r}")
            continue
        wrong = [f"no `{name}`" for name, kind in FIELDS.items() if not isinstance(data.get(name), kind)]
        steps, offered = [], []
        for row in data["steps"] if isinstance(data.get("steps"), list) else ():
            try:
                if len(row) != len(Step._fields):
                    raise ValueError("another number of fields")
                steps.append(checked(Step(*row)))
            except (TypeError, ValueError) as why:
                wrong.append(f"unreadable step {str(row)[:200]}. {why!r}")
        for row in data["offered"] if isinstance(data.get("offered"), list) else ():
            texts = isinstance(row, list) and len(row) == 3 and all(isinstance(it, str) for it in row)
            if texts and all(map(HASH.fullmatch, row[1:])):
                offered.append(row)
            else:
                wrong.append(f"unreadable offer {str(row)[:200]}")
        if not any(it.what == "made" for it in steps):
            wrong.append("it made no proof")
        if len({it.id for it in steps}) != len(steps):
            wrong.append("two of its steps have one id")
        if data.get("whole") is not True or data.get("errors") or any(it.what == "began" for it in steps):
            wrong.append(f"part {data['part']} has no whole report")
        errors += [f"{file.name}: {why}" for why in wrong]
        found[data["part"]] = {"steps": steps, "offered": offered, "whole": not wrong, "shared": data.get("shared") is True}
    return found, errors


def disagree(why, notice=STOP):
    """Leaves the notice. What another comparison of the same job wrote there stays."""
    with open(f"{notice}.txt", "a", encoding="utf-8") as file:
        file.write(why + "\n")
    raise ValueError(f"{why}. Run all jobs again from scratch")


def compare(reports, by_path=True, notice=STOP):
    """Compares all that is readable. What has one key has to have the same archive and files, in whatever configuration, and
    whoever made, took or was offered it. So do the files at one path, with any key or none: of all jobs, if they have the same
    commit, compiler and options (`by_path`), or else of each job alone. And nobody may have proved what another one began and
    didn't end, or what the same one didn't end at first. What one job made without the files of its modules, another has to have
    made with them. test_receipts.py goes through each pair.

    Gives each file that two jobs or more made, and its key if it has one.
    """
    files, makers, steps = {}, {}, []

    def see(name, key, which, digest, part, did):
        first, other, what = files.setdefault((name, key, which), (digest, part, did))
        if first != digest:
            why = f"part {part} {did.format(name)}, but part {other} {what.format('another file')}"
            disagree(f"{why} with the same key {key}" if key else why, notice)

    for part, data in reports.items():
        took, which = "took {}" if data["shared"] else "took {} from an earlier run", "" if by_path else part
        for step, key, digest in data["offered"]:
            see(step, key, "archive", digest, part, "was offered {}")
        for it in data["steps"]:
            steps.append((part, which, it))
            if it.what == "began":
                continue
            did = "made {}" if it.what == "made" else took
            if it.key:
                see(it.step, it.key, "archive", it.archive, part, did)
            for path, digest in it.outputs.items():
                place = it.place(path), "", which
                file = (path, it.key, "") if it.key else place
                see(*file, digest, part, did)
                see(*place, digest, part, did)
                if it.what == "made":
                    makers.setdefault(file, set()).add(part)
    for part, which, it in steps:
        for name, key, whose in ((it.step, it.key, "archive"), (it.place(), "", which)):
            if it.what == "began" and (name, key, whose) in files:
                _, other, did = files[name, key, whose]
                why = f"part {part} began {name} and didn't end it, but part {other} {did.format('it')}"
                disagree(f"{why} with the same key {key}" if key else why, notice)
    filed = {(it.step, it.key, part) for part, _, it in steps if it.modules == "filed"}
    for part, _, it in steps:
        if it.modules == "unfiled" and not any((it.step, it.key, other) in filed for other in reports.keys() - {part}):
            # No two files differ, so this leaves no notice. A job that died has no report, and then that is the reason.
            why = f"part {part} made {it.step} without module files, and nobody made them with the same key"
            raise ValueError(f"{why}. If no other job is red, run all of them again")
    return {(path, key) for (path, key, _), parts in makers.items() if len(parts) > 1}
