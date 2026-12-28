#!/usr/bin/env python3
"""TRIAL. Where a dev build from nothing spends its time, by stage and by function, if all packages are compiled together and if
each is by itself. It runs as root.

    why.py TRIED WORK LINES

TRIED is a compiler with its library and its symbols, which goes both ways by a switch. The program is the race's (race.py). Each
way takes one thread, so that each sample belongs to one stage. For each way this

1. times builds with nothing beside them,
2. samples one build, by function and by crate,
3. counts how often each function of the build, the driver and the back end is called, and notes entry and return of those that
   are called a few times, with samples beside it.
"""

import bisect
import collections
import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

TRIED, WORK, LINES = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3])
WAYS = {"together": {"RATTLE_TRIAL_TOGETHER": "1"}, "by itself": {}}
sys.argv[1:] = [str(TRIED), str(WORK), str(LINES), "0"]
spec = importlib.util.spec_from_file_location("stages", Path(__file__).with_name("stages.py"))
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)
race = stages.race
CHOSEN = re.compile(r"(rattle::(build|bodies|main|run)|cli|driver|link|objects|parallel|codegen::(program|separate|build|seen)|specializer|resolve|mir_library|encoding|abi|tables|object)\b")
FEW = 80  # calls in one build


def hits():
    found = {}
    for line in (stages.TRACING / "uprobe_profile").read_text().splitlines():
        it = re.match(r"\s*\S+\s+(p\d+)\s+(\d+)", line)
        if it:
            found[it[1]] = int(it[2])
    return found


def run(words, more):
    began = time.monotonic()
    race.run(words, more=more)
    return began, time.monotonic()


def sampled(words, more, data):
    subprocess.run(["perf", "record", "-q", "-e", "cpu-clock", "-F", "8000", "-k", "CLOCK_MONOTONIC", "-o", str(data), "--", *words], env={**race.ENVIRONMENT, **more}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def parsed(data, named):
    """Samples with the names that the binary itself gives, since `perf` may take them from another file."""
    said = subprocess.run(["perf", "script", "--ns", "-i", str(data), "-F", "tid,time,ip,sym"], capture_output=True, text=True, errors="replace").stdout
    starts, found, same, own = [it[1] for it in named], [], 0, 0
    for line in said.splitlines():
        it = re.match(r"\s*(\d+)\s+([\d.]+):\s+([0-9a-f]+)\s+(.*?)\s*$", line)
        if not it:
            continue
        address, symbol = int(it[3], 16), it[4] or "?"
        at = bisect.bisect_right(starts, address) - 1
        if at >= 0 and address < named[at][1] + named[at][2]:
            own, same = own + 1, same + (named[at][0] == symbol)
            symbol = named[at][0]
        found.append((int(it[1]), float(it[2]), symbol))
    print(f"   {len(found)} samples, {own} of them in the compiler's own functions, and `perf` gives {same} of these the same name")
    return found


def main():
    stages.machine()
    race.shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    named = stages.functions()
    print(f"{len(named):,} functions")
    for name, more in WAYS.items():
        words = [str(it) for it in race.Rattled(copy).command("--threads", "1")]
        print(f"\n######## {name}: {LINES:,} lines, {len(program.packages())} packages, one thread", flush=True)
        times = []
        for _ in range(8):
            began, ended = run(words, more)
            times.append((ended - began) * 1000)
        print(f"a build from nothing: {stages.middle(times)} ms", flush=True)

        stem = name.replace(" ", "-")
        print(f"\n==== {name}: by function", flush=True)
        sampled(words, more, WORK / f"{stem}.perf")
        stages.flat(parsed(WORK / f"{stem}.perf", named), 1, 90)

        chosen = [it for it in named if CHOSEN.match(it[0]) and it[2] >= 120 and "Drop::drop" not in it[0] and not it[0].endswith(".thunk")]
        probes = stages.Probes(chosen)
        old = hits()
        probes.record(range(len(chosen)), False, lambda: run(words, more))
        counted = {it: n - old.get(it, 0) for it, n in hits().items()}
        few = [number for number in range(len(chosen)) if 0 < counted.get(f"p{number}", 0) <= FEW]
        many = sorted(((n, chosen[int(it[1:])][0]) for it, n in counted.items() if n > FEW), reverse=True)
        print(f"\n==== {name}: {len(few)} of {len(chosen)} functions are called up to {FEW} times. The others most often: " + ", ".join(f"{its} {n}x" for n, its in many[:60]), flush=True)

        beside = WORK / f"{stem}-staged.perf"
        kept = probes.record(few, True, lambda: sampled(words, more, beside))
        threads = collections.Counter(it[0] for it in kept)
        main_thread = threads.most_common(1)[0][0]
        print(f"\n==== {name}: by stage ({len(kept)} notes in {len(threads)} threads)", flush=True)
        spans = stages.tree(kept, probes.names, main_thread, 1)
        print(f"\n==== {name}: what runs in each stage", flush=True)
        stages.within(spans, parsed(beside, named), main_thread, 1)


if __name__ == "__main__":
    main()
