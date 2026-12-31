#!/usr/bin/env python3
"""A trial can take proof steps that earlier trials made from the same inputs.

These are the proofs of the logic and standard library, and the theorem step of a large compiler crate.

    kept_proofs.py get     before Bazel: puts what was kept for this very compiler into rattle/build/checked
    kept_proofs.py pack    after Bazel: says what was taken and which run made it, and packs what this run made itself

When that folder exists, tests.py has Bazel take the results or make and record those missing.
Tests of individual .oantt files need a fresh build.
rattle/bazel/checked.sh names an entry by a hash of all that its step reads and of how the step runs. It refuses one that is
damaged or another step's, and makes the step again. A step's results are proofs or what is built, and no test's pass.

A run keeps only what it made. Compiler theorems have their own artifact so they can't crowd out the library. Neither
artifact changes. GitHub says which run and commit made it. To make all entries worthless, raise the number in checked.sh.

Only trials take the entries of other trials. A full run can share a library from a green full run whose
commit reached main, under a different name. It compares every step it takes with fresh proofs (shared_library.py).
The ARM64 cross builds can check a sample of a separate archive of crate proofs (target_proofs.py).
verdict.sh and the recheck say `--define checked=off`, and a release records its proofs without taking any.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

import earlier

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
KEPT, PACKED, MAKERS = "build/checked", "build/checked-proofs", "build/checked-makers.json"
# Each run keeps only what it made, so the largest has most of what a trial needs, and the newest the rest. Fetching takes
# time. The logic and library alone took 454 MB. Of the same entry the newest counts, since it was made again if one was damaged.
MOST, MOST_BYTES = 20, 1_000_000_000
# Leave room for the zip that GitHub puts around the file.
MOST_PACKED = MOST_BYTES - 1_000_000
TIMED = "--define=proof_times=on"
FEWER_FILES = "--define=module_files=needed"
# In these modes of checked.sh a job compares its steps with those of other jobs or runs, so it has to know of each that began.
COMPARED = ("record", "share", "targets", "compiler", "compiler+share", "run")
BEGUN = "build/begun-steps"
WRONG = (OSError, ValueError, KeyError, subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile, zlib.error)


def timed():
    """The option for Bazel in a full run whose proof steps are to say where their time went (proof_ranking.py).

    It is in the keys of those steps, so each command of such a run needs it.
    """
    return [TIMED] if os.environ.get("PROOF_TIMES") == "on" else []


def of_steps():
    """The options for Bazel that are a whole run's, and in the keys of its proof steps. So each of its commands needs them.

    With MODULE_FILES=needed, most theorem steps of the compiler's crates leave no files of the modules that antt checked
    (_leaves_no_files in rattle/bazel/proofs.bzl).
    """
    return timed() + ([FEWER_FILES] if os.environ.get("MODULE_FILES") == "needed" else [])


def marking(rattle):
    """Options with which each step that begins leaves a mark. Each command of a job needs them, or Bazel makes its steps again."""
    folder = (rattle / BEGUN).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    # Some machines let a step write only where Bazel says.
    return [f"--define=begun={folder}", f"--sandbox_writable_path={folder}"]


def unended(rattle):
    """Each step that began in this job and didn't come to an end, with its key. It was refused, died or was stopped.

    Bazel's events don't say this of a step that was stopped together with Bazel. A step that never began has no mark. One
    whose record Bazel didn't keep counts too, since nobody can say what it made.
    """
    found, outputs = set(), [*(rattle / "bazel-out").glob("*/bin")]
    for mark in sorted((rattle / BEGUN).iterdir()):
        if mark.name.startswith("new."):  # its command hadn't begun
            continue
        if not (match := re.fullmatch(r"([0-9a-f]{64})\.\w{8}(\.ended)?", mark.name)):
            raise ValueError(f"unknown mark {mark.name}")
        key, ended = match.groups()
        step = mark.read_text(encoding="utf-8").removesuffix("\n")
        records = [folder / f"{step}.{kind}" / f"{key}.tar" for folder in outputs for kind in ("record", "compiler-record")]
        if not ended or not any(record.is_file() for record in records):
            found.add((step, key))
    return sorted(found)


def unfinished(folder):
    """Whether a step's record has neither an entry nor a word of one that was taken. Bazel makes the folder before the step runs,
    and leaves it there if that fails. So this is no proof and no damage: the step's mark says what became of it."""
    return not any(re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", file.name) for file in folder.iterdir())


def only(folder):
    """The one file in a step's record."""
    files = sorted(folder.iterdir())
    if len(files) != 1:
        raise ValueError(f"expected one file in {folder}, not {len(files)}")
    return files[0]


def name(rattle):
    """An entry's key has the compiler and the script in it, so those of others would be of no use."""
    content = b"".join((rattle / file).read_bytes() for file in ("build/rattle", "bazel/checked.sh"))
    # A timed step has a different environment in its key. Keep the two sets of
    # archives apart so neither uses up the other's download allowance.
    options = os.environ.get("TARGETS", "").split()
    times = next((word for word in reversed(options) if word.startswith("--define=proof_times=")), "")
    suffix = "-timed" if times == TIMED or timed() else ""
    return f"checked-{hashlib.sha256(content).hexdigest()}{suffix}"


def plain(member):
    """The same proofs always give the same archive, so `get` can tell by its size."""
    member.mtime, member.mode, member.uid, member.gid, member.uname, member.gname = 0, 0o644, 0, 0, "", ""
    return member


def unpack(archive, folder):
    """Takes only plain files with the names that `pack` gives."""
    zstd = subprocess.Popen(["zstd", "-qdc", archive], stdout=subprocess.PIPE)
    with zstd, tarfile.open(fileobj=zstd.stdout, mode="r|") as members:
        for member in members:
            if not (member.isreg() and re.fullmatch(r"[0-9a-f]{64}\.tar", member.name)):
                raise ValueError(f"{member.name} is no entry")
            with open(folder / member.name, "xb") as file:
                shutil.copyfileobj(members.extractfile(member), file, 1 << 20)
    if zstd.returncode:
        raise ValueError("zstd can't read it")


def fetch(rattle, key, sizes):
    if len(sizes) >= MOST or sum(sizes) >= MOST_BYTES:
        return {}
    makers, ages, unpacked = {}, {}, set()
    try:
        artifacts = list(enumerate(earlier.artifacts(key)))  # the newest has 0
        largest = max(artifacts, key=lambda it: it[1]["size_in_bytes"], default=None)  # of several the newest
        artifacts = sorted(artifacts, key=lambda it: it is not largest)[:MOST]
    except WRONG as error:
        earlier.tell(f"GitHub doesn't say what was kept under {key}: {error}")
        return {}
    for age, artifact in artifacts:
        if len(sizes) == MOST:
            break
        run, size = artifact["workflow_run"], artifact["size_in_bytes"]
        if size in unpacked:
            continue  # of trials that ran side by side, each made and kept the same
        if sum(sizes) + size > MOST_BYTES:
            continue
        sizes.append(size)
        with tempfile.TemporaryDirectory(dir=rattle / "build") as folder:
            try:
                earlier.fetch(artifact, folder)
                (entries := Path(folder, "entries")).mkdir()
                unpack(Path(folder, "checked.tar.zst"), entries)
            except WRONG as error:
                earlier.tell(f"What run {run['id']} kept is refused: {error}")
                continue
            unpacked.add(size)
            for entry in entries.iterdir():
                if age < ages.get(entry.stem, age + 1):
                    entry.replace(rattle / KEPT / entry.name)
                    ages[entry.stem], makers[entry.stem] = age, f"run {run['id']} at {run['head_sha']}"
    return makers


def checked_mode(targets):
    checked = (word for word in reversed(targets) if word.startswith("--define=checked="))
    return next(checked, "--define=checked=keep")


def get(rattle):
    """Never fails for what GitHub says or has, since a trial can make all of it itself."""
    from tests import NEED_MODULES

    (rattle / KEPT).mkdir(parents=True)
    began, sizes, key = time.monotonic(), [], name(rattle)
    targets = os.environ.get("TARGETS", "").split()
    mode = checked_mode(targets)
    # These tests need every module. tests.py decides again after Bazel has expanded any patterns.
    # A --checked-by=main trial leaves out shell tests, including these two.
    if not os.environ.get("CHECKED_BY") and not NEED_MODULES.isdisjoint(word.lstrip("@") for word in targets):
        mode = "--define=checked=off"
    makers = fetch(rattle, key, sizes) if mode in ("--define=checked=keep", "--define=checked=take") else {}
    # This is a guess about what a target will build. Missing a theorem just means the trial makes it again.
    packages = (word.lstrip("@/") for word in targets)
    if mode == "--define=checked=keep" and any(
        package.startswith(("compiler/", "compiler:", "...")) or re.fullmatch(r"targets/[^/:]+:(ordered_)?proofs", package)
        for package in packages
    ):
        makers.update(fetch(rattle, key + "-compiler", sizes))
    (rattle / MAKERS).write_text(json.dumps(makers), encoding="utf-8")
    about = f"{len(sizes)} artifacts, {sum(sizes) // 1_000_000} MB, in {time.monotonic() - began:.0f} s"
    earlier.tell(f"Fetched {len(makers)} kept proofs for this compiler: {about}")


def archive(folder, made, output, key):
    if not made:
        return
    with tempfile.TemporaryDirectory(dir=folder.parent) as work:
        path = Path(work, "checked.tar.zst")
        zstd = subprocess.Popen(["zstd", "-qT0", "-o", path], stdin=subprocess.PIPE)
        try:
            with zstd, tarfile.open(fileobj=zstd.stdin, mode="w|") as members:
                for file_name, file in sorted(made.items()):
                    members.add(file, file_name, filter=plain)
        except BrokenPipeError:
            if not zstd.returncode:
                raise
        if zstd.returncode:
            raise SystemExit("error: zstd failed")
        if path.stat().st_size > MOST_PACKED:
            earlier.tell(f"Skipping {key}. The proofs are too large for another job to fetch.")
            return
        folder.mkdir()
        path.replace(folder / path.name)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"{output}={key}\n")


