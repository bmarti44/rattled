# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""mac.py PART: what counting swap does on a Mac. PART is one of runaway, full, time and filling."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import runaway
from runaway import RATTLE, WATCH, WRONG, bazel, expect, finish, say, watched

HARSH = str(RATTLE.parent / "antt/target/release/examples/runaway")
FILL = Path.home() / "fill"


def free():
    it = os.statvfs("/System/Volumes/VM")
    return it.f_bavail * it.f_frsize


def state(name):
    swap = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, check=False).stdout.strip()
    say(name, "free on the disk", free() >> 20, "MiB; swap", swap)


def fill_to(left):
    """Real bytes that don't compress, until so many are left."""
    block = os.urandom(16 << 20)
    with FILL.open("ab") as file:
        while free() > left + len(block):
            for _ in range(max(1, min(16, (free() - left) // len(block)))):
                file.write(block)
            file.flush()
            os.fsync(file.fileno())


def watching(ended):
    least = free()
    while not ended.wait(1):
        least = min(least, free())
    say("the least that was free meanwhile:", least >> 20, "MiB")


def both(name):
    for part in ("harsh", "theorem"):
        state(f"before {part}, {name}:")
        ended = threading.Event()
        other = threading.Thread(target=watching, args=(ended,))
        other.start()
        try:
            if part == "harsh":
                expect(f"harsh, {name}", watched(f"harsh, {name}", [HARSH]), 1, WATCH)
            else:
                runaway.theorem(f"theorem, {name}, 12 threads", "12")
                runaway.theorem(f"theorem, {name}, 3 threads", "3")
        finally:
            ended.set()
            other.join()
        state(f"after {part}, {name}:")


def full():
    try:
        for left in (6, 4):
            fill_to(left << 30)
            both(f"{left} GiB of the disk free")
    finally:
        FILL.unlink(missing_ok=True)


def filling():
    """The disk fills up after the limit was set."""
    def later():
        time.sleep(1)
        fill_to(256 << 20)
    try:
        fill_to(14 << 30)
        state("before the disk fills up:")
        other = threading.Thread(target=later)
        other.start()
        expect("harsh, the disk fills up", watched("harsh, the disk fills up meanwhile", [HARSH]), 1, WATCH)
        other.join()
        state("after the disk filled up:")
    finally:
        FILL.unlink(missing_ok=True)


def lower_steps(which):
    """Each build of AnTT takes only its own files, so each compiler makes those below alloc's theorem itself."""
    own, build = f"--output_base=/tmp/base-{which}", RATTLE / "build"

    def put(name):
        for file in ("rattle", "rattle.dylib"):
            (build / file).unlink()
            shutil.copy2(build / name / file, build / file)

    put(which)
    try:
        # Before the change AnTT stops core's theorem on this machine, and alloc's doesn't need that.
        done = bazel(own, "build", "--noshow_progress", "--keep_going", "//library/alloc:alloc")
        errors = [it[:300] for it in done.stderr.splitlines() if it.startswith("error:")]
        say("the steps below alloc,", which + ":", "status", done.returncode, errors[:3])
        root = bazel(own, "info", "execution_root").stdout.strip()
        bazel(own, "shutdown")
        return root
    finally:
        put("after")


def timed():
    roots = {which: lower_steps(which) for which in ("before", "after")}
    asked = bazel("aquery", "--output=jsonproto", 'mnemonic("RattleTheorem$", //library/alloc:alloc)').stdout
    words = [it["arguments"] for it in json.loads(asked)["actions"] if it["arguments"][3] == "alloc"][0]
    made = {"before": [], "after": []}
    for _ in range(3):
        for which in ("before", "after"):
            with tempfile.TemporaryDirectory() as folder:
                own = [str(RATTLE / "build" / which / "rattle"), *words[1:]]
                own[own.index("--output") + 1] = out = folder + "/" + Path(words[words.index("--output") + 1]).name
                own[own.index("--threads") + 1] = "3"
                expect(f"alloc, {which}", watched(f"alloc, {which}", own, cwd=roots[which]), 0)
                made[which].append(Path(out).read_bytes() if Path(out).exists() else None)
    say("both compilers' outputs are the same:", made["before"][0] == made["after"][0])
    if any(None in it or len(set(it)) != 1 for it in made.values()):
        WRONG.append("alloc's outputs differ, or there are none")


{"runaway": lambda: both("the disk as it is"), "full": full, "time": timed, "filling": filling}[sys.argv[1]]()
finish()
