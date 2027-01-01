# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Keep expensive ARM64 proof steps and x86-64 compiler theorems between ordinary branch runs.

Use only steps made from scratch. A run that takes any steps here cannot give its archive to the
next one. A step must come from one of the previous 32 Tests runs. Each key has three turns in
those 32 run numbers. The commit fills the rest of the tenth. A trial or a change of inputs can
skip a comparison. arm64_shares.py packs the same archive for a job that took steps from another job
of its own run.
"""

import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from pathlib import Path

import earlier
import kept_proofs
import receipts
import shared_library as library

RATTLE = kept_proofs.RATTLE
FOLDER = "build/target-proofs"
LIMIT = 6_000_000_000
DOWNLOAD_SECONDS = 600  # Leave time to prove everything if the transfer stalls.
ZIP_RESERVE = 1_000_000
WINDOW = 32
PORTION = 10
COMPILER = ("x86_64", "compiler")
THEOREMS = "build/compiler-theorems"
THEOREM_BYTES = 1_251_000_000  # Leave 1 MB for the zip file around 1.25 GB of theorems.
MAKER = "2"  # //compiler/cli/rattle:rattle


def location(target, loads):
    return THEOREMS if (target, loads) == COMPILER else kept_proofs.KEPT


def name(target, loads):
    # checked.sh includes the compressor in every step key. Avoid downloading GiB with no possible hit.
    zstd = shutil.which("zstd")
    if zstd is None:
        raise FileNotFoundError("the target proofs need zstd")
    return f"proofs-{target}-{loads}-{library.digest(Path(zstd))}-{kept_proofs.name(RATTLE)}"


def find(key, limit=None):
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
            if not library.usable(item, after, LIMIT if limit is None else limit):
                continue
            if tried == WINDOW:
                break
            tried += 1
            if library.complete(item["workflow_run"], numbers=numbers):
                return item
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"Could not check this copy. Trying the next one. {why}")
    return None


def download(item, path, seconds=DOWNLOAD_SECONDS):
    # A single zip can be several GiB. Stream it to disk, then check the digest before reading its entries.
    repo = os.environ["GITHUB_REPOSITORY"]
    with path.open("xb") as dest:
        # On the Linux proof runner, bound what gh can write even if the transfer never reaches EOF.
        limit = f"--fsize={item['size_in_bytes']}"
        command = ["prlimit", limit, "--", "gh", "api", f"repos/{repo}/actions/artifacts/{int(item['id'])}/zip"]
        subprocess.run(command, stdout=dest, check=True, timeout=min(seconds, DOWNLOAD_SECONDS))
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


def sampled(names, commit, number):
    """Walk the fixed keys three times in any 32 Tests numbers. The commit fills the rest of the tenth."""
    keys = sorted(names)
    size = len(keys)
    # Round the endpoints, so successive runs pick up exactly where the last one left off.
    per_window = size * (WINDOW // PORTION)
    start = (number - 1) * per_window // WINDOW
    stop = number * per_window // WINDOW
    due = {keys[i % size] for i in range(start, stop)}
    count = (size + PORTION - 1) // PORTION
    rest = sorted((key for key in keys if key not in due), key=lambda key: hashlib.sha256((commit + key).encode()).digest())
    return due.union(rest[: count - len(due)])


def unpack(path, folder, commit, limit=None):
    """Leave a sample out of Bazel's inputs, remembering its hashes for the comparison."""
    with zipfile.ZipFile(path) as archive:
        items = archive.infolist()
        if not items or sum(item.file_size for item in items) > (LIMIT if limit is None else limit):
            raise ValueError("empty or oversized proof archive")
        names = archive.namelist()
        if len(set(names)) != len(items):
            raise ValueError("repeated proof entry")
        sample = sampled(names, commit, int(os.environ["GITHUB_RUN_NUMBER"]))
        expected = {}
        for item in items:
            if not re.fullmatch(r"[0-9a-f]{64}\.tar", item.filename) or item.file_size <= 0:
                raise ValueError(f"unexpected proof entry {item.filename}")
            with archive.open(item) as source:
                if item.filename in sample:
                    total = hashlib.sha256()
                    transfer(source, total.update, item.file_size)
                    expected[item.filename] = total.hexdigest()
                else:
                    with (folder / item.filename).open("xb") as dest:
                        transfer(source, dest.write, item.file_size)
        (folder / "sample.json").write_text(json.dumps(expected), encoding="utf-8")
    return len(items), len(sample)


