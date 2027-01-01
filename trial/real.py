# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Has real proofs leave receipts three times, as three parts of a run: made without a key, made with one, and taken.

The reader has to accept each receipt and find no fault, and the comparison has to find every file equal. That shows that the
made-up steps of the tests are like the real ones. It is no evidence for the proofs themselves.
"""

import hashlib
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

TARGETS = ["//library/access", "//tests/prover/axioms:logic"]
TAKEN, SAVED, FOUND = RATTLE / "build/run-steps", Path("saved").resolve(), Path("real").resolve()
bad = []


def build(part, mode):
    subprocess.run(["bazelisk", "clean"], cwd=RATTLE, check=True)
    shutil.rmtree(RATTLE / receipts.BEGUN, ignore_errors=True)
    began, command = time.monotonic(), ["bazelisk", "build", "--noshow_progress", f"--define=checked={mode}"]
    subprocess.run([*command, *kept_proofs.marking(RATTLE), "--output_groups=+crate_theorem", *TARGETS], cwd=RATTLE, check=True)
    steps, errors = receipts.read(RATTLE)
    errors += receipts.faults(RATTLE, steps)
    receipts.report(FOUND / f"steps-{part}.json", part, "success", steps, errors, shared=True)
    bad.extend(f"{mode}: {it}" for it in errors)
    count = Counter((it.what, it.step.rpartition(".")[2], "with a key" if it.key else "without") for it in steps)
    print(f"part {part} with checked={mode} took {time.monotonic() - began:.0f} s: {len(steps)} steps, {len(errors)} faults")
    print("\n".join(f"  {number} {' '.join(kind)}" for kind, number in sorted(count.items())), flush=True)
    return steps


FOUND.mkdir()
plain = build(1, "note")
keyed = [it for it in build(2, "run") if it.key]
for it in keyed:
    file = SAVED / it.step / f"{it.key}.tar"
    file.parent.mkdir(parents=True)
    shutil.copyfile(RATTLE / it.place(f"{it.step}.record") / file.name, file)
    if hashlib.sha256(file.read_bytes()).hexdigest() != it.archive:
        bad.append(f"{it.step} has another archive than its receipt says")
SAVED.rename(TAKEN)
last = build(3, "run")
taken = {(it.step, it.key) for it in last if it.what == "taken"}
if any(it.key for it in plain) or not keyed or taken != {(it.step, it.key) for it in keyed}:
    bad.append(f"{len(keyed)} steps were made with a key, and {len(taken)} taken")
if {it.step for it in plain} != {it.step for it in last}:
    bad.append("the three builds had other steps")
# The next step of the job packs the records that lie here for later trials. These are none of its own.
subprocess.run(["bazelisk", "clean"], cwd=RATTLE, check=True)
shutil.rmtree(TAKEN)
for by_path in (True, False):
    reports, errors = receipts.reports(FOUND, "steps")
    twice = receipts.compare(reports, by_path)
    print(f"by_path={by_path}: {len(twice)} files of two parts or more are equal, {len(errors)} faults", flush=True)
    bad.extend(errors)
sys.exit("\n".join(bad) or 0)
