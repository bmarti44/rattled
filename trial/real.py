# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Has real proofs leave receipts as several parts of a run: made without a key, made with one, and taken. The last two also for
ARM64, as its jobs do it.

The reader has to accept each receipt and find no fault, and the comparison has to find every file equal. While the files of the
taken steps still lie where Bazel takes them from, this hashes them itself and compares that with their receipts. So it shows that
the made-up steps of the tests are like the real ones. It is no evidence for the proofs themselves.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path.insert(0, str(ROOT / "tools/ci"))
import kept_proofs  # noqa: E402
import receipts  # noqa: E402

WAYS = {  # whether it is made without a key too, and Bazel's words
    "x86-64": (True, ["--output_groups=+crate_theorem", "//library/access", "//tests/prover/axioms:logic"]),
    "ARM64": (
        False,
        ["--define=target=aarch64-linux", "--define=loads=plain", "--output_groups=crate_theorem", "//library/access"],
    ),
}
TAKEN, SAVED = RATTLE / "build/run-steps", Path("saved").resolve()
bad = []


def build(found, part, mode, words):
    subprocess.run(["bazelisk", "clean"], cwd=RATTLE, check=True)
    shutil.rmtree(RATTLE / receipts.BEGUN, ignore_errors=True)
    began, command = time.monotonic(), ["bazelisk", "build", "--noshow_progress", f"--define=checked={mode}"]
    subprocess.run([*command, *kept_proofs.marking(RATTLE), *words], cwd=RATTLE, check=True)
    steps, errors = receipts.read(RATTLE)
    errors += receipts.faults(RATTLE, steps)
    receipts.report(found / f"steps-{part}.json", part, "success", steps, errors, shared=True)
    bad.extend(f"{mode}: {it}" for it in errors)
    count = Counter((it.what, it.step.rpartition(".")[2], "with a key" if it.key else "without") for it in steps)
    print(f"part {part} with checked={mode} took {time.monotonic() - began:.0f} s: {len(steps)} steps, {len(errors)} faults")
    print("\n".join(f"  {number} {' '.join(kind)}" for kind, number in sorted(count.items())), flush=True)
    return steps


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lies_there(path):
    """The hash of this output as it lies there now, in the form that checked.sh has for a file or for a folder."""
    if not path.is_dir():
        return sha(path.read_bytes())
    files = {b"./" + os.fsencode(it.relative_to(path)): it for it in path.rglob("*") if not it.is_dir()}
    return sha(b"".join(sha(it.read_bytes()).encode() + b"  " + name + b"\n" for name, it in sorted(files.items())))


def installed(steps):
    """Whether what was taken lies there as the receipts say."""
    kinds = Counter()
    for it in steps:
        if it.what == "taken":
            kinds[f"{it.step.rpartition('.')[2]} with {len(it.outputs)} files"] += 1
            for path, digest in it.outputs.items():
                if lies_there(RATTLE / it.place(path)) != digest:
                    bad.append(f"{path} was taken, and isn't what its receipt says")
    print(f"  hashed what was taken: {', '.join(f'{number} {kind}' for kind, number in sorted(kinds.items()))}", flush=True)
    for kind in ("contracts with 4 files", "theorem with 1 files"):
        if not kinds[kind]:
            bad.append(f"no {kind} was taken")


for way, (both, words) in WAYS.items():
    print(f"== {way}", flush=True)
    found = Path(f"real-{way}").resolve()
    found.mkdir()
    plain = build(found, 1, "note", words) if both else []
    keyed = [it for it in build(found, 2, "run", words) if it.key]
    for it in keyed:
        file = SAVED / it.step / f"{it.key}.tar"
        file.parent.mkdir(parents=True)
        shutil.copyfile(RATTLE / it.place(f"{it.step}.record") / file.name, file)
        if sha(file.read_bytes()) != it.archive:
            bad.append(f"{it.step} has another archive than its receipt says")
    SAVED.rename(TAKEN)
    last = build(found, 3, "run", words)
    installed(last)
    taken = {(it.step, it.key) for it in last if it.what == "taken"}
    if any(it.key for it in plain) or not keyed or taken != {(it.step, it.key) for it in keyed}:
        bad.append(f"{len(keyed)} steps were made with a key, and {len(taken)} taken")
    if plain and {it.step for it in plain} != {it.step for it in last}:
        bad.append("the builds had other steps")
    # The next step of the job packs the records that lie here for later trials. These are none of its own.
    subprocess.run(["bazelisk", "clean"], cwd=RATTLE, check=True)
    shutil.rmtree(TAKEN)
    for by_path in (True, False):
        reports, errors = receipts.reports(found, "steps")
        twice = receipts.compare(reports, by_path)
        print(f"by_path={by_path}: {len(twice)} files of two parts or more are equal, {len(errors)} faults", flush=True)
        bad.extend(errors)
sys.exit("\n".join(bad) or 0)
