# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What became of each proof step of a job, as the step itself wrote it down.

In Bazel's folder a file can be missing, unreadable or replaced by the time a job ends. So each step leaves a receipt in
build/begun-steps at the moment something happens (../../rattle/bazel/checked.sh), and the jobs are compared by these alone.
Bazel's folder is only searched for what has no receipt, and for a receipt whose file is gone. Either is a fault.

The name of a receipt is an id of eight characters and what happened: `began`, `made` or `taken`. One that began and was made
has the same id. If it was refused, died or was stopped, there is only the first. The lines are

    the configuration, such as bazel-out/k8-fastbuild/bin
    the step, by its first output
    its key, a hash of all that it reads and of how it runs, or `-`
    the SHA-256 of the archive that it made or took, or `-`
    and for each output its SHA-256 and path: of a file that whole file's, of a folder one for all its files, or `-`

A step without a key has no archive. In one run it still has the same inputs in each job with the same options.
"""

import os
import re
from pathlib import Path
from typing import NamedTuple

BEGUN = "build/begun-steps"
STOP = "library-disagreement"  # the notice after which later runs take nothing from others for 14 days
HASH = re.compile("[0-9a-f]{64}")
NAME = re.compile(r"(\w{8})\.(began|made|taken)", re.ASCII)
CONFIGURATION = re.compile(r"bazel-out/[\w.+-]+/bin\b", re.ASCII)
RECORDS = (".record", ".compiler-record")
ENTRY = re.compile(r"([0-9a-f]{64})\.(tar|taken)")
# What a contracts, typing or theorem step writes for a crate or its tests.
PROOF = re.compile(r".+?\.(?:contracts(?:\.(?:below|layouts|records))?|typing|theorem|linked-theorem)")


class Receipt(NamedTuple):
    id: str
    what: str
    configuration: str
    step: str
    key: str  # or empty
    archive: str  # or empty
    outputs: dict  # by path, or empty hashes


def parse(file):
    if not (match := NAME.fullmatch(file.name)) or file.is_symlink() or not file.is_file():
        raise ValueError("unknown receipt")
    number, what = match.groups()
    configuration, step, *hashes, rest = file.read_text(encoding="utf-8").split("\n", 4)
    lines = [line.partition("  ") for line in rest.split("\n")]
    if lines.pop() != ("", "", ""):
        raise ValueError("it has no end")
    outputs = {path: digest for digest, _, path in lines}
    for digest in (*hashes, *outputs.values()):
        if digest != "-" and not HASH.fullmatch(digest):
            raise ValueError(f"no hash {digest}")
    if not CONFIGURATION.fullmatch(configuration) or len(outputs) != len(lines) or not lines or lines[0][2] != step:
        raise ValueError("it names no step, or one file twice")
    if any(not path or path.startswith("/") or ".." in path.split("/") for path in outputs):
        raise ValueError("a path that leaves its folder")
    key, archive = (digest.removeprefix("-") for digest in hashes)
    has_all = all(digest != "-" for digest in outputs.values()) if what == "made" else {*outputs.values()} == {"-"}
    if not has_all or bool(archive) != (bool(key) and what != "began") or (what == "taken" and not key):
        raise ValueError(f"a hash more or less than one of a step that {what}")
    outputs = {path: digest.removeprefix("-") for path, digest in outputs.items()}
    return Receipt(number, what, configuration, step, key, archive, outputs)


def read(rattle):
    """Each receipt of this job, and what is wrong with the others. One that can't be read hides no other."""
    found, errors = [], []
    try:
        files = sorted((rattle / BEGUN).iterdir())
    except OSError as why:
        return [], [f"nothing says which steps began. {why!r}"]
    for file in files:
        if file.name.startswith("new."):  # the step was stopped before it had written it
            continue
        try:
            found.append(parse(file))
        except (OSError, ValueError) as why:
            errors.append(f"unreadable receipt {file.name}. {why!r}")
    return found, errors


def unended(found):
    """The receipts of steps that began and didn't come to an end. Bazel's events don't say this of a step that was stopped
    together with Bazel."""
    ended = {it.id for it in found if it.what == "made"}
    return sorted((it for it in found if it.what == "began" and it.id not in ended), key=lambda it: (it.step, it.key, it.id))


def said(it):
    """Of a step that is in `unended`."""
    return f"{it.step} began with {f'the key {it.key}' if it.key else 'no key'} and didn't end"


def files_of(found):
    """The SHA-256 of each file that a step made here, by its path. Should there be two, both count."""
    made = {}
    for it in found:
        if it.what == "made":
            for path, digest in it.outputs.items():
                digests = made.setdefault(f"{it.configuration}/{path}", [])
                digests += [digest] if digest not in digests else []
    return made


def unfinished(folder):
    """Whether a step's record has neither an entry nor a word of one that was taken. Bazel makes the folder before the step runs,
    and leaves it there if that fails. So this is no proof and no damage: the step's receipt says what became of it."""
    return not any(ENTRY.fullmatch(name) for name in os.listdir(folder))


