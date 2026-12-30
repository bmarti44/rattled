#!/usr/bin/env python3
"""A trial can take proof steps that earlier trials made from the same inputs.

These are the proofs of the logic and standard library, and the theorem step of a large compiler crate.

    kept_proofs.py get     before Bazel: puts what was kept for this very compiler into rattle/build/checked
    kept_proofs.py pack    after Bazel: says what was taken and which run made it, and packs what this run made itself

If that folder is there, tests.py has Bazel take each step's results from it, or make and record them if they are missing.
rattle/bazel/checked.sh names an entry by a hash of all that its step reads and of how the step runs. It refuses one that is
damaged or another step's, and makes the step again. A step's results are proofs or what is built, and no test's pass.

A run keeps only what it made, as one artifact that never changes. GitHub says which run and commit that was. To make all
entries worthless, raise the number in checked.sh.

Whoever can run code on a branch of ours could forge an entry, so only trials take them: tests.yml calls this only for named
targets. verdict.sh and the recheck say `--define checked=off`, and a release records its proofs without taking any.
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
WRONG = (OSError, ValueError, KeyError, subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile)


def name(rattle):
    """An entry's key has the compiler and the script in it, so those of others would be of no use."""
    content = b"".join((rattle / file).read_bytes() for file in ("build/rattle", "bazel/checked.sh"))
    return f"checked-{hashlib.sha256(content).hexdigest()}"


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


def get(rattle):
    """Never fails for what GitHub says or has, since a trial can make all of it itself."""
    kept, makers, ages = rattle / KEPT, {}, {}
    kept.mkdir(parents=True)
    began, sizes, unpacked = time.monotonic(), [], set()
    try:
        artifacts = list(enumerate(earlier.artifacts(name(rattle))))  # the newest has 0
        largest = max(artifacts, key=lambda it: it[1]["size_in_bytes"], default=None)  # of several the newest
        artifacts = sorted(artifacts, key=lambda it: it is not largest)[:MOST]
    except WRONG as error:
        earlier.tell(f"GitHub doesn't say what was kept, so nothing is taken: {error}")
        artifacts = []
    for age, artifact in artifacts:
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
                    entry.replace(kept / entry.name)
                    ages[entry.stem], makers[entry.stem] = age, f"run {run['id']} at {run['head_sha']}"
    (rattle / MAKERS).write_text(json.dumps(makers), encoding="utf-8")
    about = f"{len(sizes)} artifacts, {sum(sizes) // 1_000_000} MB, in {time.monotonic() - began:.0f} s"
    earlier.tell(f"Fetched {len(makers)} kept proofs for this compiler: {about}")


def archive(path, made):
    zstd = subprocess.Popen(["zstd", "-qfT0", "-o", path], stdin=subprocess.PIPE)
    with zstd, tarfile.open(fileobj=zstd.stdin, mode="w|") as members:
        for file_name, file in sorted(made.items()):
            members.add(file, file_name, filter=plain)
    if zstd.returncode:
        raise SystemExit("error: zstd failed")


def pack(rattle):
    makers = json.loads((rattle / MAKERS).read_text(encoding="utf-8"))
    taken, made, again = defaultdict(set), {}, set()
    for file in sorted(rattle.glob("bazel-out/*/bin/**/*.record/*")):
        step = str(file.parent.relative_to(rattle / "bazel-out")).split("/", 2)[2].removesuffix(".record")
        if file.suffix == ".taken":
            taken[makers[file.stem]].add(step)
        else:
            made[file.name] = file
            if file.stem in makers:
                again.add(step)
    count = f"Proofs: {sum(map(len, taken.values()))} steps taken, {len(made)} made"
    earlier.tell(count, *(f"- from {maker}: {' '.join(sorted(steps))}" for maker, steps in sorted(taken.items())))
    if again:
        earlier.tell(f"- made again, since what was kept was refused: {' '.join(sorted(again))}")
    if not made:
        return
    (rattle / PACKED).mkdir()
    path = rattle / PACKED / "checked.tar.zst"
    archive(path, made)
    if path.stat().st_size > MOST_PACKED:
        # One trial can ask for the whole compiler. Keep the logic and library in reach even then.
        others = {key: file for key, file in made.items() if file.relative_to(rattle / "bazel-out").parts[2] != "compiler"}
        if others and len(others) < len(made):
            earlier.tell("The proofs together are too large. Keeping just the logic and library.")
            archive(path, others)
        if path.stat().st_size > MOST_PACKED:
            earlier.tell("The proofs are too large for a trial to fetch. Keeping none.")
            return
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"name={name(rattle)}\n")


if __name__ == "__main__":
    if sys.argv[1:] not in (["get"], ["pack"]):
        sys.exit(__doc__)
    {"get": get, "pack": pack}[sys.argv[1]](RATTLE)
