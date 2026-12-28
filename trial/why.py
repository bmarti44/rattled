#!/usr/bin/env python3
"""TRIAL. Where a dev build from nothing spends its time, by stage and by function, for two compilers. It runs as root.

    why.py BEFORE AFTER WORK LINES

BEFORE and AFTER are two compilers, each with its library and its symbols. The program is the race's (race.py), and both build
it with one thread, so that each sample belongs to one stage. For each compiler this

1. times builds with nothing beside them,
2. samples one build, by function and by crate,
3. counts how often each function of the build, the driver and the back end is called, and notes entry and return of those that
   are called a few times, with samples beside it.
"""

import collections
import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SIDES, WORK, LINES = {"before": Path(sys.argv[1]).resolve(), "after": Path(sys.argv[2]).resolve()}, Path(sys.argv[3]).resolve(), int(sys.argv[4])
sys.argv[1:] = [sys.argv[1], str(WORK), str(LINES), "0"]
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


def run(words):
    began = time.monotonic()
    race.run(words)
    return began, time.monotonic()


def main():
    stages.machine()
    race.shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    for name, folder in SIDES.items():
        stages.BINARY = folder / "build/rattle"
        side = race.Rattled(copy)
        words = [str(it).replace(str(race.RATTLED), str(folder)) for it in side.command("--threads", "1")]
        print(f"\n######## {name}: {LINES:,} lines, {len(program.packages())} packages, one thread", flush=True)
        times = []
        for _ in range(8):
            began, ended = run(words)
            times.append((ended - began) * 1000)
        print(f"a build from nothing: {stages.middle(times)} ms", flush=True)

        data = WORK / f"{name}.perf"
        subprocess.run(["perf", "record", "-q", "-e", "cpu-clock", "-F", "8000", "-k", "CLOCK_MONOTONIC", "-o", str(data), "--", *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"\n==== {name}: by function", flush=True)
        stages.flat(stages.parsed(data), 1, 70)

        chosen = [it for it in stages.functions() if CHOSEN.match(it[0]) and it[2] >= 120 and "Drop::drop" not in it[0] and not it[0].endswith(".thunk")]
        probes = stages.Probes(chosen)
        old = hits()
        probes.record(range(len(chosen)), False, lambda: run(words))
        counted = {it: n - old.get(it, 0) for it, n in hits().items()}
        few = [number for number in range(len(chosen)) if 0 < counted.get(f"p{number}", 0) <= FEW]
        many = sorted(((n, chosen[int(it[1:])][0]) for it, n in counted.items() if n > FEW), reverse=True)
        print(f"\n==== {name}: {len(few)} of {len(chosen)} functions are called up to {FEW} times. The others most often: " + ", ".join(f"{its} {n}x" for n, its in many[:60]), flush=True)

        beside = WORK / f"{name}-staged.perf"
        kept = probes.record(few, True, lambda: subprocess.run(["perf", "record", "-q", "-e", "cpu-clock", "-F", "8000", "-k", "CLOCK_MONOTONIC", "-o", str(beside), "--", *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        threads = collections.Counter(it[0] for it in kept)
        main_thread = threads.most_common(1)[0][0]
        print(f"\n==== {name}: by stage ({len(kept)} notes in {len(threads)} threads)", flush=True)
        spans = stages.tree(kept, probes.names, main_thread, 1)
        print(f"\n==== {name}: what runs in each stage", flush=True)
        stages.within(spans, stages.parsed(beside), main_thread, 1)


if __name__ == "__main__":
    main()