def gone(rattle, found):
    """What a step made or took and Bazel's folder no longer has."""
    for it in found:
        if it.what != "began" and it.key:
            name = f"{it.key}.{'taken' if it.what == 'taken' else 'tar'}"
            if not any(os.path.isfile(rattle / it.configuration / f"{it.step}{kind}" / name) for kind in RECORDS):
                yield f"the record {name} of {it.configuration}/{it.step} is gone"
        elif it.what == "made":
            for path in it.outputs:
                if not os.path.lexists(rattle / it.configuration / path):
                    yield f"{it.configuration}/{path} was made and is gone"


def astray(rattle, found, without_key=True):
    """What is wrong in Bazel's folder: a proof or a record without a receipt, or a receipt whose file is gone.

    A step writes into the folder of its own package. So links and copies of proofs in other places are none of its own.
    `without_key` is for a job whose every command of Bazel had the receipts on.
    """
    errors, open_ones, records, known = [*gone(rattle, [it for it in found if it.key or without_key])], set(), {}, set()

    def unreadable(why):
        errors.append(f"unreadable folder. {why!r}")

    for it in found:
        if it.what == "began":
            open_ones.add((it.configuration, it.step))
            continue
        known |= {f"{it.configuration}/{path}" for path in it.outputs}
        if it.key:
            records.setdefault((it.configuration, it.step), set()).add(f"{it.key}.{'taken' if it.what == 'taken' else 'tar'}")
    for top in sorted((rattle / "bazel-out").glob("*/bin")):
        for folder, folders, names in os.walk(top, onerror=unreadable):
            package = os.path.relpath(folder, top)
            own = [it for it in folders if it.endswith(RECORDS)]
            folders[:] = [it for it in folders if it not in own and not it.endswith((".cache", ".checked", ".runfiles"))]
            for name in own:
                step = os.path.normpath(os.path.join(package, name)).rpartition(".")[0]
                which = (f"bazel-out/{top.parent.name}/bin", step)
                errors += wrong_record(Path(folder, name), records.get(which, ()), which in open_ones)
            if without_key and (rattle / package / "BUILD.bazel").is_file():
                for name in names:
                    path = os.path.normpath(f"bazel-out/{top.parent.name}/bin/{package}/{name}")
                    if PROOF.fullmatch(name) and path not in known and not os.path.islink(os.path.join(folder, name)):
                        errors.append(f"{path} has no receipt")
    return errors


def wrong_record(folder, receipts, is_open):
    try:
        names = sorted(os.listdir(folder))
    except OSError as why:
        return [f"unreadable folder. {why!r}"]
    if is_open and not any(map(ENTRY.fullmatch, names)):  # it was stopped while it packed, or before
        return []
    if len(names) != 1:
        return [f"expected one file in {folder}, not {len(names)}"]
    if os.path.islink(folder / names[0]) or not os.path.isfile(folder / names[0]):
        return [f"unknown record {folder / names[0]}"]
    return [] if names[0] in receipts else [f"{folder / names[0]} has no receipt"]


def disagree(why):
    """Leaves the notice. What another comparison of the same job wrote there stays."""
    with open(f"{STOP}.txt", "a", encoding="utf-8") as notice:
        notice.write(why + "\n")
    raise ValueError(f"{why}. Run all jobs again from scratch")


def are_hashes(its):
    return isinstance(its, list) and bool(its) and all(isinstance(it, str) and HASH.fullmatch(it) for it in its)


def are_files(its):
    return isinstance(its, dict) and all(
        CONFIGURATION.match(path) and path.count("/") > 2 and are_hashes(digests) for path, digests in its.items()
    )


def compare_files(reports):
    """Compares what the parts of a run made at the same path. They have the same commit, compiler and options, so it has to be
    equal, whether or not the step has a key. And none may have begun what another one made, and not have ended it.

    Each report has `files` as `files_of` gives them, and in `open` the path of each step that began and didn't end.
    Gives the files that two parts or more made, and what is wrong with the reports. All that is readable is compared.
    """
    first, twice, errors = {}, set(), []
    for part, data in reports.items():
        files, left = data.get("files"), data.get("open")
        if not files or not are_files(files):
            errors.append(f"part {part} has no whole list of the files that it made")
        if not isinstance(left, list) or not all(isinstance(it, str) for it in left):
            errors.append(f"part {part} doesn't say which steps began and didn't end")
        for path, digests in files.items() if isinstance(files, dict) else ():
            if not are_files({path: digests}):
                continue
            for digest in digests:
                other, known = first.setdefault(path, (part, digest))
                if known != digest:
                    who = f"part {part} made two" if other == part else f"parts {other} and {part} made"
                    disagree(f"{who} different files for {path}")
                if other != part:
                    twice.add(path)
    for part, data in reports.items():
        for path in data["open"] if isinstance(data.get("open"), list) else ():
            if isinstance(path, str) and path in first:
                disagree(f"part {part} began {path} and didn't end it, but part {first[path][0]} made it")
    return twice, errors
