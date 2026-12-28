#!/usr/bin/env python3
"""TRIAL. How long a dev build from nothing takes if all packages are compiled together, and if each is by itself.

    building.py BEFORE AFTER WORK LINES ROUNDS

BEFORE and AFTER are two compilers, each with its library. The program is the race's (race.py). Both build it in turns, once
as it is, and once so that `main` reaches only a tenth of each package's files: the first compiler makes no machine code for
the rest, and the second does. The two programs have to print the same.
"""

import importlib.util
import os
import re
import statistics
import sys
from pathlib import Path

SIDES, WORK, LINES, ROUNDS = {"together": Path(sys.argv[1]).resolve(), "by itself": Path(sys.argv[2]).resolve()}, Path(sys.argv[3]).resolve(), int(sys.argv[4]), int(sys.argv[5])

sys.argv[1:] = [sys.argv[1], "/bin/false", str(WORK), str(LINES), "1", "1"]
spec = importlib.util.spec_from_file_location("race", Path(__file__).with_name("race.py"))
race = importlib.util.module_from_spec(spec)
spec.loader.exec_module(race)


def middle(values):
    return f"{statistics.median(values):,.0f} ({min(values):,.0f} to {max(values):,.0f}, {len(values)})"


def builders(copy):
    sides = {}
    for name, folder in SIDES.items():
        side = race.Rattled(copy)
        side.words = [str(it).replace(str(race.RATTLED), str(folder)) for it in side.words]
        side.library = [it.replace(str(race.RATTLED), str(folder)) for it in side.library]
        side.executable = WORK / f"app-{name.replace(' ', '-')}"
        sides[name] = side
    return sides


def turns(what, sides, more, rounds):
    clock, processor, most = ({name: [] for name in sides} for _ in range(3))
    said = set()
    for turn in range(rounds + 1):
        for name in list(sides)[:: 1 if turn % 2 else -1]:
            side = sides[name]
            ended = race.run([*side.command(*more)])
            if turn:  # the first one only warms up
                clock[name].append(ended.seconds * 1000)
                processor[name].append(ended.processor * 1000)
                most[name].append(ended.mib)
            elif not more:
                said.add(race.run([side.executable]).said)
    if len(said) > 1:
        sys.exit(f"!! {what}: the two programs print {said}")
    for name in sides:
        print(f"{what}, {name}: {middle(clock[name])} ms, processor {middle(processor[name])}, {statistics.median(most[name]):,.0f} MiB, program {sides[name].executable.stat().st_size:,} bytes", flush=True)
    first, second = (statistics.median(it) for it in clock.values())
    print(f"{what}: by itself takes {second / first:.3f} times as long", flush=True)


def main():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")
    race.shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    print(f"\n######## {LINES:,} lines ({copy.lines:,} without blanks), {len(program.packages())} packages, {len(program.files)} files", flush=True)
    sides, few = builders(copy), max(3, ROUNDS // 3)
    rounds = ROUNDS if LINES <= 200_000 else few
    turns("all of it used", sides, [], rounds)
    race.has_to_print(sides["by itself"].executable, copy.number)
    turns("all of it used, one thread", sides, ["--threads", "1"], few)
    for package in program.packages():
        path = copy.name(f"p{package}", "lib")
        text = path.read_text()
        calls = re.findall(r"    sum \+= .*;\n", text)
        for it in calls[max(1, len(calls) // 10):]:
            text = text.replace(it, "")
        path.write_text(text)
    turns("a tenth of it used", sides, [], rounds)
    turns("a tenth of it used, one thread", sides, ["--threads", "1"], few)


if __name__ == "__main__":
    main()