def pack(rattle):
    # The target archive uses compressed records with different keys. Trials cannot take them back.
    if checked_mode(os.environ.get("TARGETS", "").split()) == "--define=checked=targets":
        return
    makers = json.loads((rattle / MAKERS).read_text(encoding="utf-8"))
    taken, made, compiler, again = defaultdict(set), {}, {}, set()
    for file in sorted(rattle.glob("bazel-out/*/bin/**/*.record/*")):
        step = str(file.parent.relative_to(rattle / "bazel-out")).split("/", 2)[2].removesuffix(".record")
        # A killed step may have left a partial archive. Keep complete steps from the same trial.
        if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", file.name) or file.is_symlink() or not file.is_file():
            continue
        if file.suffix == ".taken":
            taken[makers[file.stem]].add(step)
        else:
            entries = compiler if step.startswith("compiler/") else made
            entries[file.name] = file
            if file.stem in makers:
                again.add(step)
    count = f"Proofs: {sum(map(len, taken.values()))} steps taken, {len(made) + len(compiler)} made"
    earlier.tell(count, *(f"- from {maker}: {' '.join(sorted(steps))}" for maker, steps in sorted(taken.items())))
    if again:
        earlier.tell(f"- made again, since what was kept was refused: {' '.join(sorted(again))}")
    if made or compiler:
        key = name(rattle)
        archive(rattle / PACKED, made, "name", key)
        archive(rattle / "build/checked-compiler", compiler, "compiler", key + "-compiler")


if __name__ == "__main__":
    if sys.argv[1:] not in (["get"], ["pack"]):
        sys.exit(__doc__)
    {"get": get, "pack": pack}[sys.argv[1]](RATTLE)