def get(target, loads):
    """A miss, a failed transfer or an incomplete archive means proving from scratch."""
    compiler = (target, loads) == COMPILER
    limit = THEOREM_BYTES if compiler else LIMIT
    where = library.destination(RATTLE, location(target, loads))
    if where.exists() or where.is_symlink():
        raise ValueError(f"expected a clean proof job without {where}")
    try:
        if item := find(name(target, loads), limit):
            with tempfile.TemporaryDirectory(dir=where.parent) as work:
                path, proofs = Path(work, "download.zip"), Path(work, "proofs")
                proofs.mkdir()
                download(item, path)
                total, count = unpack(path, proofs, os.environ["GITHUB_SHA"], limit)
                made = item["workflow_run"]
                earlier.tell(f"Found {total} steps from run {made['id']} at {made['head_sha']}. Setting aside {count} to recheck.")
                proofs.rename(where)
            # An ARM64 job that found nothing shares with the other one instead (arm64_shares.py).
            library.output(*(("checked", "compiler") if compiler else ("found", "yes")))
            return
    except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
        earlier.tell(f"Could not use the earlier proofs. {why}")
    earlier.tell("Taking no target proofs from an earlier run.")
    if compiler and os.environ["PART"] != MAKER:
        return
    where.mkdir()
    if compiler:
        library.output("checked", "compiler")


def check_one(taken, where, expected, mode):
    """Recheck one hit. Removing an archive invalidates every wrapped step, so ask only for its own theorem."""
    commit = os.environ["GITHUB_SHA"]
    key = min(taken, key=lambda entry: hashlib.sha256((commit + entry).encode()).digest())
    # proofs.bzl uses the owning label as the output name, including the .tests suffix.
    path = taken[key].relative_to(RATTLE / "bazel-bin").as_posix()
    owner = re.fullmatch(r"(compiler(?:/[\w+-][\w.+-]*)+)/([\w+-][\w.+-]*)\.theorem\.compiler-record", path)
    if not owner or owner[2] in {"all", "all-targets"}:
        raise ValueError(f"cannot tell which target wrote {path}")
    label = f"//{owner[1]}:{owner[2]}"
    earlier.tell(f"The sample missed this part. Checking {label} from scratch for {key}.")
    expected[key] = library.digest(where / key)
    (where / "sample.json").write_text(json.dumps(expected), encoding="utf-8")
    (where / key).unlink()
    # Leave time before the job ends for the test results and any disagreement notice.
    command = [
        "timeout",
        "--kill-after=1m",
        "15m",
        "bazelisk",
        "build",
        "--noshow_progress",
        f"--define=checked={mode}",
        *kept_proofs.marking(RATTLE),
        *kept_proofs.timed(),
        "--output_groups=crate_theorem",
        label,
    ]
    start = time.monotonic()
    built = subprocess.run(command, cwd=RATTLE)
    earlier.tell(f"Rechecking {label} took {time.monotonic() - start:.1f} seconds. Exit status {built.returncode}.")
    if built.returncode:
        compare(*COMPILER, "failure")
        built.check_returncode()
    compare(*COMPILER, "success", required=key)


