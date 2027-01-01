# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Give the test parts the base logic and the contracts up to std before their shares.

Only a compiler built here runs in the compiler job. With a finished compiler, look for the same
bundle from a green, merged run. If that fails, part 4 can supply a later run from its own fresh build.
The name only finds candidates. checked.sh computes each actual key on the receiving machine.
Even an earlier archive needs two fresh, equal makers in this run (shares.compare).
"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import earlier
import kept_proofs
import receipts
import shared_library as library
import shares
import target_proofs
import tests

FOLDER = "build/early-steps"
LIMIT = kept_proofs.MOST_BYTES


def name():
    return "early-" + kept_proofs.name(shares.RATTLE)


def find():
    """One bounded lookup, shared by all consumers. The caller already checked for a disagreement."""
    number = int(os.environ["GITHUB_RUN_NUMBER"])
    window = range(number - target_proofs.WINDOW, number)
    after = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        wanted = name()
        copies = [item for item in earlier.artifacts(wanted) if library.usable(item, after, LIMIT)]
        for item in copies[:4]:
            run = item["workflow_run"]
            if item["name"] == wanted and library.complete(run, window):
                picked = {key: item[key] for key in ("id", "size_in_bytes", "digest")}
                library.output("layers", json.dumps(picked))
                earlier.tell(f"Offering the early steps of run {run['id']}. Two parts must remake every step taken.")
                return
    except (*kept_proofs.WRONG, TypeError) as why:
        earlier.tell(f"No earlier steps to offer. {why}")


def make():
    """Run only the base of the graph, using the same proof options and compiler as the parts."""
    root = shares.RATTLE
    command = [
        "bazelisk",
        "build",
        "--noshow_progress",
        "--output_groups=crate_contracts",
        shares.MODE,
        tests.shared(),
        *kept_proofs.marking(root),
        *kept_proofs.timed(),
        f"--profile={Path('profile-layers.gz').resolve()}",  # for costs.py
        "//library/std:std",
    ]
    subprocess.run(command, cwd=root, check=True)
    found = shares.own_steps()
    if errors := receipts.faults(root, found):
        raise ValueError(errors[0])
    if any(it.what != "made" for it in found) or {it.step for it in found} != shares.LAYERS:
        raise ValueError(f"unexpected proof steps in the compiler job: {[it.step for it in found]}")
    pack()


def pack():
    given = shares.pack("The maker of the early steps", shares.LAYERS, FOLDER)
    if given.keys() != shares.LAYERS:
        raise ValueError("missing early steps")
    library.output("fresh", json.dumps(given, separators=(",", ":")))
    library.output("name", name())


def take(part, source):
    """A fresh upload has an id in this run. An older one has the size and SHA-256 pinned by find."""
    if int(part) in shares.ALONE or int(part) in shares.EARLY:
        return
    with tempfile.TemporaryDirectory(dir=shares.RATTLE / "build") as temp:
        path, folder = Path(temp, "early.zip"), Path(temp, "steps")
        try:
            item = json.loads(source)
            if type(item) is int:
                artifact = json.loads(earlier.get(f"artifacts/{item}"))
                if not (
                    library.usable(artifact, "", LIMIT)
                    and artifact["id"] == item
                    and artifact["name"] == name()
                    and artifact["workflow_run"]["id"] == int(os.environ["GITHUB_RUN_ID"])
                ):
                    raise ValueError("unexpected archive for this compiler and run")
                item = artifact
            target_proofs.download(item, path, seconds=60)
            count = shares.unpack(path, shares.LAYERS, set(), folder)
        except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
            earlier.tell(f"Making the early steps here. {why}")
            return
        if count:
            folder.rename(shares.RATTLE / shares.TAKEN)
        earlier.tell(f"Offered {count} early steps to part {part}. A missing or changed step runs here.")


if __name__ == "__main__":
    {"make": make, "pack": pack, "find": find, "take": take}[sys.argv[1]](*sys.argv[2:])
