# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Give the test parts the base logic and the contracts up to std before their shares, if an earlier run made them.

    layers.py find                in the compiler job, looks for a bundle from a green, merged run with the same finished compiler
    layers.py take PART BUNDLE    fetches it, before the part proves its share
    layers.py pack                in part 4, if there was none, keeps what it made itself for later runs

A compiler that was built in this run has no such bundle. Then each part makes the ones it needs, or takes them from this run's
other parts like any shared step. To make them in the compiler job would save 12 parts about 90 seconds each, but all of them
would start about 124 seconds later (from run 53206692769).

The name only finds candidates. checked.sh computes each actual key on the receiving machine. Even a step from an earlier run needs
two fresh, equal makers in this run (shares.compare).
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
import shared_library as library
import shares
import target_proofs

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


def pack():
    if shares.pack("The maker of the early steps", shares.LAYERS, FOLDER).keys() != shares.LAYERS:
        raise ValueError("missing early steps")
    library.output("name", name())


def take(part, source):
    """`find` has pinned the size and SHA-256 of the bundle."""
    if int(part) in shares.ALONE or int(part) in shares.EARLY:
        return
    with tempfile.TemporaryDirectory(dir=shares.RATTLE / "build") as temp:
        path, folder = Path(temp, "early.zip"), Path(temp, "steps")
        try:
            target_proofs.download(json.loads(source), path, seconds=60)
            count = shares.unpack(path, shares.LAYERS, set(), folder)
        except (*kept_proofs.WRONG, TypeError, RuntimeError, EOFError, subprocess.TimeoutExpired) as why:
            earlier.tell(f"Making the early steps here. {why}")
            return
        if count:
            folder.rename(shares.RATTLE / shares.TAKEN)
        earlier.tell(f"Offered {count} early steps to part {part}. A missing or changed step runs here.")


if __name__ == "__main__":
    {"pack": pack, "find": find, "take": take}[sys.argv[1]](*sys.argv[2:])