def compare(target, loads, tested, mode="", *, required=None):
    """Look at all steps that began even after a failure. A partial set cannot be a source for another job.

    A step can be proved earlier and be refused here, die or be stopped. That leaves the notice too, whatever the reason.
    """
    compiler = (target, loads) == COMPILER
    where = RATTLE / location(target, loads)
    if compiler and (not where.is_dir() or where.is_symlink()):
        raise ValueError("missing compiler proof folder")
    sample = where / "sample.json"
    fresh = not sample.exists()
    expected = {} if fresh else json.loads(sample.read_text(encoding="utf-8"))
    taken, made, matched, errors = {}, {}, set(), []
    root = RATTLE / "bazel-bin"
    notice = Path(f"disagreement-{target}-{loads}.txt")
    pattern = "**/*.compiler-record" if compiler else "**/*.record"
    found, unknown = receipts.read(RATTLE)
    begun = receipts.unended(found)
    open_ones = {it.step for it in begun}
    for folder in sorted(root.glob(pattern)):
        if not folder.is_dir() or any(part.endswith((".runfiles", ".cache")) for part in folder.parts):
            continue
        step = folder.relative_to(root).as_posix().removesuffix(".compiler-record").removesuffix(".record")
        if step in open_ones and receipts.unfinished(folder):
            continue
        try:
            entry = kept_proofs.only(folder)
            if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", entry.name) or entry.is_symlink() or not entry.is_file():
                raise ValueError(f"invalid target proof record in {folder}")
            key = entry.with_suffix(".tar").name
            source = where / key
            if source.is_symlink() or (source.exists() and (not source.is_file() or not source.stat().st_size)):
                raise ValueError(f"invalid earlier proof for {folder}")
            if entry.suffix == ".taken":
                if fresh or key in expected or not source.is_file() or entry.stat().st_size:
                    raise ValueError(f"no matching source for {folder}")
                taken[key] = folder
                continue
            # A refused entry can leave a fresh result as well. Compare that one too.
            want = expected.get(key)
            if not fresh and source.is_file():
                want = library.digest(source)
            if key in made and library.digest(entry) != library.digest(made[key]):
                why = f"two fresh copies differ for {key}"
                notice.write_text(why + "\n", encoding="utf-8")
                raise ValueError(why)
            if want is not None:
                if library.digest(entry) != want:
                    why = f"{folder} differs from the earlier proof for {key}"
                    notice.write_text(why + "\n", encoding="utf-8")
                    raise ValueError(why)
                matched.add(key)
            if not entry.stat().st_size:
                raise ValueError(f"empty proof for {folder}")
            made[key] = entry
        except (OSError, ValueError) as why:
            errors.append(why)
    made_here = [it for it in found if it.what == "made" and it.key]
    for it in made_here:
        want, source = expected.get(f"{it.key}.tar"), where / f"{it.key}.tar"
        if want is None and not fresh and source.is_file():
            want = library.digest(source)
        if want not in (None, it.archive):
            why = f"{it.step} came out different from the earlier proof with the key {it.key}"
            notice.write_text(why + "\n", encoding="utf-8")
            errors.insert(0, why)
    errors += receipts.gone(RATTLE, made_here)
    for it in begun:
        why = receipts.said(it)
        if it.key and (f"{it.key}.tar" in {*expected, *made} or (where / f"{it.key}.tar").exists()):
            why += ", but it was proved before"
            notice.write_text(why + "\n", encoding="utf-8")
            errors.insert(0, why)
        else:
            errors.append(why)
    errors += unknown
    label = "x86-64 compiler" if compiler else f"{target}, {loads} loads"
    earlier.tell(f"{label}. Took {len(taken)} steps, made {len(made)}, matched {len(matched)} fresh copies.")
    if errors:
        raise ValueError(f"{len(errors)} bad proof records. {errors[0]}")
    if tested != "success":
        return
    if required is not None and required not in matched:
        raise ValueError(f"no fresh proof of the requested theorem {required}")
    if taken and not matched:
        if compiler and mode in ("compiler", "compiler+share"):
            return check_one(taken, where, expected, mode)
        raise ValueError("no fresh proof to compare with earlier results. Start the run again without them.")
    if not made:
        raise ValueError("found no fresh proofs")
    if fresh:
        if compiler:
            if os.environ["PART"] != MAKER:
                raise ValueError("only the full compiler job may publish its theorems")
            made = select_theorems(made, root)
            if not made:
                return
        pack(target, loads, made)


def select_theorems(made, root):
    """One archive for all the compiler jobs. Prefer the most processor time saved per compressed byte."""
    try:
        with gzip.open(f"proofs-{MAKER}.json.gz", "rt", encoding="utf-8") as profile:
            steps = json.load(profile)["steps"]
        costs = {}
        for path, seconds in steps.items():
            _, sep, label = path.partition("/bin/")
            if sep:
                # Two configurations for the same output give us no reliable cost for the entry in bazel-bin.
                costs[label] = None if label in costs else seconds
        candidates = []
        for key, entry in made.items():
            step = entry.parent.relative_to(root).as_posix().removesuffix(".compiler-record")
            if not step.startswith("compiler/") or not step.endswith(".theorem"):
                continue
            cost = costs.get(step)
            if type(cost) not in (int, float) or cost <= 0 or not math.isfinite(cost):
                continue
            size = entry.stat().st_size
            if size:
                candidates.append((-cost / size, step, key, size))
    except (OSError, EOFError, ValueError, TypeError, AttributeError, KeyError, OverflowError, zlib.error) as why:
        earlier.tell(f"Could not rank the compiler theorems. {why}")
        return {}
    selected, used = {}, 0
    for _, _, key, size in sorted(candidates):
        if used + size <= THEOREM_BYTES - ZIP_RESERVE:
            selected[key] = made[key]
            used += size
    earlier.tell(f"Selected {len(selected)} of {len(made)} compiler theorems, {used} bytes.")
    return selected


def pack(target, loads, made):
    """Stage only the files this job made. A partial copy must never be uploaded."""
    try:
        limit = THEOREM_BYTES if (target, loads) == COMPILER else LIMIT
        if sum(entry.stat().st_size for entry in made.values()) > limit - ZIP_RESERVE:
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
