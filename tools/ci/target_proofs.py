# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Keep the expensive proof steps of the ARM64 cross builds between ordinary branch runs.

Use only a complete set made from scratch. A run that takes any steps cannot give its archive to the
next one. The commit selects a tenth to compare. A step must have been made in the preceding 32 Tests
runs, counting even trials, so that a repeatedly missed sample never extends the life of a proof.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import earlier
import kept_proofs
import shared_library as library

RATTLE = kept_proofs.RATTLE
FOLDER = "build/target-proofs"
LIMIT = 6_000_000_000
DOWNLOAD_SECONDS = 600  # Leave time to prove everything if the transfer stalls.
ZIP_RESERVE = 1_000_000
WINDOW = 32
PORTION = 10


def name(target, loads):
    # checked.sh includes the compressor in every step key. Avoid downloading GiB with no possible hit.
    zstd = shutil.which("zstd")
    if zstd is None:
        raise FileNotFoundError("the target proofs need zstd")
    return f"proofs-{target}-{loads}-{library.digest(Path(zstd))}-{kept_proofs.name(RATTLE)}"


def find(key):
    """Require the same compiler, a successful full run on a commit in main, and no later disagreement."""
    copies = earlier.artifacts(key)
    if not copies:
        return None
    after = library.last_disagreement()
    number = int(os.environ["GITHUB_RUN_NUMBER"])
    numbers = range(number - WINDOW, number)
    tried = 0
    for item in copies:
        try:
            if not (
                item["created_at"] > after
                and type(item["id"]) is int
                and item["id"] > 0
                and type(item["size_in_bytes"]) is int
                and 0 < item["size_in_bytes"] <= LIMIT
                and re.fullmatch("sha256:[0-9a-f]{64}", item["digest"])
            ):
                continue
            if tried == WINDOW:
                break
            tried += 1
            if library.complete(item["workflow_run"], numbers=numbers):
                return item
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"Could not check this copy. Trying the next one. {why}")
    return None


def download(item, path):
    # A single zip can be several GiB. Stream it to disk, then check the digest before reading its entries.
    repo = os.environ["GITHUB_REPOSITORY"]
    with path.open("xb") as dest:
        # On the Linux proof runner, bound what gh can write even if the transfer never reaches EOF.
        limit = f"--fsize={item['size_in_bytes']}"
        command = ["prlimit", limit, "--", "gh", "api", f"repos/{repo}/actions/artifacts/{int(item['id'])}/zip"]
        subprocess.run(command, stdout=dest, check=True, timeout=DOWNLOAD_SECONDS)
    if path.stat().st_size != item["size_in_bytes"] or item["digest"] != "sha256:" + library.digest(path):
        raise ValueError("the size or SHA-256 of the proof archive differs from GitHub's")


def transfer(source, write, size):
    """A corrupt entry must never consume more than its share of the archive limit."""
    while block := source.read(min(1 << 20, size + 1)):
        size -= len(block)
        if size < 0:
            raise ValueError("oversized proof entry")
        write(block)
    if size:
        raise ValueError("incomplete proof entry")


def unpack(path, folder, commit):
    """Leave a sample out of Bazel's inputs, remembering its hashes for the comparison."""
    with zipfile.ZipFile(path) as archive:
        items = archive.infolist()
        if not items or sum(item.file_size for item in items) > LIMIT:
            raise ValueError("empty or oversized proof archive")
        if len(set(archive.namelist())) != len(items):
            raise ValueError("repeated proof entry")
        items.sort(key=lambda entry: hashlib.sha256((commit + entry.filename).encode()).digest())
        sample = (len(items) + PORTION - 1) // PORTION
        expected = {}
        for i, item in enumerate(items):
            if not re.fullmatch(r"[0-9a-f]{64}\.tar", item.filename) or item.file_size <= 0:
                raise ValueError(f"unexpected proof entry {item.filename}")
            with archive.open(item) as source:
                if i < sample:
                    total = hashlib.sha256()
                    transfer(source, total.update, item.file_size)
                    expected[item.filename] = total.hexdigest()
                else:
                    with (folder / item.filename).open("xb") as dest:
                        transfer(source, dest.write, item.file_size)
        (folder / "sample.json").write_text(json.dumps(expected), encoding="utf-8")
    return len(items), sample


def get(target, loads):
    """A miss, a failed transfer or an incomplete archive means proving from scratch."""
    where = RATTLE / kept_proofs.KEPT
    if where.exists() or where.is_symlink():
        raise ValueError(f"expected a clean proof job without {where}")
    try:
        if item := find(name(target, loads)):
            with tempfile.TemporaryDirectory(dir=where.parent) as work:
                path, proofs = Path(work, "download.zip"), Path(work, "proofs")
                proofs.mkdir()
                download(item, path)
                total, count = unpack(path, proofs, os.environ["GITHUB_SHA"])
                made = item["workflow_run"]
                earlier.tell(f"Found {total} steps from run {made['id']} at {made['head_sha']}. Setting aside {count} to recheck.")
                proofs.rename(where)
            return
    except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
        earlier.tell(f"Could not use the earlier proofs. {why}")
    where.mkdir()
    earlier.tell("Checking all target proofs from scratch.")


def compare(target, loads, tested):
    """Look at completed steps even after a failure. A partial set cannot be a source for another job."""
    where = RATTLE / kept_proofs.KEPT
    sample = where / "sample.json"
    fresh = not sample.exists()
    expected = {} if fresh else json.loads(sample.read_text(encoding="utf-8"))
    taken, made, matched, errors = set(), {}, 0, []
    root = RATTLE / "bazel-bin"
    notice = Path(f"disagreement-{target}-{loads}.txt")
    for folder in sorted(root.glob("**/*.record")):
        if not folder.is_dir() or any(part.endswith((".runfiles", ".cache")) for part in folder.parts):
            continue
        try:
            [entry] = folder.iterdir()
            if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", entry.name) or entry.is_symlink() or not entry.is_file():
                raise ValueError(f"invalid target proof record in {folder}")
            key = entry.with_suffix(".tar").name
            if entry.suffix == ".taken":
                if fresh or key in expected or not (where / key).is_file() or (where / key).is_symlink() or entry.stat().st_size:
                    raise ValueError(f"no matching source for {folder}")
                taken.add(key)
                continue
            # A refused entry can leave a fresh result as well. Compare that one too.
            want = expected.get(key)
            if not fresh and (where / key).is_file():
                want = library.digest(where / key)
            if key in made and library.digest(entry) != library.digest(made[key]):
                why = f"two fresh copies differ for {key}"
                notice.write_text(why + "\n", encoding="utf-8")
                raise ValueError(why)
            if want is not None:
                if library.digest(entry) != want:
                    why = f"{folder} differs from the earlier proof for {key}"
                    notice.write_text(why + "\n", encoding="utf-8")
                    raise ValueError(why)
                matched += 1
            if not entry.stat().st_size:
                raise ValueError(f"empty proof for {folder}")
            made[key] = entry
        except (OSError, ValueError) as why:
            errors.append(why)
    earlier.tell(f"{target}, {loads} loads. Took {len(taken)} steps, made {len(made)}, matched {matched} fresh copies.")
    if errors:
        raise ValueError(f"{len(errors)} bad proof records. {errors[0]}")
    if tested != "success":
        return
    if taken and not matched:
        raise ValueError("no fresh proof to compare with earlier results. Start the run again without them.")
    if not made:
        raise ValueError("found no fresh proofs")
    if fresh:
        pack(target, loads, made)


def pack(target, loads, made):
    """Stage only the files this job made. A partial copy must never be uploaded."""
    try:
        if sum(entry.stat().st_size for entry in made.values()) > LIMIT - ZIP_RESERVE:
            earlier.tell("Skipping the oversized proof archive.")
            return
        key = name(target, loads)
        folder = RATTLE / FOLDER
        folder.mkdir()
        for filename, entry in made.items():
            try:
                os.link(entry, folder / filename)
            except OSError:
                shutil.copyfile(entry, folder / filename)
    except OSError as why:
        earlier.tell(f"Could not keep the target proofs. {why}")
        return
    library.output("name", key)


if __name__ == "__main__":
    command, *words = sys.argv[1:]
    {"get": get, "compare": compare}[command](*words)
